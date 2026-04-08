"""
患者时间链可视化模块

生成 SVG/HTML 格式的患者时间链图，标注矛盾事件。
纯 Python 实现，无需 Plotly 等外部依赖。
"""

import html
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from ..engine.contradiction_engine import Contradiction, ContradictionType, Severity
from ..engine.timeline_builder import EventType, PatientTimeline, TimelineEvent

logger = logging.getLogger(__name__)


# 事件类型配置：(显示名称, Y轴行号, 颜色)
EVENT_TYPE_CONFIG: Dict[EventType, Tuple[str, int, str]] = {
    EventType.EVENT_ADMISSION: ("入院", 0, "#4CAF50"),
    EventType.EVENT_DISCHARGE: ("出院", 0, "#FF9800"),
    EventType.EVENT_ORDER: ("医嘱", 1, "#2196F3"),
    EventType.EVENT_BILLING: ("计费", 2, "#9C27B0"),
    EventType.EVENT_EMR_WRITE: ("病历书写", 3, "#00BCD4"),
}

# 矛盾严重程度颜色
SEVERITY_COLORS: Dict[Severity, str] = {
    Severity.CRITICAL: "#F44336",
    Severity.WARNING: "#FF5722",
    Severity.INFO: "#FFC107",
}

# 矛盾类型显示名
CONTRADICTION_TYPE_NAMES: Dict[ContradictionType, str] = {
    ContradictionType.BILLING_BEFORE_ORDER: "先计费后补写",
    ContradictionType.ORDER_BEFORE_ADMISSION: "医嘱时间早于入院",
    ContradictionType.EMR_WRITE_BEFORE_ORDER: "病历书写早于医嘱",
    ContradictionType.EXEC_BEFORE_ORDER: "执行时间早于医嘱",
}

# SVG 尺寸常量
SVG_WIDTH = 900
SVG_HEIGHT = 320
MARGIN_LEFT = 100
MARGIN_RIGHT = 30
MARGIN_TOP = 50
MARGIN_BOTTOM = 50
ROW_HEIGHT = 40
DOT_RADIUS = 8
CONTRADICTION_DOT_RADIUS = 11


@dataclass
class ContradictionMarker:
    """矛盾标记"""
    event_timestamp: datetime
    contradiction: Contradiction
    event_type: EventType


