"""
趋势分析模块

支持对历史多批次检测结果进行趋势分析，计算每个科室矛盾数量随时间的变化。
"""

import json
import logging
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Set, Tuple

from .contradiction_engine import ContradictionType, Severity

logger = logging.getLogger(__name__)


@dataclass
class BatchReport:
    """单批次检测报告"""
    batch_id: str
    report_date: datetime
    file_path: str
    total_count: int
    by_type: Dict[str, int]
    by_severity: Dict[str, int]
    by_dept: Dict[str, int]
    by_dept_by_type: Dict[str, Dict[str, int]]


@dataclass
class TrendDataPoint:
    """趋势数据点"""
    batch_id: str
    report_date: datetime
    total: int
    by_dept: Dict[str, int]


class TrendAnalyzer:
    """
    趋势分析器

    从多个历史 output/ 目录加载 JSON 报告，计算科室矛盾趋势。
    """

    def __init__(self):
        self._reports: List[BatchReport] = []

    def load_from_output_dir(self, output_dir: str) -> int:
        """
        从 output/ 目录加载 JSON 报告。

        Args:
            output_dir: output/ 目录路径

        Returns:
            加载的报告数量
        """
        output_path = Path(output_dir)
        json_file = output_path / "contradictions.json"

        if not json_file.exists():
            logger.warning(f"未找到 contradictions.json: {json_file}")
            return 0

        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            # 解析批次信息
            batch_id = output_path.name or output_dir
            report_date = self._infer_date_from_path(output_path)

            # 统计
            total_count = len(data)
            by_type: Dict[str, int] = defaultdict(int)
            by_severity: Dict[str, int] = defaultdict(int)
            by_dept: Dict[str, int] = defaultdict(int)
            by_dept_by_type: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))

            for item in data:
                # 按类型统计
                ctype = item.get("contradiction_type", "UNKNOWN")
                by_type[ctype] += 1

                # 按严重程度统计
                severity = item.get("severity", "UNKNOWN")
                by_severity[severity] += 1

                # 按科室统计（从 record_a 或 record_b 中提取）
                dept = self._extract_dept(item)
                if dept:
                    by_dept[dept] += 1
                    by_dept_by_type[dept][ctype] += 1

            report = BatchReport(
                batch_id=batch_id,
                report_date=report_date,
                file_path=str(json_file),
                total_count=total_count,
                by_type=dict(by_type),
                by_severity=dict(by_severity),
                by_dept=dict(by_dept),
                by_dept_by_type={k: dict(v) for k, v in by_dept_by_type.items()},
            )

            self._reports.append(report)
            logger.info(f"已加载批次报告: {batch_id} ({report_date.date()}), "
                       f"矛盾数: {total_count}, 科室数: {len(by_dept)}")
            return 1

        except (json.JSONDecodeError, IOError) as e:
            logger.error(f"加载报告失败 {json_file}: {e}")
            return 0

    def load_from_multiple_dirs(self, output_dirs: List[str]) -> int:
        """
        从多个 output/ 目录加载报告。

        Args:
            output_dirs: output/ 目录列表（逗号分隔路径）

        Returns:
            加载的批次总数
        """
        total = 0
        for dir_path in output_dirs:
            count = self.load_from_output_dir(dir_path.strip())
            total += count
        return total

    def _infer_date_from_path(self, path: Path) -> datetime:
        """
        从路径名推断日期。

        尝试从路径名提取日期，如 "output_2024-01-15"。
        若无法提取，返回文件修改时间。
        """
        name = path.name
        # 尝试匹配日期格式
        date_formats = ["%Y-%m-%d", "%Y%m%d", "%Y_%m_%d"]
        for fmt in date_formats:
            try:
                return datetime.strptime(name, fmt)
            except ValueError:
                continue

        # 尝试从路径中提取日期
        import re
        date_pattern = r"(\d{4}[-_]\d{2}[-_]\d{2})"
        match = re.search(date_pattern, name)
        if match:
            date_str = match.group(1).replace("_", "-")
            try:
                return datetime.strptime(date_str, "%Y-%m-%d")
            except ValueError:
                pass

        # 回退到文件修改时间
        mtime = path.stat().st_mtime
        return datetime.fromtimestamp(mtime)

    def _extract_dept(self, item: Dict[str, Any]) -> str:
        """
        从矛盾项中提取科室信息。

        科室信息可能存在于 record_a 或 record_b 的 dept 字段中。
        """
        for record_key in ("record_a", "record_b"):
            record = item.get(record_key)
            if isinstance(record, dict) and "dept" in record:
                dept = record["dept"]
                if dept:
                    return str(dept)
            elif isinstance(record, dict) and "details" in record:
                details = record.get("details", {})
                if isinstance(details, dict) and "dept" in details:
                    dept = details.get("dept")
                    if dept:
                        return str(dept)
        return "未知科室"

    def get_trend_data(self) -> List[TrendDataPoint]:
        """
        获取趋势数据点列表（按时间排序）。

        Returns:
            趋势数据点列表
        """
        if not self._reports:
            return []

        # 按日期排序
        sorted_reports = sorted(self._reports, key=lambda r: r.report_date)

        data_points = []
        for report in sorted_reports:
            dp = TrendDataPoint(
                batch_id=report.batch_id,
                report_date=report.report_date,
                total=report.total_count,
                by_dept=report.by_dept,
            )
            data_points.append(dp)

        return data_points

    def get_dept_trends(self) -> Dict[str, List[Tuple[datetime, int]]]:
        """
        获取每个科室的矛盾趋势。

        Returns:
            科室名 -> [(日期, 矛盾数)] 列表
        """
        data_points = self.get_trend_data()
        if not data_points:
            return {}

        # 收集所有科室
        all_depts: Set[str] = set()
        for dp in data_points:
            all_depts.update(dp.by_dept.keys())

        # 构建每科室趋势
        dept_trends: Dict[str, List[Tuple[datetime, int]]] = {}
        for dept in all_depts:
            trend = []
            for dp in data_points:
                count = dp.by_dept.get(dept, 0)
                trend.append((dp.report_date, count))
            dept_trends[dept] = trend

        return dept_trends

    def get_summary(self) -> Dict[str, Any]:
        """
        获取趋势分析摘要。

        Returns:
            摘要统计字典
        """
        if not self._reports:
            return {"batch_count": 0, "total_contradictions": 0, "depts": []}

        sorted_reports = sorted(self._reports, key=lambda r: r.report_date)
        total = sum(r.total_count for r in sorted_reports)

        # 收集所有科室
        all_depts: Set[str] = set()
        for r in sorted_reports:
            all_depts.update(r.by_dept.keys())

        # 各科室总矛盾数
        dept_totals: Dict[str, int] = defaultdict(int)
        for r in sorted_reports:
            for dept, count in r.by_dept.items():
                dept_totals[dept] += count

        return {
            "batch_count": len(sorted_reports),
            "total_contradictions": total,
            "date_range": (
                sorted_reports[0].report_date.isoformat(),
                sorted_reports[-1].report_date.isoformat(),
            ) if sorted_reports else (None, None),
            "depts": sorted(all_depts),
            "dept_totals": dict(dept_totals),
        }
