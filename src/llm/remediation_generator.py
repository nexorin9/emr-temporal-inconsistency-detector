"""
LLM 整改说明文生成器

调用 LLM API 生成科室整改说明文草稿。
支持批量生成、API key 降级、错误处理、相同类型矛盾缓存。
"""

import logging
import os
from typing import Dict, List, Optional, Tuple

from ..engine.contradiction_engine import Contradiction, ContradictionType, Severity

logger = logging.getLogger(__name__)

# 默认科室名称映射
DEFAULT_DEPT_NAMES = {
    "内科": "内科",
    "外科": "外科",
    "儿科": "儿科",
    "妇产科": "妇产科",
    "急诊科": "急诊科",
    "ICU": "重症医学科",
    "麻醉科": "麻醉科",
    "放射科": "放射科",
    "检验科": "检验科",
    "药剂科": "药剂科",
    "信息科": "信息科",
    "医务科": "医务科",
    "质控科": "质控科",
}

# 整改期限映射
SEVERITY_DEADLINES = {
    Severity.CRITICAL: "3个工作日",
    Severity.WARNING: "5个工作日",
    Severity.INFO: "7个工作日",
}

# 矛盾类型描述
CONTRADICTION_DESCRIPTIONS = {
    ContradictionType.BILLING_BEFORE_ORDER: "计费时间早于关联医嘱开具时间（先计费后补写）",
    ContradictionType.ORDER_BEFORE_ADMISSION: "医嘱开具时间早于患者入院时间",
    ContradictionType.EMR_WRITE_BEFORE_ORDER: "病历书写时间早于关联医嘱开具时间",
    ContradictionType.EXEC_BEFORE_ORDER: "护理执行时间早于关联医嘱开具时间",
}


def _build_prompt(contradiction: Contradiction, dept_name: str) -> str:
    """
    构建 LLM prompt（精简版，减少 token 消耗）

    Args:
        contradiction: 矛盾实体
        dept_name: 科室名称

    Returns:
        格式化的 prompt 字符串
    """
    type_desc = CONTRADICTION_DESCRIPTIONS.get(
        contradiction.contradiction_type,
        "时间逻辑异常"
    )

    patient_id = contradiction.patient_id
    time_a = contradiction.timestamp_a.strftime("%Y-%m-%d %H:%M:%S") if contradiction.timestamp_a else "未知"
    time_b = contradiction.timestamp_b.strftime("%Y-%m-%d %H:%M:%S") if contradiction.timestamp_b else "未知"
    severity_label = contradiction.severity.value
    deadline = SEVERITY_DEADLINES.get(contradiction.severity, "5个工作日")

    prompt = f"""科室：{dept_name}
患者ID：{patient_id}
矛盾：{type_desc}
严重程度：{severity_label}
时间：{time_a} vs {time_b}

要求：生成一条200字以内整改说明文，语气平和，末尾注明"如有异议请于5日内向质控科申诉"。"""

    return prompt


def _build_template_key(contradiction: Contradiction) -> Tuple[ContradictionType, Severity]:
    """生成缓存模板键（基于矛盾类型和严重程度）"""
    return (contradiction.contradiction_type, contradiction.severity)


def _get_mock_remediation_text(contradiction: Contradiction, dept_name: str) -> str:
    """
    生成 Mock 整改说明文（当 API key 未设置或 API 调用失败时使用）

    Args:
        contradiction: 矛盾实体
        dept_name: 科室名称

    Returns:
        格式化的整改说明文
    """
    type_desc = CONTRADICTION_DESCRIPTIONS.get(
        contradiction.contradiction_type,
        "时间逻辑异常"
    )

    patient_id = contradiction.patient_id
    time_a = contradiction.timestamp_a.strftime("%Y-%m-%d %H:%M:%S") if contradiction.timestamp_a else "未知"
    time_b = contradiction.timestamp_b.strftime("%Y-%m-%d %H:%M:%S") if contradiction.timestamp_b else "未知"
    severity_label = contradiction.severity.value
    deadline = SEVERITY_DEADLINES.get(contradiction.severity, "5个工作日")

    return f"""尊敬的{dept_name}：

经检测，发现患者（ID：{patient_id}）存在时间逻辑异常：{type_desc}（事件A：{time_a}，事件B：{time_b}），严重程度：{severity_label}。

请科室核实情况，于{deadline}前完成整改。如有异议请于5日内向质控科申诉。

质控科"""



