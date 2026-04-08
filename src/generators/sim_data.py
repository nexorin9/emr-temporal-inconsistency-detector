"""
模拟数据生成器

生成模拟医嘱、计费、病历 CSV 数据，包含正常数据和时间矛盾数据。
"""

import json
import os
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# 基础时间锚点：2024-03-01
BASE_DATE = datetime(2024, 3, 1)

# 科室列表
DEPTS = ["心内科", "神经内科", "呼吸内科", "消化内科", "内分泌科", "肾内科", "血液科", "骨科", "普外科", "泌尿外科"]

# 医生 ID 前缀
DOCTOR_IDS = [f"D{str(i).zfill(3)}" for i in range(1, 21)]

# 护士 ID 前缀
NURSE_IDS = [f"N{str(i).zfill(3)}" for i in range(1, 31)]

# 医嘱类型
ORDER_TYPES = ["长期医嘱", "临时医嘱"]

# 病历记录类型
EMR_TYPES = ["病程记录", "护理记录", "手术记录", "出院小结", "入院记录"]

# 收费项目
BILL_ITEMS = [
    ("西药费", 25.0, "药库"),
    ("检查费", 150.0, "检查科"),
    ("化验费", 80.0, "检验科"),
    ("治疗费", 100.0, "治疗室"),
    ("材料费", 200.0, "材料科"),
    ("床位费", 50.0, "住院处"),
    ("护理费", 30.0, "护理部"),
    ("手术费", 500.0, "手术室"),
    ("输血费", 300.0, "血库"),
    ("吸氧费", 20.0, "护理部"),
]


def random_patient_id():
    """生成随机患者 ID"""
    return f"P{str(random.randint(1, 100)).zfill(4)}"


def random_dept():
    """随机科室"""
    return random.choice(DEPTS)


def random_doctor():
    """随机医生"""
    return random.choice(DOCTOR_IDS)


def random_nurse():
    """随机护士"""
    return random.choice(NURSE_IDS)


def random_time(base: datetime, offset_days: int = 0, offset_hours: int = 0, offset_minutes: int = 0):
    """生成随机时间"""
    return base + timedelta(
        days=offset_days,
        hours=offset_hours,
        minutes=offset_minutes
    )


def generate_admission_time(patient_id: str) -> datetime:
    """生成入院时间"""
    day_offset = random.randint(0, 25)
    return datetime(2024, 3, 1, random.randint(8, 18), random.randint(0, 59), random.randint(0, 59))


def generate_orders_normal(patient_id: str, admission_time: datetime, n_orders: int = 5):
    """生成正常医嘱记录"""
    orders = []
    for i in range(n_orders):
        order_time = admission_time + timedelta(hours=random.randint(1, 48), minutes=random.randint(0, 59))
        orders.append({
            "patient_id": patient_id,
            "order_id": f"ORD{patient_id[1:]}{str(i+1).zfill(2)}",
            "order_type": random.choice(ORDER_TYPES),
            "order_time": order_time.strftime("%Y-%m-%d %H:%M:%S"),
            "doctor_id": random_doctor(),
            "dept": random_dept(),
        })
    return orders


def generate_billing_normal(patient_id: str, admission_time: datetime, order_ids: list):
    """生成正常计费记录（计费时间晚于医嘱）"""
    billings = []
    for o in order_ids:
        order_id = o["order_id"]
        order_time = datetime.strptime(o["order_time"], "%Y-%m-%d %H:%M:%S")
        # 计费时间晚于医嘱 30 分钟到 2 小时
        bill_time = order_time + timedelta(minutes=random.randint(30, 120))
        item_name, base_price, _ = random.choice(BILL_ITEMS)
        billings.append({
            "patient_id": patient_id,
            "bill_id": f"BILL{patient_id[1:]}{str(len(billings)+1).zfill(2)}",
            "order_id": order_id,
            "bill_time": bill_time.strftime("%Y-%m-%d %H:%M:%S"),
            "amount": base_price * random.uniform(0.8, 1.5),
            "item_name": item_name,
            "dept": random.choice(DEPTS),
        })
    return billings


def generate_emr_normal(patient_id: str, admission_time: datetime, n_records: int = 3):
    """生成正常病历记录（书写时间晚于医嘱）"""
    records = []
    for i in range(n_records):
        # 病历书写时间晚于入院 2-24 小时
        write_time = admission_time + timedelta(hours=random.randint(2, 24), minutes=random.randint(0, 59))
        records.append({
            "patient_id": patient_id,
            "emr_id": f"EMR{patient_id[1:]}{str(i+1).zfill(2)}",
            "record_type": random.choice(EMR_TYPES),
            "write_time": write_time.strftime("%Y-%m-%d %H:%M:%S"),
            "author_id": random_doctor() if i % 2 == 0 else random_nurse(),
            "dept": random.choice(DEPTS),
            "content_summary": f"患者{patient_id}的{random.choice(EMR_TYPES)}，病情稳定，继续观察治疗。",
        })
    return records


