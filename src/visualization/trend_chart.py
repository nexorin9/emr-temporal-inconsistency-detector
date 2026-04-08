"""
趋势可视化模块

生成 SVG 格式的矛盾趋势折线图，纯 Python 实现。
"""

import html
import logging
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..engine.trend_analyzer import TrendAnalyzer, TrendDataPoint

logger = logging.getLogger(__name__)


# SVG 尺寸常量
SVG_WIDTH = 900
SVG_HEIGHT = 450
MARGIN_LEFT = 80
MARGIN_RIGHT = 40
MARGIN_TOP = 60
MARGIN_BOTTOM = 60
LINE_HEIGHT = 30

# 颜色配置（科室折线颜色轮换）
DEPT_COLORS = [
    "#2196F3", "#9C27B0", "#4CAF50", "#FF9800", "#F44336",
    "#00BCD4", "#E91E63", "#3F51B5", "#795548", "#607D8B",
]


class TrendChartSVGGenerator:
    """
    趋势折线图 SVG 生成器

    纯 Python 生成 SVG，无外部依赖。
    """

    def __init__(
        self,
        width: int = SVG_WIDTH,
        height: int = SVG_HEIGHT,
        margin_left: int = MARGIN_LEFT,
        margin_right: int = MARGIN_RIGHT,
        margin_top: int = MARGIN_TOP,
        margin_bottom: int = MARGIN_BOTTOM,
    ):
        self.width = width
        self.height = height
        self.margin_left = margin_left
        self.margin_right = margin_right
        self.margin_top = margin_top
        self.margin_bottom = margin_bottom

        # 绘图区域尺寸
        self.plot_width = width - margin_left - margin_right
        self.plot_height = height - margin_top - margin_bottom

    def _escape_html(self, text: str) -> str:
        """转义 HTML 特殊字符"""
        return html.escape(text)

    def _format_date(self, dt: datetime) -> str:
        """格式化日期字符串"""
        return dt.strftime("%Y-%m-%d")

    def _get_x(self, index: int, total: int) -> float:
        """获取数据点 X 坐标"""
        if total <= 1:
            return self.margin_left + self.plot_width / 2
        return self.margin_left + (index / (total - 1)) * self.plot_width

    def _get_y(self, value: float, max_value: float) -> float:
        """获取 Y 坐标（从下往上）"""
        if max_value <= 0:
            return self.margin_top + self.plot_height
        ratio = value / max_value
        return self.margin_top + self.plot_height - ratio * self.plot_height

    def _build_polyline(
        self,
        points: List[Tuple[float, float]],
        color: str,
        stroke_width: int = 2,
    ) -> str:
        """构建折线 SVG"""
        if not points:
            return ""
        path_d = "M " + " L ".join(f"{x:.1f},{y:.1f}" for x, y in points)
        return f'<path d="{path_d}" fill="none" stroke="{color}" stroke-width="{stroke_width}" />'

    def _build_data_points(
        self,
        points: List[Tuple[float, float]],
        color: str,
        radius: int = 5,
    ) -> str:
        """构建数据点 SVG"""
        circles = []
        for x, y in points:
            circles.append(
                f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius}" '
                f'fill="{color}" stroke="white" stroke-width="1.5" />'
            )
        return "\n".join(circles)

    def generate_svg(
        self,
        trend_data: List[TrendDataPoint],
        dept_trends: Dict[str, List[Tuple[datetime, int]]],
        title: str = "矛盾趋势分析",
    ) -> str:
        """
        生成趋势折线图 SVG

        Args:
            trend_data: 趋势数据点列表（按时间排序）
            dept_trends: 科室趋势字典
            title: 图表标题

        Returns:
            SVG 字符串
        """
        if not trend_data:
            return self._generate_empty_svg("无趋势数据")

        total_points = len(trend_data)
        if total_points < 2:
            # 单点数据，仍可渲染
            pass

        # 计算全局最大值
        all_values = []
        for dp in trend_data:
            all_values.append(dp.total)
        for dept_values in dept_trends.values():
            for _, count in dept_values:
                all_values.append(count)

        max_value = max(all_values) if all_values else 1
        # 向上取整到合适的刻度
        max_value = self._ceil_to_nice(max_value)

        # 构建 X 轴日期标签
        date_labels = [self._format_date(dp.report_date) for dp in trend_data]

        # 构建 SVG
        svg_parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}">',
            # 样式
            '<defs>',
            '<style>',
            '  .chart-title { fill: #333; font-size: 16px; font-weight: bold; font-family: sans-serif; }',
            '  .axis-label { fill: #666; font-size: 11px; font-family: monospace; }',
            '  .legend-text { fill: #333; font-size: 12px; font-family: sans-serif; }',
            '  .grid-line { stroke: #e0e0e0; stroke-width: 1; stroke-dasharray: 4,4; }',
            '  .axis-line { stroke: #333; stroke-width: 1; }',
            '  .data-point { cursor: pointer; }',
            '  .tooltip-bg { fill: rgba(0,0,0,0.85); rx: 4; }',
            '  .tooltip-text { fill: white; font-size: 12px; font-family: monospace; }',
            '</style>',
            '</defs>',
            # 标题
            f'<text x="{self.margin_left}" y="30" class="chart-title">{self._escape_html(title)}</text>',
        ]

        # 计算 Y 轴刻度
        y_ticks = self._calc_y_ticks(max_value)

        # 绘制网格线和 Y 轴刻度
        for tick_value in y_ticks:
            y = self._get_y(tick_value, max_value)
            svg_parts.append(
                f'<line x1="{self.margin_left}" y1="{y:.1f}" '
                f'x2="{self.width - self.margin_right}" y2="{y:.1f}" '
                f'class="grid-line" />'
            )
            svg_parts.append(
                f'<text x="{self.margin_left - 8}" y="{(y + 4):.1f}" '
                f'text-anchor="end" class="axis-label">{tick_value}</text>'
            )

        # 绘制 Y 轴
        svg_parts.append(
            f'<line x1="{self.margin_left}" y1="{self.margin_top}" '
            f'x2="{self.margin_left}" y2="{self.height - self.margin_bottom}" '
            f'class="axis-line" />'
        )

        # 绘制 X 轴
        svg_parts.append(
            f'<line x1="{self.margin_left}" y1="{self.height - self.margin_bottom}" '
            f'x2="{self.width - self.margin_right}" y2="{self.height - self.margin_bottom}" '
            f'class="axis-line" />'
        )

        # X 轴刻度和标签
        x_label_count = min(total_points, 6)
        step = max(1, (total_points - 1) // (x_label_count - 1)) if x_label_count > 1 else 1
        for i in range(0, total_points, step):
            x = self._get_x(i, total_points)
            svg_parts.append(
                f'<text x="{x:.1f}" y="{self.height - self.margin_bottom + 18}" '
                f'text-anchor="middle" class="axis-label">{date_labels[i]}</text>'
            )

        # 绘制总矛盾数折线（第一条，深蓝色）
        total_points_coords = []
        for i, dp in enumerate(trend_data):
            x = self._get_x(i, total_points)
            y = self._get_y(dp.total, max_value)
            total_points_coords.append((x, y))

        svg_parts.append(self._build_polyline(total_points_coords, "#1A237E", stroke_width=3))
        svg_parts.append(self._build_data_points(total_points_coords, "#1A237E", radius=6))

        # 绘制各科室折线
        dept_list = sorted(dept_trends.keys())
        for idx, dept in enumerate(dept_list):
            color = DEPT_COLORS[idx % len(DEPT_COLORS)]
            trend_values = dept_trends[dept]

            # 转换时间到索引
            date_to_index: Dict[str, int] = {
                self._format_date(dp.report_date): i
                for i, dp in enumerate(trend_data)
            }

            dept_points = []
            for dt, count in trend_values:
                date_str = self._format_date(dt)
                if date_str in date_to_index:
                    i = date_to_index[date_str]
                    x = self._get_x(i, total_points)
                    y = self._get_y(count, max_value)
                    dept_points.append((x, y))

            if dept_points:
                svg_parts.append(self._build_polyline(dept_points, color))
                svg_parts.append(self._build_data_points(dept_points, color, radius=4))

        # 绘制图例
        legend_y = 40
        legend_items = [("总矛盾数", "#1A237E")] + [
            (dept, DEPT_COLORS[idx % len(DEPT_COLORS)])
            for idx, dept in enumerate(dept_list)
        ]

        legend_x_start = self.width - self.margin_right - 300
        x_offset = 0
        for label, color in legend_items:
            if x_offset > 280:
                x_offset = 0
                legend_y += 20
            x = legend_x_start + x_offset
            svg_parts.append(
                f'<rect x="{x}" y="{legend_y - 10}" width="12" height="12" '
                f'fill="{color}" rx="2" />'
            )
            svg_parts.append(
                f'<text x="{x + 16}" y="{legend_y}" class="legend-text">{self._escape_html(label)}</text>'
            )
            x_offset += 100

        # 添加 SVG 尾部
        svg_parts.append('</svg>')
        return '\n'.join(svg_parts)

    def _generate_empty_svg(self, message: str) -> str:
        """生成空 SVG"""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}">'
            f'<text x="{self.width // 2}" y="{self.height // 2}" text-anchor="middle" '
            f'fill="#999" font-size="14">{self._escape_html(message)}</text>'
            f'</svg>'
        )

    def _ceil_to_nice(self, value: float) -> float:
        """向上取整到合适的刻度值"""
        if value <= 0:
            return 1
        magnitude = 10 ** (len(str(int(value))) - 1)
        return ((value // magnitude) + 1) * magnitude

    def _calc_y_ticks(self, max_value: float) -> List[int]:
        """计算 Y 轴刻度值"""
        if max_value <= 0:
            return [0]
        nice_max = self._ceil_to_nice(max_value)
        tick_count = 5
        step = max(1, nice_max // tick_count)
        return [i * step for i in range(tick_count + 1) if i * step <= nice_max]


def generate_trend_svg(
    trend_data: List[TrendDataPoint],
    dept_trends: Dict[str, List[Tuple[datetime, int]]],
    title: str = "矛盾趋势分析",
) -> str:
    """
    生成趋势折线图 SVG

    Args:
        trend_data: 趋势数据点列表
        dept_trends: 科室趋势字典
        title: 图表标题

    Returns:
        SVG 字符串
    """
    generator = TrendChartSVGGenerator()
    return generator.generate_svg(trend_data, dept_trends, title)


def generate_trend_html(
    trend_data: List[TrendDataPoint],
    dept_trends: Dict[str, List[Tuple[datetime, int]]],
    title: str = "矛盾趋势分析",
) -> str:
    """
    生成趋势 HTML 页面（带 JS 交互）

    Args:
        trend_data: 趋势数据点列表
        dept_trends: 科室趋势字典
        title: 图表标题

    Returns:
        HTML 字符串
    """
    svg = generate_trend_svg(trend_data, dept_trends, title)

    # 构建数据表格 HTML
    if trend_data:
        rows = []
        for dp in trend_data:
            row = f"<tr><td>{dp.batch_id}</td><td>{dp.report_date.strftime('%Y-%m-%d')}</td><td>{dp.total}</td>"
            for dept in sorted(dept_trends.keys()):
                count = dp.by_dept.get(dept, 0)
                row += f"<td>{count}</td>"
            row += "</tr>"
            rows.append(row)

        dept_headers = "".join(f"<th>{d}</th>" for d in sorted(dept_trends.keys()))
        table_html = f"""
        <table border="1" cellpadding="5" cellspacing="0" style="border-collapse: collapse; width: 100%; font-size: 13px;">
            <thead><tr><th>批次</th><th>日期</th><th>总矛盾数</th>{dept_headers}</tr></thead>
            <tbody>{"".join(rows)}</tbody>
        </table>
        """
    else:
        table_html = "<p>无趋势数据</p>"

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>矛盾趋势分析</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            margin: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1100px;
            margin: 0 auto;
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #2196F3;
            padding-bottom: 10px;
        }}
        .svg-container {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        .table-container {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow-x: auto;
        }}
        th {{
            background: #f0f0f0;
            text-align: left;
        }}
        .generated-time {{
            color: #999;
            font-size: 12px;
            text-align: right;
            margin-top: 10px;
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>{title}</h1>
        <div class="svg-container">
            {svg}
        </div>
        <div class="table-container">
            <h3>详细数据</h3>
            {table_html}
        </div>
        <div class="generated-time">
            生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        </div>
    </div>
</body>
</html>"""
    return html_content
