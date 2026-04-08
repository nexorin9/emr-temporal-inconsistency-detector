"""
LLM 整改说明文生成器测试

测试 LLM 整改说明文生成功能：
1. generate_remediation_text() 返回非空字符串
2. API key 缺失时降级为 mock 文本
3. 批量生成 generate_batch()
4. Mock 验证：输出文本包含科室名称、矛盾描述、整改期限
"""

import os
import pytest
from datetime import datetime

from src.llm.remediation_generator import (
    RemediationGenerator,
    generate_remediation_text,
    generate_batch,
    _get_mock_remediation_text,
    _build_prompt,
)
from src.engine.contradiction_engine import (
    Contradiction,
    ContradictionType,
    Severity,
)
from src.adapters.models import OrderRecord, BillingRecord


def create_sample_contradiction(contradiction_type=ContradictionType.BILLING_BEFORE_ORDER):
    """创建示例矛盾对象用于测试"""
    record_a = BillingRecord(
        patient_id="P001",
        bill_id="BILL001",
        order_id="ORD001",
        bill_time=datetime(2024, 3, 1, 8, 0, 0),
        amount=100.0,
        item_name="护理费",
        dept="内科",
    )
    record_b = OrderRecord(
        patient_id="P001",
        order_id="ORD001",
        order_type="长期医嘱",
        order_time=datetime(2024, 3, 1, 10, 0, 0),
        doctor_id="D001",
        dept="内科",
    )
    return Contradiction(
        patient_id="P001",
        contradiction_type=contradiction_type,
        timestamp_a=datetime(2024, 3, 1, 8, 0, 0),
        timestamp_b=datetime(2024, 3, 1, 10, 0, 0),
        record_a=record_a,
        record_b=record_b,
        severity=Severity.CRITICAL,
        description="计费时间早于关联医嘱开具时间（先计费后补写）",
    )


class TestRemediationGeneratorInit:
    """RemediationGenerator 初始化测试"""

    def test_init_without_api_key_uses_mock(self):
        """测试未设置 API key 时使用 mock 模式"""
        # 确保环境变量未设置
        original_key = os.environ.get("ANTHROPIC_API_KEY")
        try:
            if "ANTHROPIC_API_KEY" in os.environ:
                del os.environ["ANTHROPIC_API_KEY"]
            generator = RemediationGenerator()
            assert generator._use_mock is True, "未设置 API key 时应使用 mock 模式"
        finally:
            if original_key is not None:
                os.environ["ANTHROPIC_API_KEY"] = original_key

    def test_init_with_explicit_api_key(self):
        """测试显式传入 API key 时不使用 mock"""
        generator = RemediationGenerator(api_key="test_api_key_12345")
        assert generator._use_mock is False, "显式传入 API key 时不应使用 mock"
        assert generator.api_key == "test_api_key_12345"

    def test_init_from_environment_variable(self):
        """测试从环境变量读取 API key"""
        original_key = os.environ.get("ANTHROPIC_API_KEY")
        try:
            os.environ["ANTHROPIC_API_KEY"] = "env_test_key"
            generator = RemediationGenerator()
            assert generator._use_mock is False, "环境变量设置 API key 时不应使用 mock"
            assert generator.api_key == "env_test_key"
        finally:
            if original_key is not None:
                os.environ["ANTHROPIC_API_KEY"] = original_key
            elif "ANTHROPIC_API_KEY" in os.environ:
                del os.environ["ANTHROPIC_API_KEY"]


