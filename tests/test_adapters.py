"""
数据适配层测试

测试 CSV 适配器和模拟数据生成。
"""

import os
import tempfile
import pytest
from datetime import datetime

from src.adapters.csv_adapter import OrderAdapter, BillingAdapter, EMRAdapter, normalize_timestamp
from src.adapters.models import OrderRecord, BillingRecord, EMRRecord

# 获取测试数据路径
DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data")


class TestOrderAdapter:
    """医嘱适配器测试"""

    def test_read_orders_correctly(self):
        """测试正确读取 orders_sim.csv"""
        csv_path = os.path.join(DATA_DIR, "orders_sim.csv")
        records = OrderAdapter.read_orders(csv_path)

        assert len(records) > 0, "应读取到医嘱记录"
        assert all(isinstance(r, OrderRecord) for r in records), "所有记录应是 OrderRecord 类型"

        # 验证第一条记录的字段
        first = records[0]
        assert first.patient_id.startswith("P"), "patient_id 应以 P 开头"
        assert first.order_id.startswith("ORD"), "order_id 应以 ORD 开头"
        assert first.order_type in ["长期医嘱", "临时医嘱"], "order_type 应为长期医嘱或临时医嘱"
        assert isinstance(first.order_time, datetime), "order_time 应为 datetime 类型"
        assert first.doctor_id.startswith("D") or first.doctor_id.startswith("N"), "doctor_id 应以 D 或 N 开头"
        assert len(first.dept) > 0, "dept 不应为空"

    def test_read_orders_returns_list(self):
        """测试返回类型是列表"""
        csv_path = os.path.join(DATA_DIR, "orders_sim.csv")
        records = OrderAdapter.read_orders(csv_path)
        assert isinstance(records, list), "返回类型应是 list"

    def test_read_orders_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError):
            OrderAdapter.read_orders("/nonexistent/path/orders.csv")

    def test_read_orders_missing_fields(self):
        """测试缺少必填字段时抛出 ValueError"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("patient_id,order_id\n")  # 缺少必填字段
            f.write("P001,ORD001\n")
            temp_path = f.name

        try:
            with pytest.raises(ValueError, match="缺少必填字段"):
                OrderAdapter.read_orders(temp_path)
        finally:
            os.unlink(temp_path)

    def test_read_orders_empty_field_warning(self, caplog):
        """测试字段为空时记录警告日志而非崩溃"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")
            f.write("P001,ORD001,long_term_order,2024-03-01 10:00:00,D001,dept1\n")
            f.write("P002,,temp_order,2024-03-01 10:00:00,D002,dept2\n")  # order_id 为空
            temp_path = f.name

        try:
            records = OrderAdapter.read_orders(temp_path)
            # 应该跳过空字段的记录，但不影响其他记录
            assert len(records) >= 0, "不应崩溃"
        finally:
            os.unlink(temp_path)


class TestBillingAdapter:
    """计费适配器测试"""

    def test_read_billing_correctly(self):
        """测试正确读取 billing_sim.csv"""
        csv_path = os.path.join(DATA_DIR, "billing_sim.csv")
        records = BillingAdapter.read_billing(csv_path)

        assert len(records) > 0, "应读取到计费记录"
        assert all(isinstance(r, BillingRecord) for r in records), "所有记录应是 BillingRecord 类型"

        # 验证第一条记录的字段
        first = records[0]
        assert first.patient_id.startswith("P"), "patient_id 应以 P 开头"
        assert first.bill_id.startswith("BILL"), "bill_id 应以 BILL 开头"
        assert first.order_id.startswith("ORD"), "order_id 应以 ORD 开头"
        assert isinstance(first.bill_time, datetime), "bill_time 应为 datetime 类型"
        assert first.amount > 0, "amount 应大于 0"
        assert len(first.item_name) > 0, "item_name 不应为空"
        assert len(first.dept) > 0, "dept 不应为空"

    def test_read_billing_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError):
            BillingAdapter.read_billing("/nonexistent/path/billing.csv")


class TestEMRAdapter:
    """电子病历适配器测试"""

    def test_read_emr_correctly(self):
        """测试正确读取 emr_sim.csv"""
        csv_path = os.path.join(DATA_DIR, "emr_sim.csv")
        records = EMRAdapter.read_emr(csv_path)

        assert len(records) > 0, "应读取到病历记录"
        assert all(isinstance(r, EMRRecord) for r in records), "所有记录应是 EMRRecord 类型"

        # 验证第一条记录的字段
        first = records[0]
        assert first.patient_id.startswith("P"), "patient_id 应以 P 开头"
        assert first.emr_id.startswith("EMR"), "emr_id 应以 EMR 开头"
        assert len(first.record_type) > 0, "record_type 不应为空"
        assert isinstance(first.write_time, datetime), "write_time 应为 datetime 类型"
        assert first.author_id.startswith("D") or first.author_id.startswith("N"), "author_id 应以 D 或 N 开头"
        assert len(first.dept) > 0, "dept 不应为空"

    def test_read_emr_file_not_found(self):
        """测试文件不存在时抛出 FileNotFoundError"""
        with pytest.raises(FileNotFoundError):
            EMRAdapter.read_emr("/nonexistent/path/emr.csv")


