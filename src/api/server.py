"""
Flask API 服务

提供 REST API 接口：
- GET /health: 健康检查
- POST /detect: 上传 CSV 数据，返回矛盾检测结果
- POST /remediation: 生成整改说明文
"""

import io
import logging
import os
from typing import Dict, List, Any, Optional

from flask import Flask, request, jsonify
import pandas as pd

from ..adapters.csv_adapter import OrderAdapter, BillingAdapter, EMRAdapter
from ..adapters.models import OrderRecord, BillingRecord, EMRRecord
from ..engine.timeline_builder import TimelineBuilder
from ..engine.contradiction_engine import ContradictionDetector, Contradiction
from ..llm.remediation_generator import RemediationGenerator

app = Flask(__name__)
logger = logging.getLogger(__name__)

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)


def parse_csv_upload(file_storage, required_columns: List[str]) -> List[Dict[str, Any]]:
    """
    解析上传的 CSV 文件。

    Args:
        file_storage: Flask 文件上传对象
        required_columns: 必填列名列表

    Returns:
        字典列表

    Raises:
        ValueError: CSV 格式错误
    """
    if not file_storage:
        return []

    try:
        # 读取 CSV 内容
        content = file_storage.read().decode("utf-8")
        df = pd.read_csv(io.StringIO(content))

        # 检查必填列
        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            raise ValueError(f"缺少必填列: {missing}")

        # 转换为字典列表
        return df.to_dict(orient="records")
    except Exception as e:
        logger.error(f"CSV 解析失败: {e}")
        raise ValueError(f"CSV 格式错误: {e}")


def records_to_objects(records: List[Dict[str, Any]], record_type: str) -> List:
    """
    将字典列表转换为模型对象。

    Args:
        records: 字典列表
        record_type: 记录类型 (order, billing, emr)

    Returns:
        模型对象列表
    """
    objects = []
    for rec in records:
        try:
            if record_type == "order":
                obj = OrderRecord.from_dict(rec)
            elif record_type == "billing":
                obj = BillingRecord.from_dict(rec)
            elif record_type == "emr":
                obj = EMRRecord.from_dict(rec)
            else:
                continue
            objects.append(obj)
        except Exception as e:
            logger.warning(f"记录解析失败: {e}, 跳过")
            continue
    return objects


@app.route("/health", methods=["GET"])
def health_check():
    """
    健康检查接口。

    Returns:
        JSON 响应
    """
    return jsonify({
        "status": "ok",
        "service": "EMR-Temporal-Inconsistency-Detector-API",
        "version": "1.0.0"
    })


@app.route("/detect", methods=["POST"])
def detect_contradictions():
    """
    矛盾检测接口。

    上传医嘱、计费、病历 CSV 数据，返回矛盾检测结果。

    请求格式 (multipart/form-data):
        - orders: 医嘱 CSV 文件（可选）
        - billing: 计费 CSV 文件（可选）
        - emr: 病历 CSV 文件（可选）

    返回格式 (JSON):
        {
            "success": true,
            "data": {
                "contradictions": [...],  # 矛盾列表
                "statistics": {...}       # 统计信息
            },
            "message": "检测完成"
        }
    """
    try:
        # 解析上传的 CSV 文件
        orders_file = request.files.get("orders")
        billing_file = request.files.get("billing")
        emr_file = request.files.get("emr")

        # 至少需要一个文件
        if not orders_file and not billing_file and not emr_file:
            return jsonify({
                "success": False,
                "error": "至少需要上传一个数据文件（orders, billing, 或 emr）"
            }), 400

        # 读取并转换数据
        orders_data = []
        billings_data = []
        emrs_data = []

        if orders_file:
            orders_raw = parse_csv_upload(
                orders_file,
                OrderAdapter.REQUIRED_FIELDS
            )
            orders_data = records_to_objects(orders_raw, "order")

        if billing_file:
            billing_raw = parse_csv_upload(
                billing_file,
                BillingAdapter.REQUIRED_FIELDS
            )
            billings_data = records_to_objects(billing_raw, "billing")

        if emr_file:
            emr_raw = parse_csv_upload(
                emr_file,
                EMRAdapter.REQUIRED_FIELDS
            )
            emrs_data = records_to_objects(emr_raw, "emr")

        logger.info(f"接收到数据: 医嘱 {len(orders_data)} 条, 计费 {len(billings_data)} 条, 病历 {len(emrs_data)} 条")

        # 构建时间链
        builder = TimelineBuilder()
        if orders_data:
            builder.add_orders(orders_data)
        if billings_data:
            builder.add_billings(billings_data)
        if emrs_data:
            builder.add_emrs(emrs_data)

        timelines = builder.build()

        # 检测矛盾
        detector = ContradictionDetector()
        contradictions = detector.detect_all_timelines(timelines)

        # 获取统计信息
        stats = detector.get_statistics(contradictions)

        # 序列化矛盾结果
        contradiction_list = [c.to_dict() for c in contradictions]

        logger.info(f"检测完成: 发现 {len(contradictions)} 个矛盾")

        return jsonify({
            "success": True,
            "data": {
                "contradictions": contradiction_list,
                "statistics": stats
            },
            "message": f"检测完成，发现 {len(contradictions)} 个矛盾"
        })

    except ValueError as e:
        logger.error(f"数据格式错误: {e}")
        return jsonify({
            "success": False,
            "error": str(e)
        }), 400
    except Exception as e:
        logger.error(f"检测失败: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": f"检测失败: {str(e)}"
        }), 500