class TimelineSVGGenerator:
    """
    时间链 SVG 生成器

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
        row_height: int = ROW_HEIGHT,
        dot_radius: int = DOT_RADIUS,
        contradiction_dot_radius: int = CONTRADICTION_DOT_RADIUS,
    ):
        self.width = width
        self.height = height
        self.margin_left = margin_left
        self.margin_right = margin_right
        self.margin_top = margin_top
        self.margin_bottom = margin_bottom
        self.row_height = row_height
        self.dot_radius = dot_radius
        self.contradiction_dot_radius = contradiction_dot_radius

        # 绘图区域尺寸
        self.plot_width = width - margin_left - margin_right
        self.plot_height = height - margin_top - margin_bottom

        # 最大行号
        self.max_row = max(row for _, row, _ in EVENT_TYPE_CONFIG.values())

    def _get_row_y(self, row: int) -> float:
        """获取行 Y 坐标"""
        return self.margin_top + (self.max_row - row) * self.row_height + self.row_height // 2

    def _get_time_x(self, timestamp: datetime, min_time: datetime, max_time: datetime) -> float:
        """获取时间对应的 X 坐标"""
        if max_time == min_time:
            return self.margin_left + self.plot_width // 2
        total_seconds = (max_time - min_time).total_seconds()
        if total_seconds == 0:
            return self.margin_left + self.plot_width // 2
        elapsed = (timestamp - min_time).total_seconds()
        return self.margin_left + (elapsed / total_seconds) * self.plot_width

    def _format_time(self, timestamp: datetime) -> str:
        """格式化时间字符串"""
        return timestamp.strftime("%m-%d %H:%M")

    def _format_time_full(self, timestamp: datetime) -> str:
        """格式化完整时间字符串"""
        return timestamp.strftime("%Y-%m-%d %H:%M:%S")

    def _escape_html(self, text: str) -> str:
        """转义 HTML 特殊字符"""
        return html.escape(text)

    def _build_tooltip(self, event: TimelineEvent) -> str:
        """构建事件提示框内容"""
        details = event.details
        lines = [
            f"事件类型：{EVENT_TYPE_CONFIG.get(event.event_type, ('未知', 0, '#999'))[0]}",
            f"患者ID：{event.patient_id}",
            f"时间：{self._format_time_full(event.timestamp)}",
        ]
        if "order_id" in details:
            lines.append(f"医嘱ID：{details['order_id']}")
        if "bill_id" in details:
            lines.append(f"计费ID：{details['bill_id']}")
            lines.append(f"项目：{details.get('item_name', 'N/A')}")
            lines.append(f"金额：{details.get('amount', 'N/A')}元")
        if "emr_id" in details:
            lines.append(f"病历ID：{details['emr_id']}")
        if "record_type" in details:
            lines.append(f"记录类型：{details['record_type']}")
        if "dept" in details:
            lines.append(f"科室：{details['dept']}")
        if event.event_type in (EventType.EVENT_ADMISSION, EventType.EVENT_DISCHARGE):
            if details.get("dept"):
                lines.append(f"科室：{details['dept']}")
        return "\\n".join(lines)

    def _build_contradiction_tooltip(self, marker: ContradictionMarker) -> str:
        """构建矛盾提示框内容"""
        c = marker.contradiction
        lines = [
            f"矛盾类型：{CONTRADICTION_TYPE_NAMES.get(c.contradiction_type, c.contradiction_type.value)}",
            f"严重程度：{c.severity.value}",
            f"患者ID：{c.patient_id}",
            f"矛盾时间A：{self._format_time_full(c.timestamp_a)}",
            f"矛盾时间B：{self._format_time_full(c.timestamp_b)}",
        ]
        if c.description:
            lines.append(f"描述：{c.description}")
        return "\\n".join(lines)

    def _get_contradiction_markers(
        self,
        timeline: PatientTimeline,
        contradictions: List[Contradiction],
    ) -> List[ContradictionMarker]:
        """获取矛盾标记列表"""
        markers = []
        for c in contradictions:
            if c.patient_id != timeline.patient_id:
                continue
            # 找到矛盾涉及的事件类型
            for event in timeline.events:
                if abs((event.timestamp - c.timestamp_a).total_seconds()) < 1:
                    markers.append(ContradictionMarker(
                        event_timestamp=event.timestamp,
                        contradiction=c,
                        event_type=event.event_type,
                    ))
        return markers

    def generate_svg(
        self,
        timeline: PatientTimeline,
        contradictions: Optional[List[Contradiction]] = None,
    ) -> str:
        """
        生成患者时间链 SVG

        Args:
            timeline: 患者时间链
            contradictions: 矛盾列表（用于标记矛盾事件）

        Returns:
            SVG 字符串
        """
        if not timeline.events:
            return self._generate_empty_svg(timeline.patient_id)

        contradictions = contradictions or []
        events = timeline.build()
        if not events:
            return self._generate_empty_svg(timeline.patient_id)

        # 计算时间范围
        timestamps = [e.timestamp for e in events]
        min_time = min(timestamps)
        max_time = max(timestamps)

        # 扩展时间范围，避免事件点太靠近边界
        time_range = (max_time - min_time).total_seconds()
        if time_range < 3600:  # 小于1小时，扩展到1小时
            padding = 1800
        else:
            padding = time_range * 0.05
        min_time_adjusted = min_time
        max_time_adjusted = max_time

        # 构建 SVG
        svg_parts = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}" '
            f'viewBox="0 0 {self.width} {self.height}">',
            # 样式定义
            '<defs>',
            '  <style>',
            '    .timeline-line { stroke: #ccc; stroke-width: 1; }',
            '    .event-dot { cursor: pointer; transition: r 0.2s; }',
            '    .event-dot:hover { r: 12; }',
            '    .contradiction-dot { stroke-width: 3; cursor: pointer; }',
            '    .tooltip-bg { fill: rgba(0,0,0,0.85); rx: 4; }',
            '    .tooltip-text { fill: white; font-size: 12px; font-family: monospace; }',
            '    .axis-line { stroke: #333; stroke-width: 1; }',
            '    .axis-label { fill: #666; font-size: 11px; font-family: monospace; }',
            '    .row-label { fill: #333; font-size: 12px; font-family: sans-serif; text-anchor: end; }',
            '    .patient-title { fill: #333; font-size: 14px; font-weight: bold; font-family: sans-serif; }',
            '  </style>',
            '  <filter id="tooltip-shadow">',
            '    <feDropShadow dx="1" dy="1" stdDeviation="2" flood-opacity="0.3"/>',
            '  </filter>',
            '</defs>',
            # 标题
            f'<text x="{self.margin_left}" y="25" class="patient-title">患者ID: {timeline.patient_id}</text>',
        ]

        # 获取矛盾标记
        contradiction_markers = self._get_contradiction_markers(timeline, contradictions)
        contradiction_timestamps = {m.event_timestamp for m in contradiction_markers}

        # 绘制行标签和水平线
        for event_type, (name, row, color) in EVENT_TYPE_CONFIG.items():
            y = self._get_row_y(row)
            svg_parts.append(f'<text x="{self.margin_left - 10}" y="{y + 4}" class="row-label">{name}</text>')
            svg_parts.append(
                f'<line x1="{self.margin_left}" y1="{y}" x2="{self.width - self.margin_right}" '
                f'y2="{y}" class="timeline-line"/>'
            )

        # 绘制时间轴刻度和标签
        num_ticks = min(8, max(2, self.plot_width // 100))
        tick_positions = []
        for i in range(num_ticks):
            ratio = i / (num_ticks - 1) if num_ticks > 1 else 0
            x = self.margin_left + ratio * self.plot_width
            tick_positions.append(x)
            tick_time = min_time_adjusted + (max_time_adjusted - min_time_adjusted) * ratio
            svg_parts.append(
                f'<line x1="{x}" y1="{self.height - self.margin_bottom}" '
                f'x2="{x}" y2="{self.height - self.margin_bottom + 5}" class="axis-line"/>'
            )
            svg_parts.append(
                f'<text x="{x}" y="{self.height - self.margin_bottom + 18}" '
                f'text-anchor="middle" class="axis-label">{self._format_time(tick_time)}</text>'
            )
        # 时间轴底线
        svg_parts.append(
            f'<line x1="{self.margin_left}" y1="{self.height - self.margin_bottom}" '
            f'x2="{self.width - self.margin_right}" y2="{self.height - self.margin_bottom}" class="axis-line"/>'
        )

        # 绘制事件点
        for event in events:
            row = EVENT_TYPE_CONFIG.get(event.event_type, ('', 0, '#999'))[1]
            base_color = EVENT_TYPE_CONFIG.get(event.event_type, ('', 0, '#999'))[2]
            y = self._get_row_y(row)
            x = self._get_time_x(event.timestamp, min_time_adjusted, max_time_adjusted)
            is_contradiction = event.timestamp in contradiction_timestamps

            tooltip = self._build_tooltip(event)
            tooltip_id = f"tooltip_{timeline.patient_id}_{event.timestamp.timestamp()}"

            if is_contradiction:
                # 矛盾事件：红色大点
                c_marker = next(m for m in contradiction_markers if m.event_timestamp == event.timestamp)
                sev_color = SEVERITY_COLORS.get(c_marker.contradiction.severity, '#F44336')
                svg_parts.append(
                    f'<circle cx="{x}" cy="{y}" r="{self.contradiction_dot_radius}" '
                    f'fill="{sev_color}" class="event-dot contradiction-dot" '
                    f'onmouseover="showTooltip(evt, \'{tooltip_id}\')" '
                    f'onmouseout="hideTooltip(\'{tooltip_id}\')"/>'
                )
                # 添加矛盾说明
                c_tooltip = self._build_contradiction_tooltip(c_marker)
                svg_parts.append(
                    f'<title>{self._escape_html(c_tooltip)}</title>'
                )
            else:
                # 正常事件：彩色小点
                svg_parts.append(
                    f'<circle cx="{x}" cy="{y}" r="{self.dot_radius}" '
                    f'fill="{base_color}" class="event-dot" '
                    f'onmouseover="showTooltip(evt, \'{tooltip_id}\')" '
                    f'onmouseout="hideTooltip(\'{tooltip_id}\')"/>'
                )
                svg_parts.append(f'<title>{self._escape_html(tooltip)}</title>')

        # 添加 SVG 尾部
        svg_parts.append('</svg>')
        return '\n'.join(svg_parts)

    def _generate_empty_svg(self, patient_id: str) -> str:
        """生成空时间链 SVG"""
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{self.width}" height="{self.height}">'
            f'<text x="{self.width // 2}" y="{self.height // 2}" text-anchor="middle" '
            f'fill="#999" font-size="14">患者 {patient_id} 无时间链数据</text>'
            f'</svg>'
        )


def generate_timeline_svg(
    patient_timeline: PatientTimeline,
    contradictions: Optional[List[Contradiction]] = None,
) -> str:
    """
    生成患者时间链 SVG

    Args:
        patient_timeline: 患者时间链
        contradictions: 矛盾列表

    Returns:
        SVG 字符串
    """
    generator = TimelineSVGGenerator()
    return generator.generate_svg(patient_timeline, contradictions)


def generate_patient_timeline_html(
    patient_timeline: PatientTimeline,
    contradictions: Optional[List[Contradiction]] = None,
) -> str:
    """
    生成单个患者的 HTML 时间链页面

    Args:
        patient_timeline: 患者时间链
        contradictions: 矛盾列表

    Returns:
        HTML 字符串
    """
    svg = generate_timeline_svg(patient_timeline, contradictions)

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>患者时间链 - {patient_timeline.patient_id}</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            margin: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1000px;
            margin: 0 auto;
            background: white;
            border-radius: 8px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            padding: 20px;
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #2196F3;
            padding-bottom: 10px;
        }}
        .legend {{
            margin: 15px 0;
            padding: 10px;
            background: #fafafa;
            border-radius: 4px;
        }}
        .legend-item {{
            display: inline-block;
            margin-right: 20px;
            font-size: 13px;
        }}
        .legend-dot {{
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 5px;
            vertical-align: middle;
        }}
        .event-type {{ background: #2196F3; }}
        .event-billing {{ background: #9C27B0; }}
        .event-emr {{ background: #00BCD4; }}
        .event-admission {{ background: #4CAF50; }}
        .event-discharge {{ background: #FF9800; }}
        .severity-critical {{ background: #F44336; }}
        .severity-warning {{ background: #FF5722; }}
        .severity-info {{ background: #FFC107; }}
        .svg-container {{
            overflow-x: auto;
            margin: 20px 0;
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
        <h1>患者时间链</h1>
        <div class="legend">
            <strong>图例：</strong>
            <span class="legend-item"><span class="legend-dot event-admission"></span>入院</span>
            <span class="legend-item"><span class="legend-dot event-discharge"></span>出院</span>
            <span class="legend-item"><span class="legend-dot event-type"></span>医嘱</span>
            <span class="legend-item"><span class="legend-dot event-billing"></span>计费</span>
            <span class="legend-item"><span class="legend-dot event-emr"></span>病历书写</span>
            <span style="margin-left:20px"></span>
            <strong>矛盾标记：</strong>
            <span class="legend-item"><span class="legend-dot severity-critical"></span>严重</span>
            <span class="legend-item"><span class="legend-dot severity-warning"></span>警告</span>
            <span class="legend-item"><span class="legend-dot severity-info"></span>提示</span>
        </div>
        <div class="svg-container">
            {svg}
        </div>
        <div class="generated-time">
            生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        </div>
    </div>
</body>
</html>"""
    return html_content


