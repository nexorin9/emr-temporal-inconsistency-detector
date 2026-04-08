"""
CLI 核心模块

实现命令行参数解析和主流程控制。
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Dict, List, Optional

from ..adapters.csv_adapter import BillingAdapter, EMRAdapter, OrderAdapter
from ..engine.contradiction_engine import Contradiction, ContradictionDetector, RemediationStatus, Severity
from ..engine.status_tracker import StatusTracker
from ..engine.timeline_builder import TimelineBuilder
from ..llm.remediation_generator import RemediationGenerator
from ..reports.html_report import HTMLReportGenerator
from ..engine.trend_analyzer import TrendAnalyzer
from ..visualization.trend_chart import generate_trend_svg, generate_trend_html


def setup_logging(verbose: bool = False) -> None:
    """配置日志级别"""
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )


def validate_args(args: argparse.Namespace) -> bool:
    """
    验证命令行参数。

    Args:
        args: 解析后的命令行参数

    Returns:
        参数是否有效
    """
    errors = []

    # --trend 模式：只需要 trend 目录
    if args.trend is not None:
        if not args.trend:
            errors.append("--trend 需要指定至少一个 output/ 目录路径")
        for dir_path in args.trend:
            if not Path(dir_path).exists():
                errors.append(f"目录不存在: {dir_path}")
        if args.output:
            output_path = Path(args.output)
            try:
                output_path.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                errors.append(f"无法创建输出目录: {args.output}, 错误: {e}")
        if errors:
            for error in errors:
                print(f"错误: {error}", file=sys.stderr)
            return False
        return True

    # --mark-resolved 模式只需要输出目录，不需要数据文件
    if args.mark_resolved:
        if not args.output:
            errors.append("--mark-resolved 需要配合 --output 使用")
        if errors:
            for error in errors:
                print(f"错误: {error}", file=sys.stderr)
            return False
        return True

    # 检查文件是否存在
    if args.orders and not Path(args.orders).exists():
        errors.append(f"医嘱数据文件不存在: {args.orders}")

    if args.billing and not Path(args.billing).exists():
        errors.append(f"计费数据文件不存在: {args.billing}")

    if args.emr and not Path(args.emr).exists():
        errors.append(f"病历数据文件不存在: {args.emr}")

    # 至少需要一个数据文件
    if not args.orders and not args.billing and not args.emr:
        errors.append("至少需要指定一个数据文件（--orders, --billing, 或 --emr）")

    # 检查输出目录
    if args.output:
        output_path = Path(args.output)
        try:
            output_path.mkdir(parents=True, exist_ok=True)
        except Exception as e:
            errors.append(f"无法创建输出目录: {args.output}, 错误: {e}")

    if errors:
        for error in errors:
            print(f"错误: {error}", file=sys.stderr)
        return False

    return True


def load_data(args: argparse.Namespace) -> tuple:
    """
    加载数据。

    Args:
        args: 命令行参数

    Returns:
        (orders, billings, emrs) 元组
    """
    logger = logging.getLogger(__name__)
    orders = []
    billings = []
    emrs = []

    if args.orders:
        logger.info(f"读取医嘱数据: {args.orders}")
        orders = OrderAdapter.read_orders(args.orders)
        logger.info(f"成功读取 {len(orders)} 条医嘱记录")

    if args.billing:
        logger.info(f"读取计费数据: {args.billing}")
        billings = BillingAdapter.read_billing(args.billing)
        logger.info(f"成功读取 {len(billings)} 条计费记录")

    if args.emr:
        logger.info(f"读取病历数据: {args.emr}")
        emrs = EMRAdapter.read_emr(args.emr)
        logger.info(f"成功读取 {len(emrs)} 条病历记录")

    return orders, billings, emrs


def build_timelines(orders: List, billings: List, emrs: List) -> Dict:
    """
    构建患者时间链。

    Args:
        orders: 医嘱记录列表
        billings: 计费记录列表
        emrs: 病历记录列表

    Returns:
        患者 ID -> PatientTimeline 的字典
    """
    logger = logging.getLogger(__name__)
    builder = TimelineBuilder()

    if orders:
        builder.add_orders(orders)
    if billings:
        builder.add_billings(billings)
    if emrs:
        builder.add_emrs(emrs)

    timelines = builder.build()
    logger.info(f"时间链构建完成，共 {len(timelines)} 个患者")

    return timelines


def detect_contradictions(timelines: Dict) -> List[Contradiction]:
    """
    检测时间矛盾。

    Args:
        timelines: 患者时间链字典

    Returns:
        矛盾列表
    """
    logger = logging.getLogger(__name__)
    detector = ContradictionDetector()

    all_contradictions = detector.detect_all_timelines(timelines)
    logger.info(f"矛盾检测完成，共发现 {len(all_contradictions)} 个矛盾")

    return all_contradictions


def print_summary(contradictions: List[Contradiction]) -> None:
    """
    打印统计摘要。

    Args:
        contradictions: 矛盾列表
    """
    detector = ContradictionDetector()
    stats = detector.get_statistics(contradictions)

    print("\n" + "=" * 50)
    print("矛盾检测统计摘要")
    print("=" * 50)
    print(f"矛盾总数: {stats['total']}")

    print("\n按类型统计:")
    for type_name, count in stats["by_type"].items():
        print(f"  {type_name}: {count}")

    print("\n按严重程度统计:")
    severity_labels = {
        "CRITICAL": "严重（直接违规）",
        "WARNING": "警告（疑似矛盾）",
        "INFO": "提示（需人工确认）"
    }
    for severity_name, count in stats["by_severity"].items():
        label = severity_labels.get(severity_name, severity_name)
        print(f"  {label}: {count}")

    print("\n按患者统计 (前10):")
    sorted_patients = sorted(
        stats["by_patient"].items(),
        key=lambda x: x[1],
        reverse=True
    )[:10]
    for patient_id, count in sorted_patients:
        print(f"  患者 {patient_id}: {count} 个矛盾")

    print("=" * 50)


def print_contradictions(contradictions: List[Contradiction]) -> None:
    """
    打印矛盾详情。

    Args:
        contradictions: 矛盾列表
    """
    if not contradictions:
        print("\n未检测到时间矛盾。")
        return

    print("\n" + "=" * 80)
    print("矛盾详情清单")
    print("=" * 80)

    detector = ContradictionDetector()
    stats = detector.get_statistics(contradictions)

    for i, contradiction in enumerate(contradictions, 1):
        print(f"\n[{i}] {contradiction.contradiction_type.value}")
        print(f"    患者ID: {contradiction.patient_id}")
        print(f"    严重程度: {contradiction.severity.value}")
        print(f"    时间A: {contradiction.timestamp_a}")
        print(f"    时间B: {contradiction.timestamp_b}")
        print(f"    描述: {contradiction.description}")

    print("\n" + "=" * 80)


def export_results(
    contradictions: List[Contradiction],
    output_dir: str,
    formats: List[str],
    tracker: Optional[StatusTracker] = None
) -> None:
    """
    导出结果到文件。

    Args:
        contradictions: 矛盾列表
        output_dir: 输出目录
        formats: 导出格式列表
        tracker: 状态跟踪器（可选）
    """
    logger = logging.getLogger(__name__)
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    if "json" in formats:
        json_file = output_path / "contradictions.json"
        import json
        with open(json_file, "w", encoding="utf-8") as f:
            data = [c.to_dict() for c in contradictions]
            json.dump(data, f, ensure_ascii=False, indent=2)
        logger.info(f"已导出 JSON: {json_file}")

    if "csv" in formats:
        csv_file = output_path / "contradictions.csv"
        import csv
        with open(csv_file, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow([
                "patient_id", "contradiction_type", "severity", "status",
                "timestamp_a", "timestamp_b", "description",
                "resolved_at", "resolved_by"
            ])
            for c in contradictions:
                writer.writerow([
                    c.patient_id,
                    c.contradiction_type.value,
                    c.severity.value,
                    c.status.value,
                    c.timestamp_a.isoformat() if c.timestamp_a else "",
                    c.timestamp_b.isoformat() if c.timestamp_b else "",
                    c.description,
                    c.resolved_at.isoformat() if c.resolved_at else "",
                    c.resolved_by
                ])
        logger.info(f"已导出 CSV: {csv_file}")

    if "html" in formats:
        html_file = output_path / "contradictions.html"
        generate_html_report(contradictions, html_file)
        logger.info(f"已导出 HTML: {html_file}")

    # 保存整改状态
    if tracker:
        status_file = output_path / "status.json"
        tracker.save_to_json(str(status_file))
        logger.info(f"整改状态已保存: {status_file}")


def generate_html_report(contradictions: List[Contradiction], output_file: Path) -> None:
    """
    生成 HTML 报告。

    Args:
        contradictions: 矛盾列表
        output_file: 输出文件路径
    """
    generator = HTMLReportGenerator()
    generator.generate(contradictions, None, output_file)


def run_trend_analysis(output_dirs: List[str], output_path: Optional[str] = None) -> None:
    """
    运行趋势分析。

    Args:
        output_dirs: 多个 output/ 目录列表
        output_path: 可选的输出路径
    """
    logger = logging.getLogger(__name__)

    analyzer = TrendAnalyzer()
    loaded = analyzer.load_from_multiple_dirs(output_dirs)

    if loaded == 0:
        print("错误: 未成功加载任何批次报告，请检查路径是否包含 contradictions.json", file=sys.stderr)
        sys.exit(1)

    print(f"\n已加载 {loaded} 个批次报告")
    summary = analyzer.get_summary()
    print(f"批次数量: {summary['batch_count']}")
    print(f"矛盾总数: {summary['total_contradictions']}")
    if summary['date_range'][0]:
        print(f"日期范围: {summary['date_range'][0]} ~ {summary['date_range'][1]}")
    print(f"涉及科室: {', '.join(summary['depts']) if summary['depts'] else '无'}")

    print("\n各科室矛盾统计:")
    for dept, count in sorted(summary['dept_totals'].items(), key=lambda x: x[1], reverse=True):
        print(f"  {dept}: {count}")

    # 生成趋势图
    trend_data = analyzer.get_trend_data()
    dept_trends = analyzer.get_dept_trends()

    if output_path:
        output_dir = Path(output_path)
        output_dir.mkdir(parents=True, exist_ok=True)

        # 保存 SVG
        svg = generate_trend_svg(trend_data, dept_trends, "矛盾趋势分析")
        svg_file = output_dir / "trend_chart.svg"
        with open(svg_file, "w", encoding="utf-8") as f:
            f.write(svg)
        logger.info(f"趋势图 SVG 已保存: {svg_file}")

        # 保存 HTML
        html = generate_trend_html(trend_data, dept_trends, "矛盾趋势分析")
        html_file = output_dir / "trend_report.html"
        with open(html_file, "w", encoding="utf-8") as f:
            f.write(html)
        logger.info(f"趋势报告 HTML 已保存: {html_file}")

        print(f"\n趋势报告已保存到: {output_dir}")
    else:
        # 仅输出 SVG 到控制台（调试用）
        svg = generate_trend_svg(trend_data, dept_trends, "矛盾趋势分析")
        print("\n" + svg)


def run_pipeline(args: argparse.Namespace) -> None:
    """
    运行完整检测流程。

    Args:
        args: 命令行参数
    """
    logger = logging.getLogger(__name__)

    # 0. 初始化状态跟踪器
    tracker = StatusTracker()
    if args.load_status:
        tracker.load_from_json(args.load_status)

    # 处理 --mark-resolved 参数
    if args.mark_resolved:
        if not args.output:
            print("错误: --mark-resolved 需要配合 --output 使用", file=sys.stderr)
            sys.exit(1)
        # 加载已有状态文件
        status_file = Path(args.output) / "status.json"
        if status_file.exists():
            tracker.load_from_json(str(status_file))
        # 标记为已完成
        tracker.mark_resolved(args.mark_resolved, resolved_by=args.resolved_by or "")
        tracker.save_to_json(str(status_file))
        print(f"已标记矛盾 {args.mark_resolved} 为已完成")
        return

    # 1. 加载数据
    orders, billings, emrs = load_data(args)

    # 2. 构建时间链
    timelines = build_timelines(orders, billings, emrs)

    # 3. 检测矛盾
    contradictions = detect_contradictions(timelines)

    # 3.5 应用已有整改状态
    if args.load_status:
        contradictions = tracker.apply_to_contradictions(contradictions)

    # 4. 生成整改说明文（可选）
    if not args.no_llm and contradictions:
        logger.info("生成整改说明文...")
        generator = RemediationGenerator(enable_cache=not args.no_cache)
        remediation_texts = generator.generate_batch(contradictions)
        logger.info(f"整改说明文生成完成，共 {len(remediation_texts)} 条")

    # 5. 输出结果
    if args.summary:
        print_summary(contradictions)
    else:
        print_summary(contradictions)
        print_contradictions(contradictions)

    # 6. 导出文件
    if args.output and args.format:
        export_results(contradictions, args.output, args.format, tracker)
        logger.info(f"结果已导出到: {args.output}")


def main() -> None:
    """CLI 主入口"""
    parser = argparse.ArgumentParser(
        description="病历时间矛盾智能检测系统",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例:
  python -m src --orders data/orders.csv --billing data/billing.csv --emr data/emr.csv
  python -m src --orders data/orders.csv --billing data/billing.csv --output output/
  python -m src --orders data/orders.csv --billing data/billing.csv --emr data/emr.csv --no-llm
  python -m src --orders data/orders.csv --format json csv html --output output/
  python -m src --output output/ --mark-resolved "P001_BILLING_BEFORE_ORDER_2024-01-01T10:00:00" --resolved-by "张三"
  python -m src --orders data/orders.csv --billing data/billing.csv --output output/ --load-status output/status.json
  python -m src --trend output_dir1 output_dir2 --output trend_report/
  python -m src --trend output_dir1,output_dir2,output_dir3 --output trend_report/
        """
    )

    # 数据文件参数
    parser.add_argument(
        "--orders",
        type=str,
        help="医嘱数据 CSV 文件路径"
    )
    parser.add_argument(
        "--billing",
        type=str,
        help="计费数据 CSV 文件路径"
    )
    parser.add_argument(
        "--emr",
        type=str,
        help="电子病历数据 CSV 文件路径"
    )

    # 输出参数
    parser.add_argument(
        "--output",
        type=str,
        help="输出目录路径"
    )
    parser.add_argument(
        "--format",
        nargs="+",
        choices=["json", "csv", "html"],
        default=["json"],
        help="导出格式 (默认: json)"
    )

    # 功能参数
    parser.add_argument(
        "--no-llm",
        action="store_true",
        help="跳过 LLM 整改说明文生成"
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="禁用相同类型矛盾的缓存（默认启用缓存以减少 API 调用）"
    )
    parser.add_argument(
        "--summary",
        action="store_true",
        help="仅输出统计摘要，不输出详细矛盾清单"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="输出详细日志"
    )
    parser.add_argument(
        "--mark-resolved",
        type=str,
        help="标记矛盾为已完成（矛盾ID格式：patient_id_type_timestamp）"
    )
    parser.add_argument(
        "--resolved-by",
        type=str,
        default="",
        help="处理人姓名（配合 --mark-resolved 使用）"
    )
    parser.add_argument(
        "--load-status",
        type=str,
        help="从 JSON 文件加载已有整改状态"
    )
    parser.add_argument(
        "--trend",
        type=str,
        nargs="+",
        help="趋势分析模式：指定多个 output/ 目录路径（逗号分隔），例如 --trend output_dir1 output_dir2 或 --trend dir1,dir2,dir3"
    )

    args = parser.parse_args()

    # 配置日志
    setup_logging(args.verbose)
    logger = logging.getLogger(__name__)

    # 验证参数
    if not validate_args(args):
        sys.exit(1)

    # 趋势分析模式
    if args.trend is not None:
        setup_logging(args.verbose)
        try:
            run_trend_analysis(args.trend, args.output)
        except Exception as e:
            logger.error(f"趋势分析失败: {e}", exc_info=True)
            sys.exit(1)
        return

    # 运行流程
    try:
        run_pipeline(args)
    except Exception as e:
        logger.error(f"执行失败: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()