class TestGenerateRemediationText:
    """generate_remediation_text 单条生成测试"""

    def test_generate_returns_non_empty_string(self):
        """测试 generate_remediation_text() 返回非空字符串"""
        contradiction = create_sample_contradiction()
        text = generate_remediation_text(contradiction, "内科")
        assert isinstance(text, str), "返回类型应是字符串"
        assert len(text) > 0, "返回文本不应为空"

    def test_mock_text_contains_dept_name(self):
        """测试 mock 文本包含科室名称"""
        contradiction = create_sample_contradiction()
        text = generate_remediation_text(contradiction, "内科")
        assert "内科" in text, "整改说明文应包含科室名称"

    def test_mock_text_contains_contradiction_description(self):
        """测试 mock 文本包含矛盾描述"""
        contradiction = create_sample_contradiction()
        text = generate_remediation_text(contradiction, "内科")
        # 矛盾描述可能是"先计费后补写"或类似表述
        assert any(
            keyword in text for keyword in ["计费", "医嘱", "时间", "矛盾", "异常"]
        ), f"整改说明文应包含矛盾相关描述，实际内容：{text}"

    def test_mock_text_contains_remediation_deadline(self):
        """测试 mock 文本包含整改期限"""
        contradiction = create_sample_contradiction(contradiction_type=ContradictionType.BILLING_BEFORE_ORDER)
        text = generate_remediation_text(contradiction, "内科")
        # CRITICAL 级别对应 3个工作日
        assert "3个工作日" in text, "CRITICAL 级别应包含 3个工作日 整改期限"

    def test_mock_text_contains_appeal_info(self):
        """测试 mock 文本包含申诉信息"""
        contradiction = create_sample_contradiction()
        text = generate_remediation_text(contradiction, "内科")
        assert "申诉" in text, "整改说明文应包含申诉相关信息"

    def test_mock_text_contains_patient_id(self):
        """测试 mock 文本包含患者 ID"""
        contradiction = create_sample_contradiction()
        text = generate_remediation_text(contradiction, "内科")
        assert "P001" in text, "整改说明文应包含患者 ID"

    def test_different_severity_different_deadline(self):
        """测试不同严重程度对应不同整改期限"""
        # CRITICAL: 3个工作日
        c1 = create_sample_contradiction(ContradictionType.BILLING_BEFORE_ORDER)
        c1.severity = Severity.CRITICAL
        text1 = generate_remediation_text(c1, "内科")
        assert "3个工作日" in text1

        # WARNING: 5个工作日
        c2 = create_sample_contradiction(ContradictionType.ORDER_BEFORE_ADMISSION)
        c2.severity = Severity.WARNING
        text2 = generate_remediation_text(c2, "外科")
        assert "5个工作日" in text2

        # INFO: 7个工作日
        c3 = create_sample_contradiction(ContradictionType.EMR_WRITE_BEFORE_ORDER)
        c3.severity = Severity.INFO
        text3 = generate_remediation_text(c3, "儿科")
        assert "7个工作日" in text3

    def test_no_llm_mode_returns_mock(self):
        """测试 --no-llm 模式（通过移除 API key 实现）"""
        original_key = os.environ.get("ANTHROPIC_API_KEY")
        try:
            if "ANTHROPIC_API_KEY" in os.environ:
                del os.environ["ANTHROPIC_API_KEY"]
            generator = RemediationGenerator()
            contradiction = create_sample_contradiction()
            text = generator.generate_remediation_text(contradiction, "急诊科")
            # 确认是 mock 文本格式
            assert "急诊科" in text
            assert "经检测" in text
            assert len(text) > 0
        finally:
            if original_key is not None:
                os.environ["ANTHROPIC_API_KEY"] = original_key


class TestGenerateBatch:
    """批量生成测试"""

    def test_generate_batch_returns_list(self):
        """测试批量生成返回列表"""
        contradictions = [
            create_sample_contradiction(ContradictionType.BILLING_BEFORE_ORDER),
            create_sample_contradiction(ContradictionType.ORDER_BEFORE_ADMISSION),
        ]
        results = generate_batch(contradictions)
        assert isinstance(results, list), "批量生成应返回列表"
        assert len(results) == 2, "应返回与输入等长的列表"

    def test_generate_batch_returns_tuples(self):
        """测试批量生成返回元组列表"""
        contradictions = [create_sample_contradiction()]
        results = generate_batch(contradictions)
        assert all(isinstance(r, tuple) and len(r) == 2 for r in results), \
            "每个结果应是 (contradiction, text) 元组"

    def test_generate_batch_results_contain_texts(self):
        """测试批量生成结果包含文本"""
        contradictions = [create_sample_contradiction()]
        results = generate_batch(contradictions)
        contradiction, text = results[0]
        assert isinstance(text, str)
        assert len(text) > 0

    def test_generate_batch_with_dept_mapping(self):
        """测试带科室映射的批量生成"""
        contradictions = [
            create_sample_contradiction(ContradictionType.BILLING_BEFORE_ORDER),
        ]
        contradictions[0].patient_id = "P001"
        dept_names = {"P001": "心内科"}
        results = generate_batch(contradictions, dept_names)
        _, text = results[0]
        assert "心内科" in text, "应使用 dept_names 中指定的科室名称"

    def test_generate_batch_empty_list(self):
        """测试空列表输入"""
        results = generate_batch([])
        assert results == [], "空列表应返回空列表"


class TestContradictionTypeDescriptions:
    """矛盾类型描述测试"""

    def test_billing_before_order_description(self):
        """测试先计费后补写类型"""
        contradiction = create_sample_contradiction(ContradictionType.BILLING_BEFORE_ORDER)
        text = generate_remediation_text(contradiction, "内科")
        assert any(k in text for k in ["计费", "医嘱"]), "应包含计费和医嘱相关描述"

    def test_order_before_admission_description(self):
        """测试医嘱时间早于入院类型"""
        contradiction = create_sample_contradiction(ContradictionType.ORDER_BEFORE_ADMISSION)
        text = generate_remediation_text(contradiction, "外科")
        assert any(k in text for k in ["医嘱", "入院"]), "应包含医嘱和入院相关描述"

    def test_emr_write_before_order_description(self):
        """测试病历书写早于医嘱类型"""
        contradiction = create_sample_contradiction(ContradictionType.EMR_WRITE_BEFORE_ORDER)
        text = generate_remediation_text(contradiction, "儿科")
        assert any(k in text for k in ["病历", "书写", "医嘱"]), "应包含病历书写相关描述"

    def test_exec_before_order_description(self):
        """测试执行时间早于医嘱类型"""
        contradiction = create_sample_contradiction(ContradictionType.EXEC_BEFORE_ORDER)
        text = generate_remediation_text(contradiction, "ICU")
        assert any(k in text for k in ["执行", "护理", "医嘱"]), "应包含执行相关描述"


