"""
可视化模块

提供时间链可视化和矛盾标记功能。
"""

from .timeline_chart import (
    ContradictionMarker,
    TimelineSVGGenerator,
    generate_timeline_svg,
    generate_patient_timeline_html,
    generate_batch_timelines_html,
)

__all__ = [
    "ContradictionMarker",
    "TimelineSVGGenerator",
    "generate_timeline_svg",
    "generate_patient_timeline_html",
    "generate_batch_timelines_html",
]
