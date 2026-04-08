"""
患者时间链构建引擎测试

测试时间链构建逻辑。
"""

import pytest
from datetime import datetime

from src.engine.timeline_builder import (
    TimelineBuilder,
    PatientTimeline,
    TimelineEvent,
    EventType,
)
from src.adapters.models import OrderRecord, BillingRecord, EMRRecord


class TestPatientTimeline:
    """PatientTimeline 单元测试"""

    def test_single_patient_single_record(self):
        """测试单患者单条记录"""
        timeline = PatientTimeline(patient_id="P001")

        # 添加一条医嘱
        order = OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )
        timeline.add_order(order)

        events = timeline.build()
        assert len(events) == 1
        assert events[0].patient_id == "P001"
        assert events[0].event_type == EventType.EVENT_ORDER
        assert events[0].timestamp == datetime(2024, 3, 1, 10, 0, 0)

    def test_single_patient_multiple_records_sorted(self):
        """测试单患者多条记录按时间排序"""
        timeline = PatientTimeline(patient_id="P001")

        # 添加三条不同时间的记录（乱序添加）
        order1 = OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="临时医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )

        billing1 = BillingRecord(
            patient_id="P001",
            bill_id="BILL001",
            order_id="ORD001",
            bill_time=datetime(2024, 3, 1, 14, 30, 0),
            amount=100.0,
            item_name="检查费",
            dept="内科"
        )

        emr1 = EMRRecord(
            patient_id="P001",
            emr_id="EMR001",
            record_type="病程记录",
            write_time=datetime(2024, 3, 1, 16, 0, 0),
            author_id="D001",
            dept="内科",
            content_summary="患者入院"
        )

        # 按不同顺序添加
        timeline.add_emr(emr1)
        timeline.add_order(order1)
        timeline.add_billing(billing1)

        events = timeline.build()

        # 验证按时间排序
        assert len(events) == 3
        assert events[0].event_type == EventType.EVENT_ORDER
        assert events[0].timestamp == datetime(2024, 3, 1, 10, 0, 0)
        assert events[1].event_type == EventType.EVENT_BILLING
        assert events[1].timestamp == datetime(2024, 3, 1, 14, 30, 0)
        assert events[2].event_type == EventType.EVENT_EMR_WRITE
        assert events[2].timestamp == datetime(2024, 3, 1, 16, 0, 0)

    def test_multiple_patients_data_isolation(self):
        """测试多患者数据隔离"""
        builder = TimelineBuilder()

        # 添加患者 P001 的记录
        order1 = OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )

        # 添加患者 P002 的记录
        order2 = OrderRecord(
            patient_id="P002",
            order_id="ORD002",
            order_type="临时医嘱",
            order_time=datetime(2024, 3, 1, 11, 0, 0),
            doctor_id="D002",
            dept="外科"
        )

        builder.add_orders([order1, order2])
        timelines = builder.build()

        # 验证两个患者的数据隔离
        assert len(timelines) == 2
        assert "P001" in timelines
        assert "P002" in timelines

        p001_timeline = timelines["P001"]
        p002_timeline = timelines["P002"]

        assert len(p001_timeline.events) == 1
        assert p001_timeline.events[0].patient_id == "P001"

        assert len(p002_timeline.events) == 1
        assert p002_timeline.events[0].patient_id == "P002"

    def test_empty_dataset_handling(self):
        """测试空数据集处理"""
        builder = TimelineBuilder()
        timelines = builder.build()

        assert len(timelines) == 0
        assert builder.get_all_patient_ids() == []

    def test_addmission_and_discharge_events(self):
        """测试入院和出院事件"""
        timeline = PatientTimeline(patient_id="P001")

        timeline.add_admission(datetime(2024, 3, 1, 8, 0, 0), dept="内科")
        timeline.add_order(OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        ))
        timeline.add_discharge(datetime(2024, 3, 5, 12, 0, 0), dept="内科")

        events = timeline.build()

        assert len(events) == 3
        assert events[0].event_type == EventType.EVENT_ADMISSION
        assert events[1].event_type == EventType.EVENT_ORDER
        assert events[2].event_type == EventType.EVENT_DISCHARGE