class TestBuildPrompt:
    """Prompt 构建测试"""

    def test_build_prompt_returns_string(self):
        """测试 prompt 构建返回字符串"""
        contradiction = create_sample_contradiction()
        prompt = _build_prompt(contradiction, "内科")
        assert isinstance(prompt, str), "prompt 应为字符串"
        assert len(prompt) > 0, "prompt 不应为空"

    def test_build_prompt_contains_patient_id(self):
        """测试 prompt 包含患者 ID"""
        contradiction = create_sample_contradiction()
        prompt = _build_prompt(contradiction, "内科")
        assert "P001" in prompt, "prompt 应包含患者 ID"

    def test_build_prompt_contains_dept(self):
        """测试 prompt 包含科室名称"""
        contradiction = create_sample_contradiction()
        prompt = _build_prompt(contradiction, "放射科")
        assert "放射科" in prompt, "prompt 应包含科室名称"


class TestGetMockRemediationText:
    """Mock 整改说明文测试"""

    def test_mock_text_format(self):
        """测试 mock 文本格式"""
        contradiction = create_sample_contradiction()
        text = _get_mock_remediation_text(contradiction, "医务科")
        # 验证基本格式
        assert "医务科" in text
        assert "P001" in text
        assert "经检测" in text
        # 验证整改期限
        assert "3个工作日" in text
        # 验证申诉信息
        assert "申诉" in text

    def test_mock_text_no_appeal_when_not_needed(self):
        """测试 mock 文本不包含过激词汇"""
        contradiction = create_sample_contradiction()
        text = _get_mock_remediation_text(contradiction, "质控科")
        # 确保不包含违规、处罚等过激词汇
        assert "违规" not in text
        assert "处罚" not in text


class TestRemediationGeneratorClass:
    """RemediationGenerator 类方法测试"""

    def test_class_generate_remediation_text(self):
        """测试类方法 generate_remediation_text"""
        generator = RemediationGenerator()
        contradiction = create_sample_contradiction()
        text = generator.generate_remediation_text(contradiction, "信息科")
        assert isinstance(text, str)
        assert len(text) > 0
        assert "信息科" in text

    def test_class_generate_batch(self):
        """测试类方法 generate_batch"""
        generator = RemediationGenerator()
        contradictions = [
            create_sample_contradiction(ContradictionType.BILLING_BEFORE_ORDER),
            create_sample_contradiction(ContradictionType.ORDER_BEFORE_ADMISSION),
        ]
        results = generator.generate_batch(contradictions)
        assert len(results) == 2
        assert all(isinstance(r, tuple) for r in results)

    def test_extract_dept_name_from_record(self):
        """测试从记录中提取科室名称"""
        generator = RemediationGenerator()
        contradiction = create_sample_contradiction()
        # record_a 和 record_b 都有 dept 字段
        dept = generator._extract_dept_name(contradiction)
        assert dept == "内科", f"应提取到内科，实际提取到: {dept}"

    def test_extract_dept_name_default(self):
        """测试无法提取科室名称时返回默认值"""
        generator = RemediationGenerator()
        # 创建一个没有 dept 信息的矛盾
        record_a = BillingRecord(
            patient_id="P002",
            bill_id="BILL002",
            order_id="ORD002",
            bill_time=datetime(2024, 3, 1, 8, 0, 0),
            amount=50.0,
            item_name="检查费",
            dept="",  # 空科室
        )
        contradiction = Contradiction(
            patient_id="P002",
            contradiction_type=ContradictionType.BILLING_BEFORE_ORDER,
            timestamp_a=datetime(2024, 3, 1, 8, 0, 0),
            timestamp_b=datetime(2024, 3, 1, 10, 0, 0),
            record_a=record_a,
            record_b=None,
            severity=Severity.WARNING,
            description="测试矛盾",
        )
        dept = generator._extract_dept_name(contradiction)
        assert dept == "相关科室", f"无法提取时应返回'相关科室'，实际返回: {dept}"


class TestAPIDegradation:
    """API 降级测试"""

    def test_api_failure_falls_back_to_mock(self):
        """测试 API 调用失败时降级为 mock"""
        # 传入一个无效的 API key
        generator = RemediationGenerator(api_key="invalid_key_for_test")
        contradiction = create_sample_contradiction()
        # 即使 API key 无效，也应该能返回文本（mock 降级）
        text = generator.generate_remediation_text(contradiction, "麻醉科")
        assert isinstance(text, str)
        assert len(text) > 0
        assert "麻醉科" in text
