"""
矛盾检测规则引擎

实现 4 种时间矛盾检测规则：
1. BILLING_BEFORE_ORDER：先计费后补写（计费时间 < 关联医嘱开具时间）
2. ORDER_BEFORE_ADMISSION：医嘱时间早于入院
3. EMR_WRITE_BEFORE_ORDER：病历书写早于医嘱
4. EXEC_BEFORE_ORDER：执行时间早于医嘱
"""

import logging
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from .timeline_builder import EventType, PatientTimeline, TimelineBuilder, TimelineEvent

logger = logging.getLogger(__name__)


class ContradictionType(Enum):
    """矛盾类型枚举"""
    BILLING_BEFORE_ORDER = "BILLING_BEFORE_ORDER"  # 先计费后补写
    ORDER_BEFORE_ADMISSION = "ORDER_BEFORE_ADMISSION"  # 医嘱时间早于入院
    EMR_WRITE_BEFORE_ORDER = "EMR_WRITE_BEFORE_ORDER"  # 病历书写早于医嘱
    EXEC_BEFORE_ORDER = "EXEC_BEFORE_ORDER"  # 执行时间早于医嘱


class Severity(Enum):
    """严重程度枚举"""
    CRITICAL = "CRITICAL"  # 直接违规
    WARNING = "WARNING"  # 疑似矛盾
    INFO = "INFO"  # 需人工确认


class RemediationStatus(Enum):
    """整改状态枚举"""
    PENDING = "PENDING"  # 待整改
    IN_PROGRESS = "IN_PROGRESS"  # 整改中
    RESOLVED = "RESOLVED"  # 已完成


@dataclass
class Contradiction:
    """矛盾实体"""
    patient_id: str
    contradiction_type: ContradictionType
    timestamp_a: datetime  # 较早时间戳
    timestamp_b: datetime  # 较晚时间戳
    record_a: Any  # 较早记录
    record_b: Any  # 较晚记录
    severity: Severity
    description: str = ""
    status: RemediationStatus = RemediationStatus.PENDING
    resolved_at: Optional[datetime] = None
    resolved_by: str = ""

    def __repr__(self) -> str:
        return (f"Contradiction(patient_id={self.patient_id}, "
                f"type={self.contradiction_type.value}, "
                f"severity={self.severity.value}, "
                f"status={self.status.value}, "
                f"time_a={self.timestamp_a}, time_b={self.timestamp_b})")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "contradiction_type": self.contradiction_type.value,
            "timestamp_a": self.timestamp_a.isoformat() if isinstance(self.timestamp_a, datetime) else str(self.timestamp_a),
            "timestamp_b": self.timestamp_b.isoformat() if isinstance(self.timestamp_b, datetime) else str(self.timestamp_b),
            "record_a": self._serialize_record(self.record_a),
            "record_b": self._serialize_record(self.record_b),
            "severity": self.severity.value,
            "description": self.description,
            "status": self.status.value,
            "resolved_at": self.resolved_at.isoformat() if self.resolved_at else None,
            "resolved_by": self.resolved_by,
        }

    def _serialize_record(self, record: Any) -> Optional[Dict[str, Any]]:
        """序列化记录对象"""
        if record is None:
            return None
        if hasattr(record, 'to_dict'):
            return record.to_dict()
        if isinstance(record, dict):
            return record
        return str(record)