def generate_batch_timelines_html(
    timelines: Dict[str, PatientTimeline],
    contradictions: Optional[List[Contradiction]] = None,
    max_patients: int = 20,
) -> str:
    """
    生成批量患者时间链 HTML 页面

    Args:
        timelines: 患者 ID -> PatientTimeline 的字典
        contradictions: 所有矛盾列表
        max_patients: 最大显示患者数（避免页面过大）

    Returns:
        HTML 字符串
    """
    contradictions = contradictions or []
    contradictions_map: Dict[str, List[Contradiction]] = {}
    for c in contradictions:
        if c.patient_id not in contradictions_map:
            contradictions_map[c.patient_id] = []
        contradictions_map[c.patient_id].append(c)

    patient_ids = sorted(timelines.keys())[:max_patients]
    svg_sections = []
    for pid in patient_ids:
        timeline = timelines[pid]
        patient_contradictions = contradictions_map.get(pid, [])
        svg = generate_timeline_svg(timeline, patient_contradictions)
        c_count = len(patient_contradictions)
        status_icon = "❌" if c_count > 0 else "✅"
        svg_sections.append(f"""
        <div class="patient-section" id="patient_{pid}">
            <h3>{status_icon} 患者ID: {pid} <span class="contradiction-count">{'⚠️ ' + str(c_count) + '个矛盾' if c_count > 0 else '无矛盾'}</span></h3>
            <div class="svg-container">{svg}</div>
        </div>
        """)

    stats = f"""
    <div class="stats">
        <span>总患者数：{len(timelines)}</span>
        <span>显示患者数：{len(patient_ids)}</span>
        <span>矛盾总数：{len(contradictions)}</span>
    </div>
    """

    html_content = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>患者时间链批量视图</title>
    <style>
        body {{
            font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
            margin: 20px;
            background: #f5f5f5;
        }}
        .container {{
            max-width: 1200px;
            margin: 0 auto;
        }}
        h1 {{
            color: #333;
            border-bottom: 2px solid #2196F3;
            padding-bottom: 10px;
        }}
        .stats {{
            background: white;
            padding: 15px;
            border-radius: 8px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        .stats span {{
            margin-right: 30px;
            font-size: 14px;
            color: #666;
        }}
        .patient-section {{
            background: white;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 20px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
        }}
        .patient-section h3 {{
            color: #333;
            margin-top: 0;
        }}
        .contradiction-count {{
            font-size: 13px;
            color: #F44336;
        }}
        .svg-container {{
            overflow-x: auto;
        }}
        .legend {{
            margin: 15px 0;
            padding: 10px;
            background: #fafafa;
            border-radius: 4px;
        }}
        .legend-item {{
            display: inline-block;
            margin-right: 20px;
            font-size: 13px;
        }}
        .legend-dot {{
            display: inline-block;
            width: 12px;
            height: 12px;
            border-radius: 50%;
            margin-right: 5px;
            vertical-align: middle;
        }}
        .event-type {{ background: #2196F3; }}
        .event-billing {{ background: #9C27B0; }}
        .event-emr {{ background: #00BCD4; }}
        .event-admission {{ background: #4CAF50; }}
        .event-discharge {{ background: #FF9800; }}
        .severity-critical {{ background: #F44336; }}
        .severity-warning {{ background: #FF5722; }}
        .severity-info {{ background: #FFC107; }}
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
        <h1>患者时间链批量视图</h1>
        <div class="legend">
            <strong>图例：</strong>
            <span class="legend-item"><span class="legend-dot event-admission"></span>入院</span>
            <span class="legend-item"><span class="legend-dot event-discharge"></span>出院</span>
            <span class="legend-item"><span class="legend-dot event-type"></span>医嘱</span>
            <span class="legend-item"><span class="legend-dot event-billing"></span>计费</span>
            <span class="legend-item"><span class="legend-dot event-emr"></span>病历书写</span>
            <span style="margin-left:20px"></span>
            <strong>矛盾标记：</strong>
            <span class="legend-item"><span class="legend-dot severity-critical"></span>严重</span>
            <span class="legend-item"><span class="legend-dot severity-warning"></span>警告</span>
            <span class="legend-item"><span class="legend-dot severity-info"></span>提示</span>
        </div>
        {stats}
        {''.join(svg_sections)}
        <div class="generated-time">
            生成时间：{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        </div>
    </div>
</body>
</html>"""
    return html_content