def generate_patients_with_contradictions():
    """
    生成包含矛盾的患者数据
    返回: dict 键为 patient_id，值为 {"type": str, "data": dict}
    """
    contradictions = {}

    # Type 1: 先计费后补写 (billing before order) - 5 个患者
    for i in range(5):
        patient_id = f"P{str(901 + i).zfill(4)}"
        admission_time = generate_admission_time(patient_id)
        order_time = admission_time + timedelta(hours=random.randint(2, 12))

        # 医嘱
        order_id = f"ORD{patient_id[1:]}01"
        orders = [{
            "patient_id": patient_id,
            "order_id": order_id,
            "order_type": "临时医嘱",
            "order_time": order_time.strftime("%Y-%m-%d %H:%M:%S"),
            "doctor_id": random_doctor(),
            "dept": random.choice(DEPTS),
        }]

        # 计费时间早于医嘱（矛盾）
        bill_time = order_time - timedelta(minutes=random.randint(10, 120))
        item_name, base_price, _ = BILL_ITEMS[0]
        billings = [{
            "patient_id": patient_id,
            "bill_id": f"BILL{patient_id[1:]}01",
            "order_id": order_id,
            "bill_time": bill_time.strftime("%Y-%m-%d %H:%M:%S"),
            "amount": base_price,
            "item_name": item_name,
            "dept": random.choice(DEPTS),
        }]

        # 正常病历
        emrs = generate_emr_normal(patient_id, admission_time, 2)

        contradictions[patient_id] = {
            "type": "BILLING_BEFORE_ORDER",
            "admission_time": admission_time,
            "orders": orders,
            "billings": billings,
            "emrs": emrs,
        }

    # Type 2: 医嘱时间早于入院时间 (order before admission) - 5 个患者
    for i in range(5):
        patient_id = f"P{str(906 + i).zfill(4)}"
        # 先设置入院时间
        admission_time = generate_admission_time(patient_id)

        # 医嘱时间早于入院（矛盾）- 提前 1-6 小时
        order_time = admission_time - timedelta(hours=random.randint(1, 6))
        orders = [{
            "patient_id": patient_id,
            "order_id": f"ORD{patient_id[1:]}01",
            "order_type": "临时医嘱",
            "order_time": order_time.strftime("%Y-%m-%d %H:%M:%S"),
            "doctor_id": random_doctor(),
            "dept": random.choice(DEPTS),
        }]

        # 正常计费（晚于医嘱）
        bill_time = admission_time + timedelta(minutes=random.randint(30, 120))
        item_name, base_price, _ = BILL_ITEMS[0]
        billings = [{
            "patient_id": patient_id,
            "bill_id": f"BILL{patient_id[1:]}01",
            "order_id": f"ORD{patient_id[1:]}01",
            "bill_time": bill_time.strftime("%Y-%m-%d %H:%M:%S"),
            "amount": base_price,
            "item_name": item_name,
            "dept": random.choice(DEPTS),
        }]

        # 正常病历
        emrs = generate_emr_normal(patient_id, admission_time, 2)

        contradictions[patient_id] = {
            "type": "ORDER_BEFORE_ADMISSION",
            "admission_time": admission_time,
            "orders": orders,
            "billings": billings,
            "emrs": emrs,
        }

    # Type 3: 护理执行时间早于医嘱 (emr write before order) - 5 个患者
    for i in range(5):
        patient_id = f"P{str(911 + i).zfill(4)}"
        admission_time = generate_admission_time(patient_id)
        order_time = admission_time + timedelta(hours=random.randint(2, 12))

        # 正常医嘱
        order_id = f"ORD{patient_id[1:]}01"
        orders = [{
            "patient_id": patient_id,
            "order_id": order_id,
            "order_type": "临时医嘱",
            "order_time": order_time.strftime("%Y-%m-%d %H:%M:%S"),
            "doctor_id": random_doctor(),
            "dept": random.choice(DEPTS),
        }]

        # 病历书写时间早于医嘱（矛盾）
        write_time = order_time - timedelta(minutes=random.randint(30, 180))
        emrs = [{
            "patient_id": patient_id,
            "emr_id": f"EMR{patient_id[1:]}01",
            "record_type": "护理记录",
            "write_time": write_time.strftime("%Y-%m-%d %H:%M:%S"),
            "author_id": random_nurse(),
            "dept": random.choice(DEPTS),
            "content_summary": f"患者{patient_id}的护理记录，病情稳定。",
        }]

        # 正常计费
        bill_time = order_time + timedelta(minutes=random.randint(30, 120))
        item_name, base_price, _ = BILL_ITEMS[0]
        billings = [{
            "patient_id": patient_id,
            "bill_id": f"BILL{patient_id[1:]}01",
            "order_id": order_id,
            "bill_time": bill_time.strftime("%Y-%m-%d %H:%M:%S"),
            "amount": base_price,
            "item_name": item_name,
            "dept": random.choice(DEPTS),
        }]

        contradictions[patient_id] = {
            "type": "EMR_WRITE_BEFORE_ORDER",
            "admission_time": admission_time,
            "orders": orders,
            "billings": billings,
            "emrs": emrs,
        }

    return contradictions


