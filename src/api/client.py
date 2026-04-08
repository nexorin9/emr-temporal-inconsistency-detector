"""
API 客户端

封装 API 调用，方便其他服务集成。
"""

import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

import requests

logger = logging.getLogger(__name__)


class APIClient:
    """
    API 客户端

    用于调用 EMR-Temporal-Inconsistency-Detector API 服务。
    """

    def __init__(self, base_url: str = "http://localhost:5000", timeout: int = 60):
        """
        初始化 API 客户端。

        Args:
            base_url: API 服务地址
            timeout: 请求超时时间（秒）
        """
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    def health_check(self) -> Dict[str, Any]:
        """
        健康检查。

        Returns:
            健康状态信息
        """
        url = f"{self.base_url}/health"
        response = requests.get(url, timeout=self.timeout)
        response.raise_for_status()
        return response.json()

    def detect_contradictions(
        self,
        orders_path: Optional[str] = None,
        billing_path: Optional[str] = None,
        emr_path: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        检测矛盾。

        Args:
            orders_path: 医嘱 CSV 文件路径
            billing_path: 计费 CSV 文件路径
            emr_path: 病历 CSV 文件路径

        Returns:
            检测结果，包含 contradictions 和 statistics
        """
        url = f"{self.base_url}/detect"

        files = {}
        data = {}

        if orders_path:
            files["orders"] = open(orders_path, "rb")
        if billing_path:
            files["billing"] = open(billing_path, "rb")
        if emr_path:
            files["emr"] = open(emr_path, "rb")

        if not files:
            raise ValueError("至少需要提供一个数据文件路径")

        try:
            response = requests.post(
                url,
                files=files,
                timeout=self.timeout
            )
            response.raise_for_status()
            result = response.json()

            if not result.get("success"):
                raise RuntimeError(f"API 调用失败: {result.get('error')}")

            return result.get("data", {})
        finally:
            # 关闭所有打开的文件
            for f in files.values():
                f.close()

    def generate_remediation(
        self,
        contradictions: List[Dict[str, Any]],
        dept_names: Optional[Dict[str, str]] = None
    ) -> Dict[str, Any]:
        """
        生成整改说明文。

        Args:
            contradictions: 矛盾列表
            dept_names: 科室名称映射

        Returns:
            整改说明文列表
        """
        url = f"{self.base_url}/remediation"

        payload = {
            "contradictions": contradictions,
            "dept_names": dept_names or {}
        }

        response = requests.post(
            url,
            json=payload,
            timeout=self.timeout
        )
        response.raise_for_status()
        result = response.json()

        if not result.get("success"):
            raise RuntimeError(f"API 调用失败: {result.get('error')}")

        return result.get("data", {})

    def detect_and_remediate(
        self,
        orders_path: Optional[str] = None,
        billing_path: Optional[str] = None,
        emr_path: Optional[str] = None,
        dept_names: Optional[Dict[str, str]] = None
    ) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
        """
        一站式检测矛盾并生成整改说明文。

        Args:
            orders_path: 医嘱 CSV 文件路径
            billing_path: 计费 CSV 文件路径
            emr_path: 病历 CSV 文件路径
            dept_names: 科室名称映射

        Returns:
            (contradictions, remediations, statistics) 元组
        """
        # 1. 检测矛盾
        detection_data = self.detect_contradictions(
            orders_path=orders_path,
            billing_path=billing_path,
            emr_path=emr_path
        )

        contradictions = detection_data.get("contradictions", [])
        statistics = detection_data.get("statistics", {})

        # 2. 生成整改说明文
        if contradictions:
            remediation_data = self.generate_remediation(
                contradictions=contradictions,
                dept_names=dept_names
            )
            remediations = remediation_data.get("remediations", [])
        else:
            remediations = []

        return contradictions, remediations, statistics


def demo():
    """演示如何使用 API 客户端"""
    import os

    # 假设 API 服务运行在 localhost:5000
    client = APIClient(base_url="http://localhost:5000")

    # 健康检查
    print("健康检查:")
    health = client.health_check()
    print(f"  状态: {health}")

    # 检测矛盾
    print("\n检测矛盾:")
    data_dir = Path(__file__).parent.parent.parent / "data"

    contradictions, remediations, stats = client.detect_and_remediate(
        orders_path=str(data_dir / "orders_sim.csv"),
        billing_path=str(data_dir / "billing_sim.csv"),
        emr_path=str(data_dir / "emr_sim.csv")
    )

    print(f"  发现矛盾: {stats.get('total', 0)} 个")
    print(f"  生成整改说明文: {len(remediations)} 条")

    for rem in remediations[:3]:
        print(f"\n  矛盾ID: {rem['contradiction']['patient_id']}")
        print(f"  说明文: {rem['text'][:100]}...")


if __name__ == "__main__":
    demo()