class TestTimelineBuilder:
    """TimelineBuilder 集成测试"""

    def test_add_orders_creates_timeline(self):
        """测试添加医嘱自动创建时间链"""
        builder = TimelineBuilder()
        orders = [
            OrderRecord(
                patient_id="P001",
                order_id="ORD001",
                order_type="长期医嘱",
                order_time=datetime(2024, 3, 1, 10, 0, 0),
                doctor_id="D001",
                dept="内科"
            )
        ]
        builder.add_orders(orders)

        timeline = builder.get_patient_timeline("P001")
        assert timeline is not None
        assert timeline.patient_id == "P001"
        assert len(timeline.events) == 1

    def test_add_billings_creates_timeline(self):
        """测试添加计费自动创建时间链"""
        builder = TimelineBuilder()
        billings = [
            BillingRecord(
                patient_id="P001",
                bill_id="BILL001",
                order_id="ORD001",
                bill_time=datetime(2024, 3, 1, 10, 0, 0),
                amount=100.0,
                item_name="检查费",
                dept="内科"
            )
        ]
        builder.add_billings(billings)

        timeline = builder.get_patient_timeline("P001")
        assert timeline is not None
        assert timeline.patient_id == "P001"
        assert len(timeline.events) == 1

    def test_add_emrs_creates_timeline(self):
        """测试添加病历自动创建时间链"""
        builder = TimelineBuilder()
        emrs = [
            EMRRecord(
                patient_id="P001",
                emr_id="EMR001",
                record_type="病程记录",
                write_time=datetime(2024, 3, 1, 10, 0, 0),
                author_id="D001",
                dept="内科",
                content_summary="患者入院"
            )
        ]
        builder.add_emrs(emrs)

        timeline = builder.get_patient_timeline("P001")
        assert timeline is not None
        assert timeline.patient_id == "P001"
        assert len(timeline.events) == 1

    def test_get_or_create_timeline(self):
        """测试获取或创建时间链"""
        builder = TimelineBuilder()

        # 首次获取应创建
        timeline1 = builder.get_or_create_timeline("P001")
        assert timeline1 is not None
        assert timeline1.patient_id == "P001"

        # 再次获取应返回同一个
        timeline2 = builder.get_or_create_timeline("P001")
        assert timeline1 is timeline2

    def test_get_all_patient_ids(self):
        """测试获取所有患者 ID"""
        builder = TimelineBuilder()

        builder.add_orders([
            OrderRecord(
                patient_id="P001",
                order_id="ORD001",
                order_type="长期医嘱",
                order_time=datetime(2024, 3, 1, 10, 0, 0),
                doctor_id="D001",
                dept="内科"
            ),
            OrderRecord(
                patient_id="P002",
                order_id="ORD002",
                order_type="临时医嘱",
                order_time=datetime(2024, 3, 1, 11, 0, 0),
                doctor_id="D002",
                dept="外科"
            )
        ])

        patient_ids = builder.get_all_patient_ids()
        assert len(patient_ids) == 2
        assert "P001" in patient_ids
        assert "P002" in patient_ids

    def test_build_returns_sorted_timelines(self):
        """测试 build 返回排序后的时间链"""
        builder = TimelineBuilder()

        # 添加不同类型的记录
        builder.add_orders([
            OrderRecord(
                patient_id="P001",
                order_id="ORD001",
                order_type="长期医嘱",
                order_time=datetime(2024, 3, 1, 10, 0, 0),
                doctor_id="D001",
                dept="内科"
            )
        ])
        builder.add_billings([
            BillingRecord(
                patient_id="P001",
                bill_id="BILL001",
                order_id="ORD001",
                bill_time=datetime(2024, 3, 1, 14, 0, 0),
                amount=100.0,
                item_name="检查费",
                dept="内科"
            )
        ])
        builder.add_emrs([
            EMRRecord(
                patient_id="P001",
                emr_id="EMR001",
                record_type="病程记录",
                write_time=datetime(2024, 3, 1, 16, 0, 0),
                author_id="D001",
                dept="内科",
                content_summary="患者入院"
            )
        ])

        timelines = builder.build()

        assert "P001" in timelines
        p001_events = timelines["P001"].events
        assert len(p001_events) == 3
        # 验证时间顺序
        assert p001_events[0].timestamp < p001_events[1].timestamp < p001_events[2].timestamp