def generate_normal_patients(n: int = 35):
    """生成正常患者数据（无矛盾）"""
    patients = {}
    for i in range(n):
        patient_id = f"P{str(100 + i).zfill(4)}"
        admission_time = generate_admission_time(patient_id)

        # 生成 3-6 条医嘱
        n_orders = random.randint(3, 6)
        orders = generate_orders_normal(patient_id, admission_time, n_orders)

        # 生成 3-6 条计费（每条医嘱对应一条计费）
        order_ids = [{"order_id": o["order_id"], "order_time": o["order_time"]} for o in orders]
        billings = generate_billing_normal(patient_id, admission_time, order_ids)

        # 生成 2-4 条病历
        n_emrs = random.randint(2, 4)
        emrs = generate_emr_normal(patient_id, admission_time, n_emrs)

        patients[patient_id] = {
            "admission_time": admission_time,
            "orders": orders,
            "billings": billings,
            "emrs": emrs,
        }
    return patients


def generate_all_sim_data(output_dir: str):
    """生成所有模拟数据"""
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    # 生成矛盾患者数据
    contradiction_patients = generate_patients_with_contradictions()

    # 生成正常患者数据
    normal_patients = generate_normal_patients(35)

    # 合并所有患者
    all_patients = {**normal_patients, **contradiction_patients}

    # 收集所有记录
    all_orders = []
    all_billings = []
    all_emrs = []

    # ground truth
    ground_truth = {
        "total_patients": len(all_patients),
        "patients_with_contradictions": list(contradiction_patients.keys()),
        "contradictions": {}
    }

    for patient_id, data in contradiction_patients.items():
        all_orders.extend(data["orders"])
        all_billings.extend(data["billings"])
        all_emrs.extend(data["emrs"])

        ground_truth["contradictions"][patient_id] = {
            "type": data["type"],
            "description": {
                "BILLING_BEFORE_ORDER": "先计费后补写：计费时间早于关联医嘱开具时间",
                "ORDER_BEFORE_ADMISSION": "医嘱时间早于入院：医嘱开具时间早于患者入院时间",
                "EMR_WRITE_BEFORE_ORDER": "护理记录早于医嘱：护理记录书写时间早于关联医嘱开具时间",
            }.get(data["type"], "未知矛盾类型")
        }

    for patient_id, data in normal_patients.items():
        all_orders.extend(data["orders"])
        all_billings.extend(data["billings"])
        all_emrs.extend(data["emrs"])

    # 打乱顺序（模拟真实数据）
    random.shuffle(all_orders)
    random.shuffle(all_billings)
    random.shuffle(all_emrs)

    # 保存 CSV
    orders_df = pd.DataFrame(all_orders)
    orders_df = orders_df.sort_values(by=["patient_id", "order_time"])
    orders_df.to_csv(output_path / "orders_sim.csv", index=False, encoding="utf-8")

    billings_df = pd.DataFrame(all_billings)
    billings_df = billings_df.sort_values(by=["patient_id", "bill_time"])
    billings_df.to_csv(output_path / "billing_sim.csv", index=False, encoding="utf-8")

    emrs_df = pd.DataFrame(all_emrs)
    emrs_df = emrs_df.sort_values(by=["patient_id", "write_time"])
    emrs_df.to_csv(output_path / "emr_sim.csv", index=False, encoding="utf-8")

    # 保存 ground truth
    with open(output_path / "ground_truth.json", "w", encoding="utf-8") as f:
        json.dump(ground_truth, f, ensure_ascii=False, indent=2)

    print(f"生成模拟数据完成:")
    print(f"  - 患者总数: {len(all_patients)}")
    print(f"  - 正常患者: {len(normal_patients)}")
    print(f"  - 矛盾患者: {len(contradiction_patients)}")
    print(f"  - 医嘱记录: {len(all_orders)}")
    print(f"  - 计费记录: {len(all_billings)}")
    print(f"  - 病历记录: {len(all_emrs)}")
    print(f"  输出目录: {output_path}")

    return ground_truth


if __name__ == "__main__":
    # 获取项目根目录 (emr-temporal-inconsistency-detector/data)
    project_root = Path(__file__).parent.parent.parent
    data_dir = project_root / "data"
    generate_all_sim_data(data_dir)