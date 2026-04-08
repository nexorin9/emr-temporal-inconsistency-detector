"""
HTML 报告生成器

使用 Jinja2 模板引擎生成可视化 HTML 报告。
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..engine.contradiction_engine import Contradiction, ContradictionDetector
from ..engine.timeline_builder import PatientTimeline

logger = logging.getLogger(__name__)

# 模板目录，相对于当前文件位置
TEMPLATE_DIR = Path(__file__).parent.parent.parent / "templates"


def format_datetime(dt: Any) -> str:
    """格式化日期时间"""
    if isinstance(dt, datetime):
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    if dt is None:
        return "-"
    return str(dt)


def severity_color(severity: str) -> str:
    """根据严重程度返回颜色"""
    colors = {
        "CRITICAL": "#d32f2f",
        "WARNING": "#f57c00",
        "INFO": "#1976d2",
    }
    return colors.get(severity, "#666")


def contradiction_type_label(c_type: str) -> str:
    """返回矛盾类型的中文标签"""
    labels = {
        "BILLING_BEFORE_ORDER": "先计费后补写",
        "ORDER_BEFORE_ADMISSION": "医嘱时间早于入院",
        "EMR_WRITE_BEFORE_ORDER": "病历书写早于医嘱",
        "EXEC_BEFORE_ORDER": "执行时间早于医嘱",
    }
    return labels.get(c_type, c_type)


class HTMLReportGenerator:
    """
    HTML 报告生成器

    使用 Jinja2 模板生成包含统计概览、时间链可视化和矛盾详情的 HTML 报告。
    """

    def __init__(self, template_path: Optional[Path] = None):
        """
        初始化报告生成器。

        Args:
            template_path: 自定义模板路径，默认使用 templates/report_template.html
        """
        self.template_path = template_path or (TEMPLATE_DIR / "report_template.html")
        self._jinja_env = None

    def _get_jinja_env(self):
        """获取 Jinja2 环境"""
        if self._jinja_env is None:
            try:
                from jinja2 import Environment, FileSystemLoader, select_autoescape
                if self.template_path.exists():
                    template_dir = self.template_path.parent
                    self._jinja_env = Environment(
                        loader=FileSystemLoader(str(template_dir)),
                        autoescape=select_autoescape(["html", "xml"]),
                    )
                else:
                    logger.warning(f"模板文件不存在: {self.template_path}，使用内置模板")
                    self._jinja_env = None
            except ImportError:
                logger.warning("Jinja2 未安装，使用内置 HTML 生成")
                self._jinja_env = None
        return self._jinja_env

    def generate(
        self,
        contradictions: List[Contradiction],
        timelines: Optional[Dict[str, PatientTimeline]] = None,
        output_path: Optional[Path] = None,
    ) -> str:
        """
        生成 HTML 报告。

        Args:
            contradictions: 矛盾列表
            timelines: 患者时间链字典（可选，用于时间链可视化）
            output_path: 输出文件路径（可选）

        Returns:
            HTML 内容字符串
        """
        detector = ContradictionDetector()
        stats = detector.get_statistics(contradictions)

        # 准备统计数据
        stats_data = {
            "total": stats["total"],
            "patient_count": len(stats["by_patient"]),
            "by_type": [
                {"type": t, "label": contradiction_type_label(t), "count": c}
                for t, c in stats["by_type"].items()
            ],
            "by_severity": [
                {"severity": s, "label": self._severity_label(s), "count": c, "color": severity_color(s)}
                for s, c in stats["by_severity"].items()
            ],
            "severity_pie": self._build_severity_pie_data(stats),
            "by_dept": self._aggregate_by_dept(contradictions),
        }

        # 准备矛盾详情数据
        contradiction_details = []
        for c in contradictions:
            record_a_data = self._serialize_record(c.record_a)
            record_b_data = self._serialize_record(c.record_b)
            dept = self._extract_dept(c) or ""
            contradiction_details.append({
                "patient_id": c.patient_id,
                "type": c.contradiction_type.value,
                "type_label": contradiction_type_label(c.contradiction_type.value),
                "severity": c.severity.value,
                "severity_label": self._severity_label(c.severity.value),
                "severity_color": severity_color(c.severity.value),
                "timestamp_a": format_datetime(c.timestamp_a),
                "timestamp_b": format_datetime(c.timestamp_b),
                "description": c.description,
                "dept": dept,
                "record_a": record_a_data,
                "record_b": record_b_data,
            })

        # 准备时间链数据
        timeline_data = []
        if timelines:
            for patient_id, timeline in list(timelines.items())[:20]:  # 最多20个患者
                events = []
                for event in timeline.events:
                    events.append({
                        "type": event.event_type.value,
                        "type_label": self._event_type_label(event.event_type.value),
                        "timestamp": format_datetime(event.timestamp),
                        "details": event.details,
                    })
                timeline_data.append({
                    "patient_id": patient_id,
                    "events": events,
                })

        # 渲染模板
        jinja_env = self._get_jinja_env()
        if jinja_env is not None:
            try:
                template = jinja_env.get_template(self.template_path.name)
                html_content = template.render(
                    stats=stats_data,
                    contradictions=contradiction_details,
                    timelines=timeline_data,
                    generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    version="1.0.0",
                )
            except Exception as e:
                logger.warning(f"模板渲染失败: {e}，使用内置生成")
                html_content = self._generate_inline_html(stats_data, contradiction_details, timeline_data)
        else:
            html_content = self._generate_inline_html(stats_data, contradiction_details, timeline_data)

        # 保存到文件
        if output_path:
            output_path = Path(output_path)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            with open(output_path, "w", encoding="utf-8") as f:
                f.write(html_content)
            logger.info(f"HTML 报告已生成: {output_path}")

        return html_content

    def _generate_inline_html(
        self,
        stats: Dict,
        contradictions: List[Dict],
        timelines: List[Dict],
    ) -> str:
        """当 Jinja2 不可用时，使用内联 HTML 生成"""
        # 生成统计卡片
        stat_cards_html = f"""
            <div class="stat-card">
                <h3>矛盾总数</h3>
                <div class="value">{stats['total']}</div>
            </div>
            <div class="stat-card">
                <h3>涉及患者数</h3>
                <div class="value">{stats['patient_count']}</div>
            </div>
        """
        for type_stat in stats["by_type"]:
            stat_cards_html += f"""
            <div class="stat-card">
                <h3>{type_stat['label']}</h3>
                <div class="value">{type_stat['count']}</div>
            </div>
            """

        # 生成严重程度分布
        severity_html = ""
        for sev in stats["by_severity"]:
            severity_html += f"""
                <div class="severity-badge" style="background-color: {sev['color']}20; border-left: 3px solid {sev['color']};">
                    <span class="severity-name" style="color: {sev['color']}">{sev['label']}</span>
                    <span class="severity-count">{sev['count']}</span>
                </div>
            """

        # 生成严重程度饼图
        pie_data = self._build_severity_pie_data(stats)
        severity_pie_html = ""
        if pie_data["has_data"]:
            legend_items = ""
            for seg in pie_data["segments"]:
                legend_items += f"""
                    <div class="severity-legend-item">
                        <div class="severity-legend-color" style="background-color: {seg['color']}"></div>
                        <span class="severity-legend-label">{seg['label']}</span>
                        <span class="severity-legend-value">{seg['count']}</span>
                        <span class="severity-legend-percent">({seg['percentage']}%)</span>
                    </div>
                """
            severity_pie_html = f"""
                <div class="severity-pie-container">
                    <div class="severity-pie" style="background: {pie_data['conic_gradient']}">
                        <div class="severity-pie-center">{pie_data['total']}</div>
                    </div>
                    <div class="severity-legend">
                        {legend_items}
                    </div>
                </div>
            """

        # 生成矛盾类型筛选选项
        type_options = ""
        for type_stat in stats["by_type"]:
            type_options += f'<option value="{type_stat["type"]}">{type_stat["label"]}</option>'

        # 生成科室筛选选项
        dept_options = ""
        for dept_stat in stats.get("by_dept", []):
            dept_options += f'<option value="{dept_stat["dept"]}">{dept_stat["dept"]} ({dept_stat["count"]})</option>'

        # 生成矛盾详情表格行
        contradiction_rows = ""
        for c in contradictions:
            record_a_str = self._format_record_str(c["record_a"])
            record_b_str = self._format_record_str(c["record_b"])
            dept_val = c.get("dept") or ""
            contradiction_rows += f"""
                <tr class="severity-row"
                    data-type="{c['type']}"
                    data-severity="{c['severity']}"
                    data-patient="{c['patient_id']}"
                    data-description="{c['description']}"
                    data-dept="{dept_val}">
                    <td>{c['patient_id']}</td>
                    <td>{dept_val or '-'}</td>
                    <td><span class="type-badge">{c['type_label']}</span></td>
                    <td><span class="severity-badge severity-{c['severity']}" style="color: {c['severity_color']}">{c['severity_label']}</span></td>
                    <td>{c['timestamp_a']}</td>
                    <td>{c['timestamp_b']}</td>
                    <td class="description-cell" title="{c['description']}">{c['description']}</td>
                </tr>
            """

        # 生成时间链可视化
        timeline_html = ""
        for tl in timelines:
            events_html = ""
            for event in tl["events"]:
                events_html += f"""
                    <div class="timeline-event">
                        <span class="event-time">{event['timestamp']}</span>
                        <span class="event-type">{event['type_label']}</span>
                    </div>
                """
            timeline_html += f"""
                <div class="patient-timeline">
                    <h4>患者 {tl['patient_id']}</h4>
                    <div class="timeline-events">{events_html}</div>
                </div>
            """

        total_count = len(contradictions)

        # 组装完整 HTML
        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>病历时间矛盾检测报告</title>
    <style>
        * {{
            box-sizing: border-box;
        }}
        body {{
            font-family: "Microsoft YaHei", "PingFang SC", Arial, sans-serif;
            margin: 0;
            padding: 20px;
            background-color: #f0f2f5;
            color: #333;
        }}
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background-color: white;
            padding: 30px;
            border-radius: 12px;
            box-shadow: 0 2px 12px rgba(0,0,0,0.1);
        }}
        h1 {{
            color: #1a73e8;
            border-bottom: 3px solid #1a73e8;
            padding-bottom: 15px;
            margin-bottom: 25px;
        }}
        h2 {{
            color: #333;
            margin-top: 30px;
            border-left: 4px solid #1a73e8;
            padding-left: 12px;
        }}
        .filter-section {{
            display: flex;
            flex-wrap: wrap;
            gap: 15px;
            margin: 20px 0;
            padding: 15px;
            background: #f8f9fa;
            border-radius: 8px;
            align-items: center;
        }}
        .filter-section label {{
            font-weight: bold;
            color: #333;
        }}
        .filter-section select, .filter-section input {{
            padding: 8px 12px;
            border: 1px solid #ddd;
            border-radius: 4px;
            font-size: 14px;
            min-width: 150px;
        }}
        .filter-section input {{
            min-width: 200px;
        }}
        .filter-section select:focus, .filter-section input:focus {{
            outline: none;
            border-color: #1a73e8;
        }}
        .filter-count {{
            margin-left: auto;
            color: #666;
            font-size: 14px;
        }}
        .filter-count strong {{
            color: #1a73e8;
        }}
        .summary {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
            gap: 20px;
            margin: 25px 0;
        }}
        .stat-card {{
            background: linear-gradient(135deg, #f8f9fa 0%, #e8eaed 100%);
            padding: 20px;
            border-radius: 8px;
            border-left: 5px solid #1a73e8;
            transition: transform 0.2s;
        }}
        .stat-card:hover {{
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
        }}
        .stat-card h3 {{
            margin: 0 0 10px 0;
            color: #666;
            font-size: 14px;
            font-weight: normal;
        }}
        .stat-card .value {{
            font-size: 32px;
            font-weight: bold;
            color: #1a73e8;
        }}
        .severity-section {{
            display: flex;
            gap: 15px;
            flex-wrap: wrap;
            margin: 20px 0;
        }}
        .severity-badge {{
            display: flex;
            align-items: center;
            gap: 10px;
            padding: 10px 16px;
            border-radius: 6px;
            font-size: 14px;
        }}
        .severity-name {{
            font-weight: bold;
        }}
        .severity-count {{
            font-size: 18px;
            font-weight: bold;
        }}
        .type-badge {{
            background-color: #e3f2fd;
            color: #1565c0;
            padding: 4px 8px;
            border-radius: 4px;
            font-size: 12px;
        }}
        table {{
            width: 100%;
            border-collapse: collapse;
            margin-top: 20px;
            font-size: 14px;
        }}
        th, td {{
            padding: 14px 12px;
            text-align: left;
            border-bottom: 1px solid #e0e0e0;
        }}
        th {{
            background-color: #1a73e8;
            color: white;
            font-weight: bold;
            position: sticky;
            top: 0;
        }}
        tr:hover {{
            background-color: #f5f5f5;
        }}
        .description-cell {{
            max-width: 300px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }}
        .timeline-section {{
            margin-top: 30px;
        }}
        .patient-timeline {{
            background: #f8f9fa;
            border-radius: 8px;
            padding: 15px;
            margin-bottom: 15px;
        }}
        .patient-timeline h4 {{
            margin: 0 0 10px 0;
            color: #1a73e8;
        }}
        .timeline-events {{
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
        }}
        .timeline-event {{
            background: white;
            border-left: 3px solid #34a853;
            padding: 8px 12px;
            border-radius: 4px;
            font-size: 12px;
        }}
        .event-time {{
            color: #666;
            margin-right: 8px;
        }}
        .event-type {{
            color: #333;
            font-weight: bold;
        }}
        .footer {{
            margin-top: 40px;
            padding-top: 20px;
            border-top: 1px solid #e0e0e0;
            color: #999;
            font-size: 12px;
            text-align: center;
        }}
        .no-data {{
            text-align: center;
            padding: 40px;
            color: #999;
        }}
        .severity-pie-container {{
            display: flex;
            align-items: center;
            gap: 30px;
            margin: 20px 0;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
        }}
        .severity-pie {{
            width: 120px;
            height: 120px;
            border-radius: 50%;
            position: relative;
            flex-shrink: 0;
        }}
        .severity-pie-center {{
            position: absolute;
            top: 50%;
            left: 50%;
            transform: translate(-50%, -50%);
            width: 70px;
            height: 70px;
            background: white;
            border-radius: 50%;
            display: flex;
            align-items: center;
            justify-content: center;
            font-weight: bold;
            color: #333;
            font-size: 18px;
        }}
        .severity-legend {{
            display: flex;
            flex-direction: column;
            gap: 8px;
        }}
        .severity-legend-item {{
            display: flex;
            align-items: center;
            gap: 8px;
        }}
        .severity-legend-color {{
            width: 16px;
            height: 16px;
            border-radius: 3px;
            flex-shrink: 0;
        }}
        .severity-legend-label {{
            font-size: 14px;
            color: #333;
        }}
        .severity-legend-value {{
            font-weight: bold;
            margin-left: auto;
        }}
        .severity-legend-percent {{
            color: #666;
            font-size: 12px;
            margin-left: 8px;
        }}
        @media print {{
            body {{
                background: white;
                padding: 0;
            }}
            .container {{
                box-shadow: none;
                border-radius: 0;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <h1>病历时间矛盾检测报告</h1>

        <div class="summary">
            {stat_cards_html}
        </div>

        <h2>严重程度分布</h2>
        <div class="severity-section">
            {severity_html if severity_html else '<div class="no-data">无严重程度数据</div>'}
        </div>
        {severity_pie_html}

        <h2>矛盾详情</h2>
        <div class="filter-section">
            <label>矛盾类型：</label>
            <select id="filter-type">
                <option value="">全部</option>
                {type_options}
            </select>

            <label>科室：</label>
            <select id="filter-dept">
                <option value="">全部</option>
                {dept_options}
            </select>

            <label>严重程度：</label>
            <select id="filter-severity">
                <option value="">全部</option>
                <option value="CRITICAL">严重（直接违规）</option>
                <option value="WARNING">警告（疑似矛盾）</option>
                <option value="INFO">提示（需人工确认）</option>
            </select>

            <label>搜索：</label>
            <input type="text" id="filter-search" placeholder="输入患者ID或矛盾描述...">

            <button onclick="resetFilters()" style="padding: 8px 16px; background: #1a73e8; color: white; border: none; border-radius: 4px; cursor: pointer;">重置筛选</button>

            <span class="filter-count">显示 <strong id="visible-count">{total_count}</strong> / <strong id="total-count">{total_count}</strong> 条</span>
        </div>

        <table id="contradiction-table">
            <thead>
                <tr>
                    <th>患者ID</th>
                    <th>科室</th>
                    <th>矛盾类型</th>
                    <th>严重程度</th>
                    <th>时间A（较早）</th>
                    <th>时间B（较晚）</th>
                    <th>描述</th>
                </tr>
            </thead>
            <tbody id="contradiction-tbody">
                {contradiction_rows if contradiction_rows else '<tr><td colspan="7" class="no-data">未检测到矛盾</td></tr>'}
            </tbody>
        </table>

        <div class="timeline-section">
            <h2>患者时间链（样例）</h2>
            {timeline_html if timeline_html else '<div class="no-data">无时间链数据</div>'}
        </div>

        <div class="footer">
            <p>病历时间矛盾智能检测系统 v{self._get_version()} | 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}</p>
            <p>支持浏览器打印功能导出 PDF（Ctrl+P / Cmd+P）</p>
        </div>
    </div>

    <script>
    (function() {{
        const filterType = document.getElementById('filter-type');
        const filterDept = document.getElementById('filter-dept');
        const filterSeverity = document.getElementById('filter-severity');
        const filterSearch = document.getElementById('filter-search');
        const visibleCount = document.getElementById('visible-count');
        const totalCountEl = document.getElementById('total-count');
        const tbody = document.getElementById('contradiction-tbody');
        const rows = tbody ? tbody.querySelectorAll('tr.severity-row') : [];

        function applyFilters() {{
            const typeVal = filterType ? filterType.value : '';
            const deptVal = filterDept ? filterDept.value : '';
            const severityVal = filterSeverity ? filterSeverity.value : '';
            const searchVal = filterSearch ? filterSearch.value.toLowerCase().trim() : '';
            let visible = 0;

            rows.forEach(function(row) {{
                const rowType = row.getAttribute('data-type') || '';
                const rowDept = row.getAttribute('data-dept') || '';
                const rowSeverity = row.getAttribute('data-severity') || '';
                const rowPatient = row.getAttribute('data-patient') || '';
                const rowDesc = row.getAttribute('data-description') || '';

                let show = true;

                if (typeVal && rowType !== typeVal) {{
                    show = false;
                }}
                if (deptVal && rowDept !== deptVal) {{
                    show = false;
                }}
                if (severityVal && rowSeverity !== severityVal) {{
                    show = false;
                }}
                if (searchVal) {{
                    const matchPatient = rowPatient.toLowerCase().indexOf(searchVal) !== -1;
                    const matchDesc = rowDesc.toLowerCase().indexOf(searchVal) !== -1;
                    if (!matchPatient && !matchDesc) {{
                        show = false;
                    }}
                }}

                row.style.display = show ? '' : 'none';
                if (show) {{
                    visible++;
                }}
            }});

            if (visibleCount) {{
                visibleCount.textContent = visible;
            }}
        }}

        if (filterType) {{
            filterType.addEventListener('change', applyFilters);
        }}
        if (filterDept) {{
            filterDept.addEventListener('change', applyFilters);
        }}
        if (filterSeverity) {{
            filterSeverity.addEventListener('change', applyFilters);
        }}
        if (filterSearch) {{
            filterSearch.addEventListener('input', applyFilters);
        }}

        window.resetFilters = function() {{
            if (filterType) filterType.value = '';
            if (filterDept) filterDept.value = '';
            if (filterSeverity) filterSeverity.value = '';
            if (filterSearch) filterSearch.value = '';
            applyFilters();
        }};
    }})();
    </script>
</body>
</html>
"""
        return html

    def _severity_label(self, severity: str) -> str:
        """返回严重程度的中文标签"""
        labels = {
            "CRITICAL": "严重（直接违规）",
            "WARNING": "警告（疑似矛盾）",
            "INFO": "提示（需人工确认）",
        }
        return labels.get(severity, severity)

    def _build_severity_pie_data(self, stats: Dict[str, Any]) -> Dict[str, Any]:
        """构建饼图数据"""
        total = stats.get("total", 0)
        by_severity = stats.get("by_severity", {})

        if total == 0:
            return {"has_data": False, "segments": [], "total": 0}

        segments = []
        for severity, count in by_severity.items():
            percentage = (count / total) * 100 if total > 0 else 0
            segments.append({
                "severity": severity,
                "label": self._severity_label(severity),
                "count": count,
                "percentage": round(percentage, 1),
                "color": severity_color(severity)
            })

        # 构建 conic-gradient CSS 值
        conic_gradient = self._build_conic_gradient(segments, total)

        return {
            "has_data": True,
            "segments": segments,
            "total": total,
            "conic_gradient": conic_gradient
        }

    def _build_conic_gradient(self, segments: List[Dict], total: int) -> str:
        """构建 CSS conic-gradient 字符串"""
        if total == 0 or not segments:
            return "conic-gradient(#e0e0e0 0deg 360deg)"

        gradient_parts = []
        current_angle = 0.0

        for segment in segments:
            if segment["count"] == 0:
                continue
            angle = (segment["count"] / total) * 360
            gradient_parts.append(f"{segment['color']} {current_angle}deg {current_angle + angle}deg")
            current_angle += angle

        if not gradient_parts:
            return "conic-gradient(#e0e0e0 0deg 360deg)"

        return "conic-gradient(" + ", ".join(gradient_parts) + ")"

    def _event_type_label(self, event_type: str) -> str:
        """返回事件类型的中文标签"""
        labels = {
            "EVENT_ADMISSION": "入院",
            "EVENT_DISCHARGE": "出院",
            "EVENT_ORDER": "医嘱开具",
            "EVENT_BILLING": "计费",
            "EVENT_EMR_WRITE": "病历书写",
        }
        return labels.get(event_type, event_type)

    def _aggregate_by_dept(self, contradictions: List[Contradiction]) -> List[Dict]:
        """按科室聚合矛盾统计"""
        dept_counts: Dict[str, int] = {}
        for c in contradictions:
            dept = self._extract_dept(c)
            if dept:
                dept_counts[dept] = dept_counts.get(dept, 0) + 1
        return [{"dept": d, "count": c} for d, c in sorted(dept_counts.items(), key=lambda x: x[1], reverse=True)]

    def _extract_dept(self, c: Contradiction) -> Optional[str]:
        """从矛盾记录中提取科室信息"""
        if c.record_a and hasattr(c.record_a, 'dept'):
            return c.record_a.dept
        if c.record_b and hasattr(c.record_b, 'dept'):
            return c.record_b.dept
        return None

    def _serialize_record(self, record: Any) -> Optional[Dict]:
        """序列化记录对象"""
        if record is None:
            return None
        if hasattr(record, 'to_dict'):
            return record.to_dict()
        if isinstance(record, dict):
            return record
        return None

    def _format_record_str(self, record: Optional[Dict]) -> str:
        """格式化记录为可读字符串"""
        if not record:
            return "-"
        parts = []
        for key, value in record.items():
            if key not in ('patient_id',):
                parts.append(f"{key}: {value}")
        return ", ".join(parts) if parts else "-"

    def _get_version(self) -> str:
        """获取版本号"""
        return "1.0.0"