class RemediationGenerator:
    """
    LLM 整改说明文生成器

    使用精简 prompt 设计，调用 LLM API 生成科室整改说明文草稿。
    支持 API key 降级、错误处理、相同类型矛盾缓存。
    """

    def __init__(self, api_key: Optional[str] = None, enable_cache: bool = True):
        """
        初始化生成器

        Args:
            api_key: Anthropic API key，若不传则从环境变量 ANTHROPIC_API_KEY 读取
            enable_cache: 是否启用类型缓存（相同矛盾类型+严重程度只调用一次 LLM）
        """
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self._use_mock = self.api_key is None
        self._enable_cache = enable_cache
        # 缓存：(矛盾类型, 严重程度) -> 整改说明文模板
        self._type_cache: Dict[Tuple[ContradictionType, Severity], str] = {}

        if self._use_mock:
            logger.warning(
                "ANTHROPIC_API_KEY 未设置，将使用 Mock 文本生成整改说明文。"
                "如需真实 LLM 生成，请设置环境变量 ANTHROPIC_API_KEY"
            )

    def generate_remediation_text(
        self, contradiction: Contradiction, dept_name: Optional[str] = None
    ) -> str:
        """
        生成单条整改说明文（带缓存优化）

        Args:
            contradiction: 矛盾实体
            dept_name: 科室名称，若不传则尝试从矛盾记录中提取

        Returns:
            整改说明文草稿
        """
        # 尝试从矛盾记录中提取科室信息
        if dept_name is None:
            dept_name = self._extract_dept_name(contradiction)

        # 检查缓存
        cache_key = _build_template_key(contradiction)
        if self._enable_cache and cache_key in self._type_cache:
            cached_text = self._type_cache[cache_key]
            # 替换科室名称和患者ID（保持模板，复用LLM输出）
            text = cached_text.replace("{DEPT}", dept_name).replace("{PATIENT_ID}", contradiction.patient_id)
            logger.info(f"使用缓存整改说明文：cache_key={cache_key}, patient_id={contradiction.patient_id}")
            return text

        prompt = _build_prompt(contradiction, dept_name)

        if self._use_mock:
            return _get_mock_remediation_text(contradiction, dept_name)

        try:
            import anthropic
            client = anthropic.Anthropic(api_key=self.api_key)

            response = client.messages.create(
                model="claude-sonnet-4-6-20250514",
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            text = response.content[0].text
            logger.info(f"成功生成整改说明文：patient_id={contradiction.patient_id}")

            # 缓存结果（存入模板格式）
            if self._enable_cache and cache_key not in self._type_cache:
                # 将具体科室名和患者ID替换为占位符，便于复用
                template_text = text.replace(dept_name, "{DEPT}").replace(contradiction.patient_id, "{PATIENT_ID}")
                self._type_cache[cache_key] = template_text
                logger.info(f"已缓存整改说明文模板：cache_key={cache_key}")

            return text

        except Exception as e:
            logger.error(f"LLM API 调用失败：{e}，降级为 Mock 文本")
            return _get_mock_remediation_text(contradiction, dept_name)

    def generate_batch(
        self,
        contradictions: List[Contradiction],
        dept_names: Optional[Dict[str, str]] = None
    ) -> List[tuple]:
        """
        批量生成整改说明文（按类型分组以提高缓存命中率）

        Args:
            contradictions: 矛盾列表
            dept_names: 科室名称映射（patient_id -> dept_name），若不传则尝试从矛盾记录中提取

        Returns:
            (矛盾, 整改说明文) 元组列表
        """
        results: List[tuple] = []

        for contradiction in contradictions:
            patient_id = contradiction.patient_id
            dept_name = None

            if dept_names and patient_id in dept_names:
                dept_name = dept_names[patient_id]

            remediation_text = self.generate_remediation_text(contradiction, dept_name)
            results.append((contradiction, remediation_text))

        cache_size = len(self._type_cache) if self._enable_cache else 0
        logger.info(f"批量生成完成：共处理 {len(contradictions)} 条矛盾，缓存命中类型 {cache_size} 种")
        return results

    def _extract_dept_name(self, contradiction: Contradiction) -> str:
        """
        从矛盾记录中提取科室名称

        Args:
            contradiction: 矛盾实体

        Returns:
            科室名称，若提取失败则返回"相关科室"
        """
        # 尝试从 record_a 中提取科室信息
        record_a = contradiction.record_a
        if record_a and hasattr(record_a, 'dept'):
            dept = record_a.dept
            if dept:
                # 检查是否是已知科室名称
                if dept in DEFAULT_DEPT_NAMES.values():
                    return dept
                # 尝试模糊匹配
                for known_dept in DEFAULT_DEPT_NAMES.values():
                    if known_dept in dept or dept in known_dept:
                        return known_dept
                return dept

        # 尝试从 record_b 中提取
        record_b = contradiction.record_b
        if record_b and hasattr(record_b, 'dept'):
            dept = record_b.dept
            if dept:
                if dept in DEFAULT_DEPT_NAMES.values():
                    return dept
                for known_dept in DEFAULT_DEPT_NAMES.values():
                    if known_dept in dept or dept in known_dept:
                        return known_dept
                return dept

        return "相关科室"


# 兼容旧版函数调用
def generate_remediation_text(
    contradiction: Contradiction, dept_name: Optional[str] = None, enable_cache: bool = True
) -> str:
    """
    便捷函数：生成单条整改说明文

    Args:
        contradiction: 矛盾实体
        dept_name: 科室名称
        enable_cache: 是否启用缓存

    Returns:
        整改说明文草稿
    """
    generator = RemediationGenerator(enable_cache=enable_cache)
    return generator.generate_remediation_text(contradiction, dept_name)


def generate_batch(
    contradictions: List[Contradiction],
    dept_names: Optional[Dict[str, str]] = None,
    enable_cache: bool = True
) -> List[tuple]:
    """
    便捷函数：批量生成整改说明文

    Args:
        contradictions: 矛盾列表
        dept_names: 科室名称映射
        enable_cache: 是否启用缓存

    Returns:
        (矛盾, 整改说明文) 元组列表
    """
    generator = RemediationGenerator(enable_cache=enable_cache)
    return generator.generate_batch(contradictions, dept_names)