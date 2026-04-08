"""
数据模型定义模块

定义医嘱记录、计费记录、病历记录的数据模型。
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, Dict, Any


@dataclass
class OrderRecord:
    """医嘱记录"""
    patient_id: str
    order_id: str
    order_type: str  # 长期医嘱/临时医嘱
    order_time: datetime
    doctor_id: str
    dept: str

    def __repr__(self) -> str:
        return (f"OrderRecord(patient_id={self.patient_id}, order_id={self.order_id}, "
                f"order_type={self.order_type}, order_time={self.order_time}, "
                f"doctor_id={self.doctor_id}, dept={self.dept})")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "order_id": self.order_id,
            "order_type": self.order_type,
            "order_time": self.order_time.isoformat() if isinstance(self.order_time, datetime) else str(self.order_time),
            "doctor_id": self.doctor_id,
            "dept": self.dept,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "OrderRecord":
        order_time = data["order_time"]
        if isinstance(order_time, str):
            order_time = datetime.fromisoformat(order_time.replace("/", "-"))
        return cls(
            patient_id=data["patient_id"],
            order_id=data["order_id"],
            order_type=data["order_type"],
            order_time=order_time,
            doctor_id=data["doctor_id"],
            dept=data["dept"],
        )


@dataclass
class BillingRecord:
    """计费记录"""
    patient_id: str
    bill_id: str
    order_id: str
    bill_time: datetime
    amount: float
    item_name: str
    dept: str

    def __repr__(self) -> str:
        return (f"BillingRecord(patient_id={self.patient_id}, bill_id={self.bill_id}, "
                f"order_id={self.order_id}, bill_time={self.bill_time}, "
                f"amount={self.amount}, item_name={self.item_name}, dept={self.dept})")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "bill_id": self.bill_id,
            "order_id": self.order_id,
            "bill_time": self.bill_time.isoformat() if isinstance(self.bill_time, datetime) else str(self.bill_time),
            "amount": self.amount,
            "item_name": self.item_name,
            "dept": self.dept,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "BillingRecord":
        bill_time = data["bill_time"]
        if isinstance(bill_time, str):
            bill_time = datetime.fromisoformat(bill_time.replace("/", "-"))
        return cls(
            patient_id=data["patient_id"],
            bill_id=data["bill_id"],
            order_id=data["order_id"],
            bill_time=bill_time,
            amount=float(data["amount"]),
            item_name=data["item_name"],
            dept=data["dept"],
        )


@dataclass
class EMRRecord:
    """电子病历记录"""
    patient_id: str
    emr_id: str
    record_type: str  # 病程记录/护理记录/手术记录等
    write_time: datetime
    author_id: str
    dept: str
    content_summary: str = ""

    def __repr__(self) -> str:
        return (f"EMRRecord(patient_id={self.patient_id}, emr_id={self.emr_id}, "
                f"record_type={self.record_type}, write_time={self.write_time}, "
                f"author_id={self.author_id}, dept={self.dept}, "
                f"content_summary={self.content_summary[:20]}...)" if len(self.content_summary) > 20
                else f"EMRRecord(patient_id={self.patient_id}, emr_id={self.emr_id}, "
                f"record_type={self.record_type}, write_time={self.write_time}, "
                f"author_id={self.author_id}, dept={self.dept}, "
                f"content_summary={self.content_summary})")

    def to_dict(self) -> Dict[str, Any]:
        return {
            "patient_id": self.patient_id,
            "emr_id": self.emr_id,
            "record_type": self.record_type,
            "write_time": self.write_time.isoformat() if isinstance(self.write_time, datetime) else str(self.write_time),
            "author_id": self.author_id,
            "dept": self.dept,
            "content_summary": self.content_summary,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EMRRecord":
        write_time = data["write_time"]
        if isinstance(write_time, str):
            write_time = datetime.fromisoformat(write_time.replace("/", "-"))
        return cls(
            patient_id=data["patient_id"],
            emr_id=data["emr_id"],
            record_type=data["record_type"],
            write_time=write_time,
            author_id=data["author_id"],
            dept=data["dept"],
            content_summary=data.get("content_summary", ""),
        )
