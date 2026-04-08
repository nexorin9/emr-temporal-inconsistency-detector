"""
CSV 数据适配器

将 CSV 数据加载为模型对象。
"""

import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional

import pandas as pd

from .models import OrderRecord, BillingRecord, EMRRecord

logger = logging.getLogger(__name__)


def normalize_timestamp(value: str) -> datetime:
    """
    将不同精度的时间字符串统一转换为 datetime。

    支持格式：
    - 2024-01-01 10:00:00
    - 2024/1/1 10:00
    - 2024-01-01T10:00:00
    - 2024-01-01 10:00
    """
    if pd.isna(value):
        raise ValueError("时间戳为空")

    value = str(value).strip()

    # 尝试多种格式
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y/%m/%d %H:%M:%S",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y/%m/%d %H:%M",
        "%Y-%m-%d",
        "%Y/%m/%d",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue

    raise ValueError(f"无法解析时间格式: {value}")


class OrderAdapter:
    """医嘱数据适配器"""

    REQUIRED_FIELDS = ["patient_id", "order_id", "order_type", "order_time", "doctor_id", "dept"]

    @classmethod
    def read_orders(cls, csv_path: str) -> List[OrderRecord]:
        """
        读取医嘱 CSV 文件。

        Args:
            csv_path: CSV 文件路径

        Returns:
            OrderRecord 列表
        """
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {csv_path}")

        try:
            df = pd.read_csv(csv_path)
        except Exception as e:
            logger.error(f"读取 CSV 文件失败: {csv_path}, 错误: {e}")
            raise

        # 检查必填字段
        missing_fields = [f for f in cls.REQUIRED_FIELDS if f not in df.columns]
        if missing_fields:
            raise ValueError(f"缺少必填字段: {missing_fields}")

        records = []
        for idx, row in df.iterrows():
            # 检查必填字段是否为空
            for field in cls.REQUIRED_FIELDS:
                if pd.isna(row.get(field)):
                    logger.warning(f"第 {idx+2} 行缺少必填字段 {field}，跳过")
                    continue

            try:
                order_time = normalize_timestamp(row["order_time"])
                record = OrderRecord(
                    patient_id=str(row["patient_id"]),
                    order_id=str(row["order_id"]),
                    order_type=str(row["order_type"]),
                    order_time=order_time,
                    doctor_id=str(row["doctor_id"]),
                    dept=str(row["dept"]),
                )
                records.append(record)
            except Exception as e:
                logger.warning(f"第 {idx+2} 行解析失败: {e}")
                continue

        logger.info(f"成功读取 {len(records)} 条医嘱记录")
        return records


class BillingAdapter:
    """计费数据适配器"""

    REQUIRED_FIELDS = ["patient_id", "bill_id", "order_id", "bill_time", "amount", "item_name", "dept"]

    @classmethod
    def read_billing(cls, csv_path: str) -> List[BillingRecord]:
        """
        读取计费 CSV 文件。

        Args:
            csv_path: CSV 文件路径

        Returns:
            BillingRecord 列表
        """
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {csv_path}")

        try:
            df = pd.read_csv(csv_path)
        except Exception as e:
            logger.error(f"读取 CSV 文件失败: {csv_path}, 错误: {e}")
            raise

        # 检查必填字段
        missing_fields = [f for f in cls.REQUIRED_FIELDS if f not in df.columns]
        if missing_fields:
            raise ValueError(f"缺少必填字段: {missing_fields}")

        records = []
        for idx, row in df.iterrows():
            # 检查必填字段是否为空
            for field in cls.REQUIRED_FIELDS:
                if pd.isna(row.get(field)):
                    logger.warning(f"第 {idx+2} 行缺少必填字段 {field}，跳过")
                    continue

            try:
                bill_time = normalize_timestamp(row["bill_time"])
                record = BillingRecord(
                    patient_id=str(row["patient_id"]),
                    bill_id=str(row["bill_id"]),
                    order_id=str(row["order_id"]),
                    bill_time=bill_time,
                    amount=float(row["amount"]),
                    item_name=str(row["item_name"]),
                    dept=str(row["dept"]),
                )
                records.append(record)
            except Exception as e:
                logger.warning(f"第 {idx+2} 行解析失败: {e}")
                continue

        logger.info(f"成功读取 {len(records)} 条计费记录")
        return records


class EMRAdapter:
    """电子病历数据适配器"""

    REQUIRED_FIELDS = ["patient_id", "emr_id", "record_type", "write_time", "author_id", "dept"]

    @classmethod
    def read_emr(cls, csv_path: str) -> List[EMRRecord]:
        """
        读取电子病历 CSV 文件。

        Args:
            csv_path: CSV 文件路径

        Returns:
            EMRRecord 列表
        """
        path = Path(csv_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {csv_path}")

        try:
            df = pd.read_csv(csv_path)
        except Exception as e:
            logger.error(f"读取 CSV 文件失败: {csv_path}, 错误: {e}")
            raise

        # 检查必填字段
        missing_fields = [f for f in cls.REQUIRED_FIELDS if f not in df.columns]
        if missing_fields:
            raise ValueError(f"缺少必填字段: {missing_fields}")

        records = []
        for idx, row in df.iterrows():
            # 检查必填字段是否为空
            for field in cls.REQUIRED_FIELDS:
                if pd.isna(row.get(field)):
                    logger.warning(f"第 {idx+2} 行缺少必填字段 {field}，跳过")
                    continue

            try:
                write_time = normalize_timestamp(row["write_time"])
                record = EMRRecord(
                    patient_id=str(row["patient_id"]),
                    emr_id=str(row["emr_id"]),
                    record_type=str(row["record_type"]),
                    write_time=write_time,
                    author_id=str(row["author_id"]),
                    dept=str(row["dept"]),
                    content_summary=str(row.get("content_summary", "")) if not pd.isna(row.get("content_summary")) else "",
                )
                records.append(record)
            except Exception as e:
                logger.warning(f"第 {idx+2} 行解析失败: {e}")
                continue

        logger.info(f"成功读取 {len(records)} 条病历记录")
        return records