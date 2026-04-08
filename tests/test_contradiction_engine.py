"""
矛盾检测规则引擎测试

测试 4 种矛盾检测规则：
1. BILLING_BEFORE_ORDER：先计费后补写（计费时间 < 关联医嘱开具时间）
2. ORDER_BEFORE_ADMISSION：医嘱时间早于入院
3. EMR_WRITE_BEFORE_ORDER：病历书写早于医嘱
4. EXEC_BEFORE_ORDER：执行时间早于医嘱
"""

import json
import os
import pytest
from datetime import datetime, timedelta

from src.adapters.csv_adapter import OrderAdapter, BillingAdapter, EMRAdapter
from src.adapters.models import OrderRecord, BillingRecord, EMRRecord
from src.engine.timeline_builder import EventType, PatientTimeline, TimelineBuilder
from src.engine.contradiction_engine import (
    ContradictionDetector,
    ContradictionType,
    Severity,
)

# 获取测试数据路径
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


def load_ground_truth():
    """加载真实矛盾数据"""
    with open(os.path.join(DATA_DIR, "ground_truth.json"), encoding="utf-8") as f:
        return json.load(f)


def get_patient_data(patient_id):
    """获取指定患者的模拟数据"""
    orders = OrderAdapter.read_orders(os.path.join(DATA_DIR, "orders_sim.csv"))
    billings = BillingAdapter.read_billing(os.path.join(DATA_DIR, "billing_sim.csv"))
    emrs = EMRAdapter.read_emr(os.path.join(DATA_DIR, "emr_sim.csv"))

    patient_orders = [o for o in orders if o.patient_id == patient_id]
    patient_billings = [b for b in billings if b.patient_id == patient_id]
    patient_emrs = [e for e in emrs if e.patient_id == patient_id]

    return patient_orders, patient_billings, patient_emrs


def build_timeline_for_patient(patient_id):
    """为指定患者构建时间链（不自动添加 admission）"""
    orders, billings, emrs = get_patient_data(patient_id)

    builder = TimelineBuilder()
    builder.add_orders(orders)
    builder.add_billings(billings)
    builder.add_emrs(emrs)

    timelines = builder.build()
    return timelines.get(patient_id)


def build_timeline_with_admission_before_order(patient_id):
    """为测试 ORDER_BEFORE_ADMISSION 构建时间链：入院在订单之后（会触发矛盾）"""
    orders, billings, emrs = get_patient_data(patient_id)
    if not orders:
        return None

    builder = TimelineBuilder()
    builder.add_orders(orders)
    builder.add_billings(billings)
    builder.add_emrs(emrs)

    # 入院时间在订单之后（会导致 ORDER_BEFORE_ADMISSION）
    admission_time = max(o.order_time for o in orders) + timedelta(days=1)
    timeline = builder.get_or_create_timeline(patient_id)
    timeline.add_admission(admission_time)

    timelines = builder.build()
    return timelines.get(patient_id)


