"""
API 服务层

提供 REST API 接口用于病历时间矛盾检测。
"""

from .server import app, run_server
from .client import APIClient

__all__ = ["app", "run_server", "APIClient"]