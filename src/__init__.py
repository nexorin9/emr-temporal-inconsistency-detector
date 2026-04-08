"""
src 包

病历时间矛盾智能检测系统
"""

from .engine.contradiction_engine import Contradiction, ContradictionDetector, ContradictionType, Severity
from .engine.timeline_builder import PatientTimeline, TimelineBuilder, TimelineEvent, EventType
from .adapters.models import BillingRecord, EMRRecord, OrderRecord

__all__ = [
    "Contradiction",
    "ContradictionDetector",
    "ContradictionType",
    "Severity",
    "PatientTimeline",
    "TimelineBuilder",
    "TimelineEvent",
    "EventType",
    "BillingRecord",
    "EMRRecord",
    "OrderRecord",
]