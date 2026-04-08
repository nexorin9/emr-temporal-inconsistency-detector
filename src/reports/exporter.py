"""
CLI JSON/CSV 导出器

支持将矛盾清单导出为 JSON、CSV 和 HTML 格式。
"""

import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..engine.contradiction_engine import Contradiction, ContradictionDetector
from .html_report import HTMLReportGenerator

logger = logging.getLogger(__name__)


def _serialize_record_for_export(record: Any) -> Optional[Dict[str, Any]]:
    """序列化记录对象用于导出"""
    if record is None:
        return None
    if hasattr(record, 'to_dict'):
        return record.to_dict()
    if isinstance(record, dict):
        return record
    return None


def _flatten_record(record: Optional[Dict[str, Any]], prefix: str = "record_a") -> Dict[str, Any]:
    """将记录字典扁平化为 CSV 列"""
    if record is None:
        return {
            f"{prefix}_id": "",
            f"{prefix}_type": "",
            f"{prefix}_dept": "",
            f"{prefix}_details": "",
        }
    result = {
        f"{prefix}_id": record.get("patient_id", ""),
        f"{prefix}_type": record.get("record_type", record.get("order_type", record.get("bill_id", ""))),
        f"{prefix}_dept": record.get("dept", ""),
    }
    # 将其他字段合并为 details
    details_parts = []
    skip_keys = {"patient_id", "record_type", "order_type", "bill_id", "dept"}
    for key, value in record.items():
        if key not in skip_keys:
            details_parts.append(f"{key}: {value}")
    result[f"{prefix}_details"] = "; ".join(details_parts) if details_parts else ""
    return result


def export_to_json(
    contradictions: List[Contradiction],
    output_path: str,
    include_metadata: bool = True,
) -> None:
    """
    导出矛盾清单为 JSON 格式。

    Args:
        contradictions: 矛盾列表
        output_path: 输出文件路径
        include_metadata: 是否包含元数据（统计信息、导出时间等）
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    detector = ContradictionDetector()
    stats = detector.get_statistics(contradictions)

    result: Dict[str, Any] = {
        "contradictions": [c.to_dict() for c in contradictions],
    }

    if include_metadata:
        result["metadata"] = {
            "exported_at": datetime.now().isoformat(),
            "total_count": stats["total"],
            "by_type": stats["by_type"],
            "by_severity": stats["by_severity"],
            "patient_count": len(stats["by_patient"]),
        }

    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    logger.info(f"JSON 导出完成: {output_path}，共 {len(contradictions)} 条矛盾记录")


def export_to_csv(
    contradictions: List[Contradiction],
    output_path: str,
) -> None:
    """
    导出矛盾清单为 CSV 格式。

    适合导入 Excel 做进一步分析。

    Args:
        contradictions: 矛盾列表
        output_path: 输出文件路径
    """
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "patient_id",
        "contradiction_type",
        "severity",
        "timestamp_a",
        "timestamp_b",
        "description",
        "record_a_id",
        "record_a_type",
        "record_a_dept",
        "record_a_details",
        "record_b_id",
        "record_b_type",
        "record_b_dept",
        "record_b_details",
    ]

    with open(output_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()

        for c in contradictions:
            record_a_dict = _serialize_record_for_export(c.record_a)
            record_b_dict = _serialize_record_for_export(c.record_b)
            record_a_flat = _flatten_record(record_a_dict, "record_a")
            record_b_flat = _flatten_record(record_b_dict, "record_b")

            row = {
                "patient_id": c.patient_id,
                "contradiction_type": c.contradiction_type.value,
                "severity": c.severity.value,
                "timestamp_a": c.timestamp_a.isoformat() if isinstance(c.timestamp_a, datetime) else str(c.timestamp_a),
                "timestamp_b": c.timestamp_b.isoformat() if isinstance(c.timestamp_b, datetime) else str(c.timestamp_b),
                "description": c.description,
            }
            row.update(record_a_flat)
            row.update(record_b_flat)
            writer.writerow(row)

    logger.info(f"CSV 导出完成: {output_path}，共 {len(contradictions)} 条矛盾记录")


class Exporter:
    """
    矛盾导出器

    支持同时导出多种格式。
    """

    def __init__(self, contradictions: List[Contradiction]):
        """
        初始化导出器。

        Args:
            contradictions: 矛盾列表
        """
        self.contradictions = contradictions

    def export(
        self,
        output_dir: str,
        formats: Optional[List[str]] = None,
        prefix: str = "contradictions",
    ) -> Dict[str, str]:
        """
        导出矛盾清单为多种格式。

        Args:
            output_dir: 输出目录
            formats: 导出格式列表，如 ["json", "csv", "html"]
            prefix: 输出文件名前缀

        Returns:
            格式 -> 文件路径的字典
        """
        if formats is None:
            formats = ["json"]

        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        results = {}

        for fmt in formats:
            fmt = fmt.lower().strip()
            if fmt == "json":
                output_path = output_dir / f"{prefix}.json"
                export_to_json(self.contradictions, str(output_path))
                results["json"] = str(output_path)
            elif fmt == "csv":
                output_path = output_dir / f"{prefix}.csv"
                export_to_csv(self.contradictions, str(output_path))
                results["csv"] = str(output_path)
            elif fmt == "html":
                output_path = output_dir / f"{prefix}.html"
                html_generator = HTMLReportGenerator()
                html_generator.generate(self.contradictions, output_path=output_path)
                results["html"] = str(output_path)
                logger.info(f"HTML 报告已生成: {output_path}")
            else:
                logger.warning(f"不支持的导出格式: {fmt}，跳过")

        return results
