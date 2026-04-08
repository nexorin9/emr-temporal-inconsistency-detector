"""
科室整改状态跟踪模块

支持记录和管理科室整改状态（待整改/整改中/已完成）。
"""

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional

from .contradiction_engine import Contradiction, RemediationStatus

logger = logging.getLogger(__name__)


class StatusTracker:
    """
    整改状态跟踪器

    支持从 JSON 文件加载已有整改状态，
    标记矛盾为已完成，以及保存状态到文件。
    """

    def __init__(self):
        self._status_map: Dict[str, Dict] = {}

    def load_from_json(self, json_path: str) -> None:
        """
        从 JSON 文件加载整改状态。

        Args:
            json_path: 状态文件路径
        """
        path = Path(json_path)
        if not path.exists():
            logger.warning(f"状态文件不存在: {json_path}，将创建新状态")
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if "statuses" in data:
                    self._status_map = data["statuses"]
                logger.info(f"已加载 {len(self._status_map)} 条整改状态")
        except json.JSONDecodeError as e:
            logger.error(f"状态文件解析失败: {e}，将创建新状态")
            self._status_map = {}

    def save_to_json(self, json_path: str) -> None:
        """
        保存整改状态到 JSON 文件。

        Args:
            json_path: 状态文件路径
        """
        path = Path(json_path)
        path.parent.mkdir(parents=True, exist_ok=True)

        data = {
            "statuses": self._status_map,
            "updated_at": datetime.now().isoformat(),
        }

        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

        logger.info(f"整改状态已保存: {json_path}")

    def mark_resolved(
        self,
        contradiction_id: str,
        resolved_by: str = ""
    ) -> bool:
        """
        标记矛盾为已完成。

        Args:
            contradiction_id: 矛盾 ID（格式：patient_id_type_timestamp）
            resolved_by: 处理人

        Returns:
            是否成功标记
        """
        if contradiction_id not in self._status_map:
            self._status_map[contradiction_id] = {}

        self._status_map[contradiction_id]["status"] = RemediationStatus.RESOLVED.value
        self._status_map[contradiction_id]["resolved_at"] = datetime.now().isoformat()
        self._status_map[contradiction_id]["resolved_by"] = resolved_by

        logger.info(f"已标记矛盾 {contradiction_id} 为已完成，处理人: {resolved_by}")
        return True

    def mark_in_progress(
        self,
        contradiction_id: str,
        assigned_to: str = ""
    ) -> bool:
        """
        标记矛盾为整改中。

        Args:
            contradiction_id: 矛盾 ID
            assigned_to: 负责人

        Returns:
            是否成功标记
        """
        if contradiction_id not in self._status_map:
            self._status_map[contradiction_id] = {}

        self._status_map[contradiction_id]["status"] = RemediationStatus.IN_PROGRESS.value
        self._status_map[contradiction_id]["assigned_to"] = assigned_to

        logger.info(f"已标记矛盾 {contradiction_id} 为整改中")
        return True

    def get_status(self, contradiction_id: str) -> RemediationStatus:
        """
        获取矛盾整改状态。

        Args:
            contradiction_id: 矛盾 ID

        Returns:
            整改状态
        """
        status_data = self._status_map.get(contradiction_id, {})
        status_str = status_data.get("status", RemediationStatus.PENDING.value)
        try:
            return RemediationStatus(status_str)
        except ValueError:
            return RemediationStatus.PENDING

    def get_resolved_at(self, contradiction_id: str) -> Optional[datetime]:
        """
        获取矛盾完成时间。

        Args:
            contradiction_id: 矛盾 ID

        Returns:
            完成时间或 None
        """
        status_data = self._status_map.get(contradiction_id, {})
        resolved_at_str = status_data.get("resolved_at")
        if resolved_at_str:
            return datetime.fromisoformat(resolved_at_str)
        return None

    def get_resolved_by(self, contradiction_id: str) -> str:
        """
        获取矛盾处理人。

        Args:
            contradiction_id: 矛盾 ID

        Returns:
            处理人
        """
        status_data = self._status_map.get(contradiction_id, {})
        return status_data.get("resolved_by", "")

    def apply_to_contradictions(
        self,
        contradictions: List[Contradiction]
    ) -> List[Contradiction]:
        """
        将已保存的状态应用到矛盾列表。

        Args:
            contradictions: 矛盾列表

        Returns:
            更新后的矛盾列表
        """
        for c in contradictions:
            cid = self._generate_contradiction_id(c)
            if cid in self._status_map:
                c.status = self.get_status(cid)
                c.resolved_at = self.get_resolved_at(cid)
                c.resolved_by = self.get_resolved_by(cid)

        return contradictions

    def _generate_contradiction_id(self, contradiction: Contradiction) -> str:
        """
        生成矛盾唯一 ID。

        格式：patient_id_type_timestamp_a

        Args:
            contradiction: 矛盾对象

        Returns:
            矛盾 ID
        """
        timestamp_str = contradiction.timestamp_a.isoformat() if contradiction.timestamp_a else ""
        return f"{contradiction.patient_id}_{contradiction.contradiction_type.value}_{timestamp_str}"

    def get_statistics_by_status(
        self,
        contradictions: List[Contradiction]
    ) -> Dict[str, int]:
        """
        按整改状态统计矛盾数量。

        Args:
            contradictions: 矛盾列表

        Returns:
            状态 -> 数量的字典
        """
        stats = {
            RemediationStatus.PENDING.value: 0,
            RemediationStatus.IN_PROGRESS.value: 0,
            RemediationStatus.RESOLVED.value: 0,
        }

        for c in contradictions:
            stats[c.status.value] = stats.get(c.status.value, 0) + 1

        return stats