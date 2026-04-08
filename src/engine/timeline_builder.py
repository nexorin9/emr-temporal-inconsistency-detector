"""
患者时间链构建引擎

按患者 ID 聚合医嘱、计费、病历记录，按时间排序构建时间链。
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from ..adapters.models import BillingRecord, EMRRecord, OrderRecord

logger = logging.getLogger(__name__)


class EventType(Enum):
    """事件类型枚举"""
    EVENT_ADMISSION = "EVENT_ADMISSION"  # 入院
    EVENT_DISCHARGE = "EVENT_DISCHARGE"  # 出院
    EVENT_ORDER = "EVENT_ORDER"  # 医嘱开具
    EVENT_BILLING = "EVENT_BILLING"  # 计费
    EVENT_EMR_WRITE = "EVENT_EMR_WRITE"  # 病历书写


@dataclass
class TimelineEvent:
    """时间链事件"""
    patient_id: str
    event_type: EventType
    timestamp: datetime
    source_record: Any  # 原始记录对象
    details: Dict[str, Any] = field(default_factory=dict)

    def __repr__(self) -> str:
        return (f"TimelineEvent(patient_id={self.patient_id}, "
                f"event_type={self.event_type.value}, "
                f"timestamp={self.timestamp}, "
                f"details={self.details})")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "event_type": self.event_type.value,
            "timestamp": self.timestamp.isoformat() if isinstance(self.timestamp, datetime) else str(self.timestamp),
            "details": self.details,
        }


@dataclass
class PatientTimeline:
    """患者时间链"""
    patient_id: str
    events: List[TimelineEvent] = field(default_factory=list)

    def add_event(self, event: TimelineEvent) -> None:
        """添加事件到时间链"""
        if event.patient_id != self.patient_id:
            logger.warning(
                f"事件 patient_id ({event.patient_id}) 与时间链 patient_id ({self.patient_id}) 不匹配，忽略"
            )
            return
        self.events.append(event)

    def add_order(self, order: OrderRecord) -> None:
        """添加医嘱记录"""
        if not order.patient_id:
            logger.warning("医嘱记录缺少 patient_id，跳过")
            return
        if order.patient_id != self.patient_id:
            logger.warning(
                f"医嘱 patient_id ({order.patient_id}) 与时间链 patient_id ({self.patient_id}) 不匹配，跳过"
            )
            return

        event = TimelineEvent(
            patient_id=order.patient_id,
            event_type=EventType.EVENT_ORDER,
            timestamp=order.order_time,
            source_record=order,
            details={
                "order_id": order.order_id,
                "order_type": order.order_type,
                "doctor_id": order.doctor_id,
                "dept": order.dept,
            }
        )
        self.events.append(event)

    def add_billing(self, billing: BillingRecord) -> None:
        """添加计费记录"""
        if not billing.patient_id:
            logger.warning("计费记录缺少 patient_id，跳过")
            return
        if billing.patient_id != self.patient_id:
            logger.warning(
                f"计费 patient_id ({billing.patient_id}) 与时间链 patient_id ({self.patient_id}) 不匹配，跳过"
            )
            return

        event = TimelineEvent(
            patient_id=billing.patient_id,
            event_type=EventType.EVENT_BILLING,
            timestamp=billing.bill_time,
            source_record=billing,
            details={
                "bill_id": billing.bill_id,
                "order_id": billing.order_id,
                "amount": billing.amount,
                "item_name": billing.item_name,
                "dept": billing.dept,
            }
        )
        self.events.append(event)

    def add_emr(self, emr: EMRRecord) -> None:
        """添加病历记录"""
        if not emr.patient_id:
            logger.warning("病历记录缺少 patient_id，跳过")
            return
        if emr.patient_id != self.patient_id:
            logger.warning(
                f"病历 patient_id ({emr.patient_id}) 与时间链 patient_id ({self.patient_id}) 不匹配，跳过"
            )
            return

        event = TimelineEvent(
            patient_id=emr.patient_id,
            event_type=EventType.EVENT_EMR_WRITE,
            timestamp=emr.write_time,
            source_record=emr,
            details={
                "emr_id": emr.emr_id,
                "record_type": emr.record_type,
                "author_id": emr.author_id,
                "dept": emr.dept,
                "content_summary": emr.content_summary,
            }
        )
        self.events.append(event)

    def add_admission(self, admission_time: datetime, dept: str = "") -> None:
        """添加入院事件"""
        event = TimelineEvent(
            patient_id=self.patient_id,
            event_type=EventType.EVENT_ADMISSION,
            timestamp=admission_time,
            source_record=None,
            details={"dept": dept}
        )
        self.events.append(event)

    def add_discharge(self, discharge_time: datetime, dept: str = "") -> None:
        """添加出院事件"""
        event = TimelineEvent(
            patient_id=self.patient_id,
            event_type=EventType.EVENT_DISCHARGE,
            timestamp=discharge_time,
            source_record=None,
            details={"dept": dept}
        )
        self.events.append(event)

    def build(self) -> List[TimelineEvent]:
        """
        按时间戳排序，返回完整时间链事件列表。

        Returns:
            按时间排序的事件列表
        """
        # 按时间戳排序
        sorted_events = sorted(self.events, key=lambda e: e.timestamp)
        return sorted_events

    def get_events_by_type(self, event_type: EventType) -> List[TimelineEvent]:
        """获取指定类型的所有事件"""
        return [e for e in self.events if e.event_type == event_type]

    def get_all_timestamps(self) -> List[datetime]:
        """获取所有事件的时间戳列表"""
        return [e.timestamp for e in self.events]


class TimelineBuilder:
    """
    时间链构建器

    负责从多个数据源构建所有患者的时间链。
    """

    def __init__(self):
        self._timelines: Dict[str, PatientTimeline] = {}
        self._processed_patients: set = set()

    def get_or_create_timeline(self, patient_id: str) -> PatientTimeline:
        """获取或创建患者时间链"""
        if patient_id not in self._timelines:
            self._timelines[patient_id] = PatientTimeline(patient_id=patient_id)
        return self._timelines[patient_id]

    def add_orders(self, orders: List[OrderRecord]) -> None:
        """批量添加医嘱记录"""
        for order in orders:
            if not order.patient_id:
                logger.warning(f"医嘱记录缺少 patient_id，跳过: {order}")
                continue
            timeline = self.get_or_create_timeline(order.patient_id)
            timeline.add_order(order)
            self._processed_patients.add(order.patient_id)

    def add_billings(self, billings: List[BillingRecord]) -> None:
        """批量添加计费记录"""
        for billing in billings:
            if not billing.patient_id:
                logger.warning(f"计费记录缺少 patient_id，跳过: {billing}")
                continue
            timeline = self.get_or_create_timeline(billing.patient_id)
            timeline.add_billing(billing)
            self._processed_patients.add(billing.patient_id)

    def add_emrs(self, emrs: List[EMRRecord]) -> None:
        """批量添加病历记录"""
        for emr in emrs:
            if not emr.patient_id:
                logger.warning(f"病历记录缺少 patient_id，跳过: {emr}")
                continue
            timeline = self.get_or_create_timeline(emr.patient_id)
            timeline.add_emr(emr)
            self._processed_patients.add(emr.patient_id)

    def build(self) -> Dict[str, PatientTimeline]:
        """
        构建所有患者的时间链。

        Returns:
            患者 ID -> PatientTimeline 的字典
        """
        result = {}
        for patient_id, timeline in self._timelines.items():
            # 对每个时间链进行排序
            timeline.events = timeline.build()
            result[patient_id] = timeline

        logger.info(f"时间链构建完成，共处理 {len(result)} 个患者")
        return result

    def get_all_timelines(self) -> Dict[str, PatientTimeline]:
        """获取所有已构建的时间链"""
        return self._timelines

    def get_patient_timeline(self, patient_id: str) -> Optional[PatientTimeline]:
        """获取指定患者的时间链"""
        return self._timelines.get(patient_id)

    def get_all_patient_ids(self) -> List[str]:
        """获取所有已处理的患者 ID"""
        return list(self._processed_patients)