@app.route("/remediation", methods=["POST"])
def generate_remediation():
    """
    整改说明文生成接口。

    请求格式 (JSON):
        {
            "contradictions": [...],  # 矛盾列表
            "dept_names": {           # 科室名称映射（可选）
                "patient_id": "科室名"
            }
        }

    返回格式 (JSON):
        {
            "success": true,
            "data": {
                "remediations": [
                    {
                        "contradiction": {...},
                        "text": "整改说明文内容"
                    }
                ]
            },
            "message": "生成完成"
        }
    """
    try:
        data = request.get_json()

        if not data:
            return jsonify({
                "success": False,
                "error": "请求体不能为空"
            }), 400

        contradictions_data = data.get("contradictions", [])
        dept_names = data.get("dept_names", {})

        if not contradictions_data:
            return jsonify({
                "success": False,
                "error": "矛盾列表不能为空"
            }), 400

        # 将字典转换为 Contradiction 对象
        contradictions = []
        for c_dict in contradictions_data:
            try:
                # 重建 Contradiction 对象
                from ..engine.contradiction_engine import ContradictionType, Severity, RemediationStatus
                from datetime import datetime

                # 处理时间戳
                timestamp_a = c_dict.get("timestamp_a")
                timestamp_b = c_dict.get("timestamp_b")

                if isinstance(timestamp_a, str):
                    timestamp_a = datetime.fromisoformat(timestamp_a.replace("/", "-"))
                if isinstance(timestamp_b, str):
                    timestamp_b = datetime.fromisoformat(timestamp_b.replace("/", "-"))

                contradiction = Contradiction(
                    patient_id=c_dict["patient_id"],
                    contradiction_type=ContradictionType(c_dict["contradiction_type"]),
                    timestamp_a=timestamp_a,
                    timestamp_b=timestamp_b,
                    record_a=c_dict.get("record_a"),
                    record_b=c_dict.get("record_b"),
                    severity=Severity(c_dict.get("severity", "WARNING")),
                    description=c_dict.get("description", ""),
                    status=RemediationStatus(c_dict.get("status", "PENDING")),
                    resolved_at=None,
                    resolved_by=""
                )
                contradictions.append(contradiction)
            except Exception as e:
                logger.warning(f"矛盾对象重建失败: {e}, 跳过")
                continue

        if not contradictions:
            return jsonify({
                "success": False,
                "error": "没有有效的矛盾记录"
            }), 400

        # 生成整改说明文
        generator = RemediationGenerator()
        remediation_results = generator.generate_batch(contradictions, dept_names)

        # 序列化结果
        remediation_list = []
        for contradiction, text in remediation_results:
            remediation_list.append({
                "contradiction": contradiction.to_dict(),
                "text": text
            })

        logger.info(f"整改说明文生成完成: {len(remediation_list)} 条")

        return jsonify({
            "success": True,
            "data": {
                "remediations": remediation_list
            },
            "message": f"生成完成，共 {len(remediation_list)} 条"
        })

    except Exception as e:
        logger.error(f"整改说明文生成失败: {e}", exc_info=True)
        return jsonify({
            "success": False,
            "error": f"生成失败: {str(e)}"
        }), 500


def run_server(host: str = "0.0.0.0", port: int = 5000, debug: bool = False):
    """
    启动 Flask 服务。

    Args:
        host: 监听地址
        port: 端口号
        debug: 调试模式
    """
    logger.info(f"启动 API 服务: http://{host}:{port}")
    app.run(host=host, port=port, debug=debug)


if __name__ == "__main__":
    run_server(debug=True)