class TestBillingBeforeOrder:
    """测试 detect_billing_before_order 规则"""

    def test_detect_billing_before_order_p0901(self):
        """测试 P0901：先计费后补写"""
        timeline = build_timeline_for_patient("P0901")
        assert timeline is not None, "P0901 应该有数据"

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) > 0, "应检测到 BILLING_BEFORE_ORDER 矛盾"
        assert all(
            c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER
            for c in contradictions
        ), "矛盾类型应为 BILLING_BEFORE_ORDER"
        assert all(
            c.severity == Severity.CRITICAL for c in contradictions
        ), "严重程度应为 CRITICAL"

    def test_detect_billing_before_order_p0902(self):
        """测试 P0902：先计费后补写"""
        timeline = build_timeline_for_patient("P0902")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER for c in contradictions)

    def test_detect_billing_before_order_p0903(self):
        """测试 P0903：先计费后补写"""
        timeline = build_timeline_for_patient("P0903")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER for c in contradictions)

    def test_detect_billing_before_order_p0904(self):
        """测试 P0904：先计费后补写"""
        timeline = build_timeline_for_patient("P0904")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER for c in contradictions)

    def test_detect_billing_before_order_p0905(self):
        """测试 P0905：先计费后补写"""
        timeline = build_timeline_for_patient("P0905")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER for c in contradictions)

    def test_detect_billing_before_order_ground_truth(self):
        """使用 ground_truth.json 验证：P0901-P0905 应该有 BILLING_BEFORE_ORDER"""
        ground_truth = load_ground_truth()
        billing_patients = [
            pid for pid, info in ground_truth["contradictions"].items()
            if info["type"] == "BILLING_BEFORE_ORDER"
        ]

        detector = ContradictionDetector()
        for patient_id in billing_patients:
            timeline = build_timeline_for_patient(patient_id)
            if timeline is not None:
                contradictions = detector.detect_billing_before_order(timeline)
                assert len(contradictions) > 0, f"{patient_id} 应检测到 BILLING_BEFORE_ORDER"

    def test_billing_after_order_no_contradiction(self):
        """测试计费在医嘱之后（正常情况）"""
        # 创建测试时间线：计费时间 > 医嘱时间
        timeline = PatientTimeline(patient_id="TEST001")

        order_time = datetime(2024, 3, 1, 10, 0, 0)
        billing_time = datetime(2024, 3, 1, 12, 0, 0)

        order = OrderRecord(
            patient_id="TEST001",
            order_id="ORD001",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        billing = BillingRecord(
            patient_id="TEST001",
            bill_id="BILL001",
            order_id="ORD001",
            bill_time=billing_time,
            amount=100.0,
            item_name="检查费",
            dept="内科"
        )

        timeline.add_order(order)
        timeline.add_billing(billing)

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) == 0, "计费在医嘱之后不应有矛盾"

    def test_billing_before_order_detects_contradiction(self):
        """测试计费在医嘱之前（矛盾情况）"""
        timeline = PatientTimeline(patient_id="TEST002")

        order_time = datetime(2024, 3, 1, 12, 0, 0)
        billing_time = datetime(2024, 3, 1, 10, 0, 0)

        order = OrderRecord(
            patient_id="TEST002",
            order_id="ORD002",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        billing = BillingRecord(
            patient_id="TEST002",
            bill_id="BILL002",
            order_id="ORD002",
            bill_time=billing_time,
            amount=100.0,
            item_name="检查费",
            dept="内科"
        )

        timeline.add_order(order)
        timeline.add_billing(billing)

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        assert len(contradictions) == 1, "应检测到 1 个矛盾"
        assert contradictions[0].contradiction_type == ContradictionType.BILLING_BEFORE_ORDER
        assert contradictions[0].severity == Severity.CRITICAL
        assert contradictions[0].timestamp_a == billing_time
        assert contradictions[0].timestamp_b == order_time


class TestOrderBeforeAdmission:
    """测试 detect_order_before_admission 规则"""

    def test_detect_order_before_admission_p0906(self):
        """测试 P0906：医嘱时间早于入院"""
        timeline = build_timeline_with_admission_before_order("P0906")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) > 0, "应检测到 ORDER_BEFORE_ADMISSION 矛盾"
        assert all(
            c.contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION
            for c in contradictions
        ), "矛盾类型应为 ORDER_BEFORE_ADMISSION"
        assert all(
            c.severity == Severity.WARNING for c in contradictions
        ), "严重程度应为 WARNING"

    def test_detect_order_before_admission_p0907(self):
        """测试 P0907：医嘱时间早于入院"""
        timeline = build_timeline_with_admission_before_order("P0907")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION for c in contradictions)

    def test_detect_order_before_admission_p0908(self):
        """测试 P0908：医嘱时间早于入院"""
        timeline = build_timeline_with_admission_before_order("P0908")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION for c in contradictions)

    def test_detect_order_before_admission_p0909(self):
        """测试 P0909：医嘱时间早于入院"""
        timeline = build_timeline_with_admission_before_order("P0909")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION for c in contradictions)

    def test_detect_order_before_admission_p0910(self):
        """测试 P0910：医嘱时间早于入院"""
        timeline = build_timeline_with_admission_before_order("P0910")
        assert timeline is not None

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) > 0
        assert all(c.contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION for c in contradictions)

    def test_no_admission_no_contradiction(self):
        """测试无入院记录时不检测 ORDER_BEFORE_ADMISSION"""
        orders, billings, emrs = get_patient_data("P0901")

        builder = TimelineBuilder()
        builder.add_orders(orders)
        builder.add_billings(billings)
        builder.add_emrs(emrs)
        # 不添加 admission

        timelines = builder.build()
        timeline = timelines.get("P0901")

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) == 0, "无入院记录时不应检测到此矛盾"

    def test_order_after_admission_no_contradiction(self):
        """测试医嘱在入院之后（正常情况）"""
        timeline = PatientTimeline(patient_id="TEST003")

        admission_time = datetime(2024, 3, 1, 8, 0, 0)
        order_time = datetime(2024, 3, 1, 10, 0, 0)

        order = OrderRecord(
            patient_id="TEST003",
            order_id="ORD003",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        timeline.add_admission(admission_time)
        timeline.add_order(order)

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) == 0, "医嘱在入院之后不应有矛盾"

    def test_order_before_admission_detects_contradiction(self):
        """测试医嘱在入院之前（矛盾情况）"""
        timeline = PatientTimeline(patient_id="TEST004")

        admission_time = datetime(2024, 3, 1, 12, 0, 0)
        order_time = datetime(2024, 3, 1, 10, 0, 0)

        order = OrderRecord(
            patient_id="TEST004",
            order_id="ORD004",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        timeline.add_admission(admission_time)
        timeline.add_order(order)

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        assert len(contradictions) == 1, "应检测到 1 个矛盾"
        assert contradictions[0].contradiction_type == ContradictionType.ORDER_BEFORE_ADMISSION
        assert contradictions[0].severity == Severity.WARNING
        assert contradictions[0].timestamp_a == order_time
        assert contradictions[0].timestamp_b == admission_time


class TestEMRWriteBeforeOrder:
    """测试 detect_emr_write_before_order 规则"""

    def test_emr_before_order_detects_contradiction(self):
        """测试病历书写早于医嘱（矛盾情况）"""
        timeline = PatientTimeline(patient_id="TEST005")

        order_time = datetime(2024, 3, 1, 18, 0, 0)
        emr_time = datetime(2024, 3, 1, 16, 0, 0)

        order = OrderRecord(
            patient_id="TEST005",
            order_id="ORD005",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        # 非护理记录类型的病历
        emr = EMRRecord(
            patient_id="TEST005",
            emr_id="EMR005",
            record_type="病程记录",  # 不是护理记录
            write_time=emr_time,
            author_id="D001",
            dept="内科",
            content_summary="首次病程记录"
        )

        timeline.add_order(order)
        timeline.add_emr(emr)

        detector = ContradictionDetector()
        contradictions = detector.detect_emr_write_before_order(timeline)

        assert len(contradictions) == 1, "应检测到 1 个矛盾"
        assert contradictions[0].contradiction_type == ContradictionType.EMR_WRITE_BEFORE_ORDER
        assert contradictions[0].severity == Severity.INFO
        assert contradictions[0].timestamp_a == emr_time
        assert contradictions[0].timestamp_b == order_time

    def test_emr_after_order_no_contradiction(self):
        """测试病历书写在医嘱之后（正常情况）"""
        timeline = PatientTimeline(patient_id="TEST006")

        order_time = datetime(2024, 3, 1, 10, 0, 0)
        emr_time = datetime(2024, 3, 1, 12, 0, 0)

        order = OrderRecord(
            patient_id="TEST006",
            order_id="ORD006",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        emr = EMRRecord(
            patient_id="TEST006",
            emr_id="EMR006",
            record_type="病程记录",
            write_time=emr_time,
            author_id="D001",
            dept="内科",
            content_summary="病程记录"
        )

        timeline.add_order(order)
        timeline.add_emr(emr)

        detector = ContradictionDetector()
        contradictions = detector.detect_emr_write_before_order(timeline)

        assert len(contradictions) == 0, "病历在医嘱之后不应有矛盾"

    def test_nursing_record_filtered_out(self):
        """测试护理记录被正确过滤（由 EXEC_BEFORE_ORDER 处理）"""
        timeline = PatientTimeline(patient_id="TEST007")

        order_time = datetime(2024, 3, 1, 18, 0, 0)
        nursing_time = datetime(2024, 3, 1, 16, 0, 0)

        order = OrderRecord(
            patient_id="TEST007",
            order_id="ORD007",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        # 护理记录会被过滤
        nursing_emr = EMRRecord(
            patient_id="TEST007",
            emr_id="EMR007",
            record_type="护理记录",  # 护理记录会被过滤
            write_time=nursing_time,
            author_id="N001",
            dept="内科",
            content_summary="护理记录"
        )

        timeline.add_order(order)
        timeline.add_emr(nursing_emr)

        detector = ContradictionDetector()
        contradictions = detector.detect_emr_write_before_order(timeline)

        assert len(contradictions) == 0, "护理记录应被过滤，不在此规则中检测"


class TestExecBeforeOrder:
    """测试 detect_exec_before_order 规则"""

    def test_exec_before_order_detects_contradiction(self):
        """测试护理执行时间早于医嘱（矛盾情况）"""
        timeline = PatientTimeline(patient_id="TEST008")

        order_time = datetime(2024, 3, 1, 18, 0, 0)
        exec_time = datetime(2024, 3, 1, 16, 0, 0)

        order = OrderRecord(
            patient_id="TEST008",
            order_id="ORD008",
            order_type="长期医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        # 护理类计费项目
        billing = BillingRecord(
            patient_id="TEST008",
            bill_id="BILL008",
            order_id="ORD008",
            bill_time=exec_time,
            amount=50.0,
            item_name="护理费",
            dept="内科"
        )

        timeline.add_order(order)
        timeline.add_billing(billing)

        detector = ContradictionDetector()
        contradictions = detector.detect_exec_before_order(timeline)

        assert len(contradictions) == 1, "应检测到 1 个矛盾"
        assert contradictions[0].contradiction_type == ContradictionType.EXEC_BEFORE_ORDER
        assert contradictions[0].severity == Severity.WARNING

    def test_exec_after_order_no_contradiction(self):
        """测试护理执行在医嘱之后（正常情况）"""
        timeline = PatientTimeline(patient_id="TEST009")

        order_time = datetime(2024, 3, 1, 10, 0, 0)
        exec_time = datetime(2024, 3, 1, 12, 0, 0)

        order = OrderRecord(
            patient_id="TEST009",
            order_id="ORD009",
            order_type="长期医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        billing = BillingRecord(
            patient_id="TEST009",
            bill_id="BILL009",
            order_id="ORD009",
            bill_time=exec_time,
            amount=50.0,
            item_name="护理费",
            dept="内科"
        )

        timeline.add_order(order)
        timeline.add_billing(billing)

        detector = ContradictionDetector()
        contradictions = detector.detect_exec_before_order(timeline)

        assert len(contradictions) == 0, "执行在医嘱之后不应有矛盾"

    def test_non_nursing_billing_filtered_out(self):
        """测试非护理类计费项目被正确过滤"""
        timeline = PatientTimeline(patient_id="TEST010")

        order_time = datetime(2024, 3, 1, 18, 0, 0)
        billing_time = datetime(2024, 3, 1, 16, 0, 0)

        order = OrderRecord(
            patient_id="TEST010",
            order_id="ORD010",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        # 非护理类计费项目
        billing = BillingRecord(
            patient_id="TEST010",
            bill_id="BILL010",
            order_id="ORD010",
            bill_time=billing_time,
            amount=100.0,
            item_name="检查费",  # 不是护理类
            dept="内科"
        )

        timeline.add_order(order)
        timeline.add_billing(billing)

        detector = ContradictionDetector()
        contradictions = detector.detect_exec_before_order(timeline)

        assert len(contradictions) == 0, "非护理类计费应被过滤"


class TestNoContradictionDataset:
    """测试无矛盾数据集"""

    def test_empty_timeline(self):
        """测试空时间链"""
        empty_timeline = PatientTimeline(patient_id="TEST999")

        detector = ContradictionDetector()
        contradictions = detector.detect_all(empty_timeline)

        assert contradictions == [], "空时间链应返回空列表"


class TestSeverityGrading:
    """测试严重程度分级"""

    def test_billing_before_order_is_critical(self):
        """测试 BILLING_BEFORE_ORDER 严重程度为 CRITICAL"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        contradictions = detector.detect_billing_before_order(timeline)

        for c in contradictions:
            assert c.severity == Severity.CRITICAL, "先计费后补写应为 CRITICAL"

    def test_order_before_admission_is_warning(self):
        """测试 ORDER_BEFORE_ADMISSION 严重程度为 WARNING"""
        timeline = build_timeline_with_admission_before_order("P0906")
        if timeline is None:
            pytest.skip("P0906 无数据")

        detector = ContradictionDetector()
        contradictions = detector.detect_order_before_admission(timeline)

        for c in contradictions:
            assert c.severity == Severity.WARNING, "医嘱早于入院应为 WARNING"

    def test_emr_write_before_order_is_info(self):
        """测试 EMR_WRITE_BEFORE_ORDER 严重程度为 INFO"""
        timeline = PatientTimeline(patient_id="TEST_INFO")

        order_time = datetime(2024, 3, 1, 18, 0, 0)
        emr_time = datetime(2024, 3, 1, 16, 0, 0)

        order = OrderRecord(
            patient_id="TEST_INFO",
            order_id="ORD_INFO",
            order_type="临时医嘱",
            order_time=order_time,
            doctor_id="D001",
            dept="内科"
        )

        emr = EMRRecord(
            patient_id="TEST_INFO",
            emr_id="EMR_INFO",
            record_type="病程记录",
            write_time=emr_time,
            author_id="D001",
            dept="内科",
            content_summary="病程记录"
        )

        timeline.add_order(order)
        timeline.add_emr(emr)

        detector = ContradictionDetector()
        contradictions = detector.detect_emr_write_before_order(timeline)

        for c in contradictions:
            assert c.severity == Severity.INFO, "病历书写早于医嘱应为 INFO"


class TestDetectAll:
    """测试 detect_all 方法"""

    def test_detect_all_timelines(self):
        """测试 detect_all_timelines 批量检测"""
        orders = OrderAdapter.read_orders(os.path.join(DATA_DIR, "orders_sim.csv"))
        billings = BillingAdapter.read_billing(os.path.join(DATA_DIR, "billing_sim.csv"))
        emrs = EMRAdapter.read_emr(os.path.join(DATA_DIR, "emr_sim.csv"))

        builder = TimelineBuilder()
        builder.add_orders(orders)
        builder.add_billings(billings)
        builder.add_emrs(emrs)

        timelines = builder.build()

        detector = ContradictionDetector()
        all_contradictions = detector.detect_all_timelines(timelines)

        # BILLING_BEFORE_ORDER 应该在数据中能检测到
        billing_contradictions = detector.get_contradictions_by_type(
            all_contradictions, ContradictionType.BILLING_BEFORE_ORDER
        )
        assert len(billing_contradictions) > 0, "批量检测应发现 BILLING_BEFORE_ORDER 矛盾"

        # 验证统计信息
        stats = detector.get_statistics(all_contradictions)
        assert stats["total"] == len(all_contradictions)
        assert "by_type" in stats
        assert "by_severity" in stats
        assert "by_patient" in stats


class TestStatisticsAndFiltering:
    """测试统计和筛选方法"""

    def test_get_contradictions_by_type(self):
        """测试按类型筛选"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        all_contradictions = detector.detect_all(timeline)

        billing_contradictions = detector.get_contradictions_by_type(
            all_contradictions, ContradictionType.BILLING_BEFORE_ORDER
        )

        assert all(
            c.contradiction_type == ContradictionType.BILLING_BEFORE_ORDER
            for c in billing_contradictions
        )

    def test_get_contradictions_by_severity(self):
        """测试按严重程度筛选"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        all_contradictions = detector.detect_all(timeline)

        critical_contradictions = detector.get_contradictions_by_severity(
            all_contradictions, Severity.CRITICAL
        )

        assert all(c.severity == Severity.CRITICAL for c in critical_contradictions)

    def test_get_contradictions_by_patient(self):
        """测试按患者 ID 筛选"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        all_contradictions = detector.detect_all(timeline)

        patient_contradictions = detector.get_contradictions_by_patient(
            all_contradictions, "P0901"
        )

        assert all(c.patient_id == "P0901" for c in patient_contradictions)

    def test_get_statistics(self):
        """测试统计信息"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        contradictions = detector.detect_all(timeline)

        stats = detector.get_statistics(contradictions)

        assert "total" in stats
        assert "by_type" in stats
        assert "by_severity" in stats
        assert "by_patient" in stats
        assert stats["total"] == len(contradictions)


class TestContradictionToDict:
    """测试 Contradiction.to_dict 方法"""

    def test_to_dict_contains_required_fields(self):
        """测试 to_dict 包含所有必需字段"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        contradictions = detector.detect_all(timeline)

        if contradictions:
            d = contradictions[0].to_dict()

            assert "patient_id" in d
            assert "contradiction_type" in d
            assert "timestamp_a" in d
            assert "timestamp_b" in d
            assert "record_a" in d
            assert "record_b" in d
            assert "severity" in d
            assert "description" in d

    def test_to_dict_serialization(self):
        """测试 to_dict 序列化"""
        timeline = build_timeline_for_patient("P0901")
        if timeline is None:
            pytest.skip("P0901 无数据")

        detector = ContradictionDetector()
        contradictions = detector.detect_all(timeline)

        if contradictions:
            d = contradictions[0].to_dict()

            # 验证类型
            assert isinstance(d["patient_id"], str)
            assert isinstance(d["contradiction_type"], str)
            assert isinstance(d["severity"], str)
            assert isinstance(d["description"], str)
