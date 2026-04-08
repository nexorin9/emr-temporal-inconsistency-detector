"""
LLM 模块

提供 LLM 整改说明文生成功能。
"""

from .remediation_generator import (
    DEFAULT_DEPT_NAMES,
    RemediationGenerator,
    generate_batch,
    generate_remediation_text,
)

__all__ = [
    "RemediationGenerator",
    "generate_remediation_text",
    "generate_batch",
    "DEFAULT_DEPT_NAMES",
]