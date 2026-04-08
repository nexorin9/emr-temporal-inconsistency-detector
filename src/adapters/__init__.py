"""
数据适配层模块

提供医嘱、计费、病历等数据的读取和模型定义。
"""

from .models import OrderRecord, BillingRecord, EMRRecord

__all__ = ["OrderRecord", "BillingRecord", "EMRRecord"]