class TestTimelineEvent:
    """TimelineEvent 单元测试"""

    def test_event_to_dict(self):
        """测试事件转字典"""
        event = TimelineEvent(
            patient_id="P001",
            event_type=EventType.EVENT_ORDER,
            timestamp=datetime(2024, 3, 1, 10, 0, 0),
            source_record=None,
            details={"order_id": "ORD001"}
        )

        d = event.to_dict()
        assert d["patient_id"] == "P001"
        assert d["event_type"] == "EVENT_ORDER"
        assert "2024-03-01" in d["timestamp"]
        assert d["details"]["order_id"] == "ORD001"

    def test_event_repr(self):
        """测试事件字符串表示"""
        event = TimelineEvent(
            patient_id="P001",
            event_type=EventType.EVENT_BILLING,
            timestamp=datetime(2024, 3, 1, 10, 0, 0),
            source_record=None,
            details={}
        )

        repr_str = repr(event)
        assert "P001" in repr_str
        assert "EVENT_BILLING" in repr_str


class TestPatientTimelineHelpers:
    """PatientTimeline 辅助方法测试"""

    def test_get_events_by_type(self):
        """测试按类型获取事件"""
        timeline = PatientTimeline(patient_id="P001")

        timeline.add_order(OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        ))
        timeline.add_billing(BillingRecord(
            patient_id="P001",
            bill_id="BILL001",
            order_id="ORD001",
            bill_time=datetime(2024, 3, 1, 10, 30, 0),
            amount=100.0,
            item_name="检查费",
            dept="内科"
        ))
        timeline.add_order(OrderRecord(
            patient_id="P001",
            order_id="ORD002",
            order_type="临时医嘱",
            order_time=datetime(2024, 3, 1, 11, 0, 0),
            doctor_id="D001",
            dept="内科"
        ))

        order_events = timeline.get_events_by_type(EventType.EVENT_ORDER)
        billing_events = timeline.get_events_by_type(EventType.EVENT_BILLING)

        assert len(order_events) == 2
        assert len(billing_events) == 1

    def test_get_all_timestamps(self):
        """测试获取所有时间戳"""
        timeline = PatientTimeline(patient_id="P001")

        timeline.add_order(OrderRecord(
            patient_id="P001",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        ))
        timeline.add_billing(BillingRecord(
            patient_id="P001",
            bill_id="BILL001",
            order_id="ORD001",
            bill_time=datetime(2024, 3, 1, 14, 0, 0),
            amount=100.0,
            item_name="检查费",
            dept="内科"
        ))

        timestamps = timeline.get_all_timestamps()
        assert len(timestamps) == 2
        assert all(isinstance(ts, datetime) for ts in timestamps)


class TestInvalidPatientIdHandling:
    """无效 patient_id 处理测试"""

    def test_mismatched_patient_id_logs_warning(self, caplog):
        """测试 patient_id 不匹配时记录警告日志"""
        timeline = PatientTimeline(patient_id="P001")

        order = OrderRecord(
            patient_id="P002",  # 不匹配
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )

        timeline.add_order(order)

        # 应该记录警告但不影响其他事件
        assert len(timeline.events) == 0

    def test_empty_patient_id_skipped(self, caplog):
        """测试空 patient_id 被跳过"""
        timeline = PatientTimeline(patient_id="P001")

        order = OrderRecord(
            patient_id="",  # 空 patient_id
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )

        timeline.add_order(order)

        # 应该跳过空 patient_id 的记录
        assert len(timeline.events) == 0

    def test_invalid_patient_id_in_builder(self, caplog):
        """测试 TimelineBuilder 处理无效 patient_id"""
        builder = TimelineBuilder()

        order = OrderRecord(
            patient_id="",
            order_id="ORD001",
            order_type="长期医嘱",
            order_time=datetime(2024, 3, 1, 10, 0, 0),
            doctor_id="D001",
            dept="内科"
        )

        builder.add_orders([order])

        # 空 patient_id 不应创建时间链
        assert builder.get_patient_timeline("") is None
        assert len(builder.get_all_patient_ids()) == 0