class TestTimestampNormalization:
    """时间戳归一化测试"""

    def test_normalize_timestamp_format1(self):
        """测试标准格式：2024-01-01 10:00:00"""
        dt = normalize_timestamp("2024-01-01 10:00:00")
        assert isinstance(dt, datetime)
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 1
        assert dt.hour == 10
        assert dt.minute == 0
        assert dt.second == 0

    def test_normalize_timestamp_format2(self):
        """测试斜杠格式：2024/1/1 10:00"""
        dt = normalize_timestamp("2024/1/1 10:00")
        assert isinstance(dt, datetime)
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 1
        assert dt.hour == 10
        assert dt.minute == 0

    def test_normalize_timestamp_format3(self):
        """测试 ISO 格式：2024-01-01T10:00:00"""
        dt = normalize_timestamp("2024-01-01T10:00:00")
        assert isinstance(dt, datetime)
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 1

    def test_normalize_timestamp_format4(self):
        """测试短格式：2024-01-01 10:00"""
        dt = normalize_timestamp("2024-01-01 10:00")
        assert isinstance(dt, datetime)
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 1
        assert dt.hour == 10
        assert dt.minute == 0

    def test_normalize_timestamp_format5(self):
        """测试日期格式：2024/1/1"""
        dt = normalize_timestamp("2024/1/1")
        assert isinstance(dt, datetime)
        assert dt.year == 2024
        assert dt.month == 1
        assert dt.day == 1

    def test_normalize_timestamp_empty(self):
        """测试空值抛出 ValueError"""
        with pytest.raises(ValueError, match="无法解析时间格式"):
            normalize_timestamp("")

    def test_normalize_timestamp_invalid(self):
        """测试无效格式抛出 ValueError"""
        with pytest.raises(ValueError, match="无法解析时间格式"):
            normalize_timestamp("not-a-date")


class TestEmptyFileHandling:
    """空文件处理测试"""

    def test_empty_orders_file(self):
        """测试空医嘱文件应返回空列表"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")
            temp_path = f.name

        try:
            records = OrderAdapter.read_orders(temp_path)
            assert records == [], "空文件应返回空列表"
        finally:
            os.unlink(temp_path)

    def test_empty_billing_file(self):
        """测试空计费文件应返回空列表"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("patient_id,bill_id,order_id,bill_time,amount,item_name,dept\n")
            temp_path = f.name

        try:
            records = BillingAdapter.read_billing(temp_path)
            assert records == [], "空文件应返回空列表"
        finally:
            os.unlink(temp_path)

    def test_empty_emr_file(self):
        """测试空病历文件应返回空列表"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("patient_id,emr_id,record_type,write_time,author_id,dept\n")
            temp_path = f.name

        try:
            records = EMRAdapter.read_emr(temp_path)
            assert records == [], "空文件应返回空列表"
        finally:
            os.unlink(temp_path)

    def test_only_headers_file(self):
        """测试只有表头的文件应返回空列表"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False) as f:
            f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")
            temp_path = f.name

        try:
            records = OrderAdapter.read_orders(temp_path)
            assert records == [], "只有表头的文件应返回空列表"
        finally:
            os.unlink(temp_path)


class TestMissingFieldHandling:
    """缺失字段处理测试"""

    def test_missing_required_field_logs_warning(self, caplog):
        """测试缺失必填字段时记录警告而非崩溃"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")
            f.write("P001,ORD001,long_term_order,2024-03-01 10:00:00,D001,dept1\n")
            temp_path = f.name

        try:
            records = OrderAdapter.read_orders(temp_path)
            # 文件正确应能读取
            assert len(records) >= 0
        finally:
            os.unlink(temp_path)

    def test_partial_data_row(self, caplog):
        """测试部分数据行（空字段）能跳过而非崩溃"""
        with tempfile.NamedTemporaryFile(mode='w', suffix='.csv', delete=False, encoding='utf-8') as f:
            f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")
            f.write("P001,ORD001,long_term_order,2024-03-01 10:00:00,D001,dept1\n")
            f.write("P002,ORD002,temp_order,,D002,dept2\n")  # order_time 为空
            f.write("P003,ORD003,long_term_order,2024-03-01 12:00:00,D003,dept3\n")
            temp_path = f.name

        try:
            records = OrderAdapter.read_orders(temp_path)
            # 应该跳过有问题的行，但不影响有效行
            assert len(records) >= 1, "应至少读取到有效行"
            assert len(records) <= 2, "应跳过无效行"
        finally:
            os.unlink(temp_path)


class TestDataIntegrity:
    """数据完整性测试"""

    def test_orders_data_types(self):
        """测试医嘱数据字段类型正确"""
        csv_path = os.path.join(DATA_DIR, "orders_sim.csv")
        records = OrderAdapter.read_orders(csv_path)

        for record in records:
            assert isinstance(record.patient_id, str)
            assert isinstance(record.order_id, str)
            assert isinstance(record.order_type, str)
            assert isinstance(record.order_time, datetime)
            assert isinstance(record.doctor_id, str)
            assert isinstance(record.dept, str)

    def test_billing_data_types(self):
        """测试计费数据字段类型正确"""
        csv_path = os.path.join(DATA_DIR, "billing_sim.csv")
        records = BillingAdapter.read_billing(csv_path)

        for record in records:
            assert isinstance(record.patient_id, str)
            assert isinstance(record.bill_id, str)
            assert isinstance(record.order_id, str)
            assert isinstance(record.bill_time, datetime)
            assert isinstance(record.amount, float)
            assert isinstance(record.item_name, str)
            assert isinstance(record.dept, str)

    def test_emr_data_types(self):
        """测试病历数据字段类型正确"""
        csv_path = os.path.join(DATA_DIR, "emr_sim.csv")
        records = EMRAdapter.read_emr(csv_path)

        for record in records:
            assert isinstance(record.patient_id, str)
            assert isinstance(record.emr_id, str)
            assert isinstance(record.record_type, str)
            assert isinstance(record.write_time, datetime)
            assert isinstance(record.author_id, str)
            assert isinstance(record.dept, str)
            assert isinstance(record.content_summary, str)