class ContradictionDetector:
    """
    矛盾检测器

    实现 4 种时间矛盾检测规则。
    """

    def __init__(self):
        self._contradictions: List[Contradiction] = []

    def detect_billing_before_order(
        self, timeline: PatientTimeline
    ) -> List[Contradiction]:
        """
        规则1：检测先计费后补写

        计费时间 < 关联医嘱开具时间

        Args:
            timeline: 患者时间链

        Returns:
            矛盾列表
        """
        contradictions = []
        billing_events = timeline.get_events_by_type(EventType.EVENT_BILLING)
        order_events = timeline.get_events_by_type(EventType.EVENT_ORDER)

        # 构建 order_id -> order_event 的映射
        order_by_id: Dict[str, TimelineEvent] = {}
        for order_event in order_events:
            order_id = order_event.details.get("order_id")
            if order_id:
                order_by_id[order_id] = order_event

        for billing_event in billing_events:
            order_id = billing_event.details.get("order_id")
            if not order_id:
                continue

            # 查找关联的医嘱
            order_event = order_by_id.get(order_id)
            if not order_event:
                continue

            # 计费时间 < 医嘱开具时间 → 矛盾
            if billing_event.timestamp < order_event.timestamp:
                contradiction = Contradiction(
                    patient_id=timeline.patient_id,
                    contradiction_type=ContradictionType.BILLING_BEFORE_ORDER,
                    timestamp_a=billing_event.timestamp,
                    timestamp_b=order_event.timestamp,
                    record_a=billing_event.source_record,
                    record_b=order_event.source_record,
                    severity=Severity.CRITICAL,
                    description=f"计费时间（{billing_event.timestamp}）早于关联医嘱开具时间（{order_event.timestamp}），涉嫌先计费后补写"
                )
                contradictions.append(contradiction)
                logger.warning(
                    f"检测到先计费后补写矛盾：patient_id={timeline.patient_id}, "
                    f"bill_time={billing_event.timestamp}, order_time={order_event.timestamp}"
                )

        return contradictions

    def detect_order_before_admission(
        self, timeline: PatientTimeline
    ) -> List[Contradiction]:
        """
        规则2：检测医嘱时间早于入院

        医嘱开具时间 < 入院时间

        Args:
            timeline: 患者时间链

        Returns:
            矛盾列表
        """
        contradictions = []
        order_events = timeline.get_events_by_type(EventType.EVENT_ORDER)
        admission_events = timeline.get_events_by_type(EventType.EVENT_ADMISSION)

        if not admission_events:
            # 无入院记录，无法检测
            return contradictions

        # 取最早的入院时间
        admission_time = min(e.timestamp for e in admission_events)

        for order_event in order_events:
            # 医嘱开具时间 < 入院时间 → 矛盾
            if order_event.timestamp < admission_time:
                contradiction = Contradiction(
                    patient_id=timeline.patient_id,
                    contradiction_type=ContradictionType.ORDER_BEFORE_ADMISSION,
                    timestamp_a=order_event.timestamp,
                    timestamp_b=admission_time,
                    record_a=order_event.source_record,
                    record_b=None,
                    severity=Severity.WARNING,
                    description=f"医嘱开具时间（{order_event.timestamp}）早于入院时间（{admission_time}），时间逻辑异常"
                )
                contradictions.append(contradiction)
                logger.warning(
                    f"检测到医嘱时间早于入院矛盾：patient_id={timeline.patient_id}, "
                    f"order_time={order_event.timestamp}, admission_time={admission_time}"
                )

        return contradictions

    def detect_emr_write_before_order(
        self, timeline: PatientTimeline
    ) -> List[Contradiction]:
        """
        规则3：检测病历书写早于医嘱

        病历书写时间 < 关联医嘱开具时间

        注意：此规则仅检测"时间逻辑异常"，不涉及病历内容审查。

        Args:
            timeline: 患者时间链

        Returns:
            矛盾列表
        """
        contradictions = []
        emr_events = timeline.get_events_by_type(EventType.EVENT_EMR_WRITE)
        order_events = timeline.get_events_by_type(EventType.EVENT_ORDER)

        # 构建 order_id -> order_event 的映射
        order_by_id: Dict[str, TimelineEvent] = {}
        for order_event in order_events:
            order_id = order_event.details.get("order_id")
            if order_id:
                order_by_id[order_id] = order_event

        for emr_event in emr_events:
            # 护理记录类病历可能与执行时间相关，这里简化处理
            # 查找关联医嘱（通过 content_summary 或其他字段匹配）
            record_type = emr_event.details.get("record_type", "")

            # 如果是护理记录或执行记录，跳过（由 EXEC_BEFORE_ORDER 规则处理）
            if "护理" in record_type or "执行" in record_type:
                continue

            # 病历书写时间早于所有医嘱 → 矛盾
            if order_events and emr_event.timestamp < min(o.timestamp for o in order_events):
                contradiction = Contradiction(
                    patient_id=timeline.patient_id,
                    contradiction_type=ContradictionType.EMR_WRITE_BEFORE_ORDER,
                    timestamp_a=emr_event.timestamp,
                    timestamp_b=min(o.timestamp for o in order_events),
                    record_a=emr_event.source_record,
                    record_b=order_events[0].source_record if order_events else None,
                    severity=Severity.INFO,
                    description=f"病历书写时间（{emr_event.timestamp}）早于首条医嘱开具时间（{min(o.timestamp for o in order_events)}），需人工确认是否时间记录错误"
                )
                contradictions.append(contradiction)
                logger.info(
                    f"检测到病历书写早于医嘱矛盾：patient_id={timeline.patient_id}, "
                    f"emr_time={emr_event.timestamp}, first_order_time={min(o.timestamp for o in order_events)}"
                )

        return contradictions

    def detect_exec_before_order(
        self, timeline: PatientTimeline
    ) -> List[Contradiction]:
        """
        规则4：检测执行时间早于医嘱

        护理执行时间 < 关联医嘱开具时间

        注意：此规则需要计费记录中的执行时间字段。
        如果计费记录中没有执行时间，此规则返回空列表。

        Args:
            timeline: 患者时间链

        Returns:
            矛盾列表
        """
        contradictions = []
        billing_events = timeline.get_events_by_type(EventType.EVENT_BILLING)
        order_events = timeline.get_events_by_type(EventType.EVENT_ORDER)

        # 构建 order_id -> order_event 的映射
        order_by_id: Dict[str, TimelineEvent] = {}
        for order_event in order_events:
            order_id = order_event.details.get("order_id")
            if order_id:
                order_by_id[order_id] = order_event

        for billing_event in billing_events:
            order_id = billing_event.details.get("order_id")
            if not order_id:
                continue

            # 查找关联的医嘱
            order_event = order_by_id.get(order_id)
            if not order_event:
                continue

            # 检查是否是护理/执行类计费项目
            item_name = billing_event.details.get("item_name", "")
            if "护理" not in item_name and "执行" not in item_name:
                continue

            # 计费时间（可作为执行时间参考）< 医嘱开具时间 → 矛盾
            if billing_event.timestamp < order_event.timestamp:
                contradiction = Contradiction(
                    patient_id=timeline.patient_id,
                    contradiction_type=ContradictionType.EXEC_BEFORE_ORDER,
                    timestamp_a=billing_event.timestamp,
                    timestamp_b=order_event.timestamp,
                    record_a=billing_event.source_record,
                    record_b=order_event.source_record,
                    severity=Severity.WARNING,
                    description=f"护理执行时间（{billing_event.timestamp}）早于关联医嘱开具时间（{order_event.timestamp}），执行时间逻辑异常"
                )
                contradictions.append(contradiction)
                logger.warning(
                    f"检测到执行时间早于医嘱矛盾：patient_id={timeline.patient_id}, "
                    f"exec_time={billing_event.timestamp}, order_time={order_event.timestamp}"
                )

        return contradictions

    def detect_all(
        self, timeline: PatientTimeline
    ) -> List[Contradiction]:
        """
        运行所有矛盾检测规则

        Args:
            timeline: 患者时间链

        Returns:
            所有检测到的矛盾列表
        """
        all_contradictions = []

        # 规则1：先计费后补写
        contradictions_1 = self.detect_billing_before_order(timeline)
        all_contradictions.extend(contradictions_1)

        # 规则2：医嘱时间早于入院
        contradictions_2 = self.detect_order_before_admission(timeline)
        all_contradictions.extend(contradictions_2)

        # 规则3：病历书写早于医嘱
        contradictions_3 = self.detect_emr_write_before_order(timeline)
        all_contradictions.extend(contradictions_3)

        # 规则4：执行时间早于医嘱
        contradictions_4 = self.detect_exec_before_order(timeline)
        all_contradictions.extend(contradictions_4)

        logger.info(
            f"矛盾检测完成：patient_id={timeline.patient_id}, "
            f"共检测到 {len(all_contradictions)} 个矛盾"
        )

        return all_contradictions

    def detect_all_timelines(
        self, timelines: Dict[str, PatientTimeline]
    ) -> List[Contradiction]:
        """
        检测所有患者时间链中的矛盾

        Args:
            timelines: 患者 ID -> PatientTimeline 的字典

        Returns:
            所有矛盾列表
        """
        all_contradictions = []
        for patient_id, timeline in timelines.items():
            contradictions = self.detect_all(timeline)
            all_contradictions.extend(contradictions)

        logger.info(f"批量矛盾检测完成：共检测 {len(timelines)} 个患者，"
                   f"发现 {len(all_contradictions)} 个矛盾")
        return all_contradictions

    def get_contradictions_by_type(
        self, contradictions: List[Contradiction], contradiction_type: ContradictionType
    ) -> List[Contradiction]:
        """按矛盾类型筛选"""
        return [c for c in contradictions if c.contradiction_type == contradiction_type]

    def get_contradictions_by_severity(
        self, contradictions: List[Contradiction], severity: Severity
    ) -> List[Contradiction]:
        """按严重程度筛选"""
        return [c for c in contradictions if c.severity == severity]

    def get_contradictions_by_patient(
        self, contradictions: List[Contradiction], patient_id: str
    ) -> List[Contradiction]:
        """按患者 ID 筛选"""
        return [c for c in contradictions if c.patient_id == patient_id]

    def get_statistics(
        self, contradictions: List[Contradiction]
    ) -> Dict[str, Any]:
        """
        获取矛盾统计信息

        Args:
            contradictions: 矛盾列表

        Returns:
            统计信息字典
        """
        total = len(contradictions)
        by_type = {}
        by_severity = {}
        by_patient = {}

        for c in contradictions:
            # 按类型统计
            type_name = c.contradiction_type.value
            by_type[type_name] = by_type.get(type_name, 0) + 1

            # 按严重程度统计
            severity_name = c.severity.value
            by_severity[severity_name] = by_severity.get(severity_name, 0) + 1

            # 按患者统计
            by_patient[c.patient_id] = by_patient.get(c.patient_id, 0) + 1

        return {
            "total": total,
            "by_type": by_type,
            "by_severity": by_severity,
            "by_patient": by_patient,
        }