#!/usr/bin/env python3
"""
一键演示脚本
自动运行病历时间矛盾检测，生成示例报告到 demo_output/
"""

import subprocess
import sys
import os
import shutil
from pathlib import Path

PROJECT_ROOT = Path(__file__).parent
DEMO_OUTPUT = PROJECT_ROOT / "demo_output"
DATA_DIR = PROJECT_ROOT / "data"


def cleanup():
    """清理旧的演示输出"""
    if DEMO_OUTPUT.exists():
        shutil.rmtree(DEMO_OUTPUT)
    DEMO_OUTPUT.mkdir(parents=True, exist_ok=True)


def run_demo():
    """运行演示命令"""
    orders = DATA_DIR / "orders_sim.csv"
    billing = DATA_DIR / "billing_sim.csv"
    emr = DATA_DIR / "emr_sim.csv"

    if not orders.exists() or not billing.exists() or not emr.exists():
        print(f"错误：示例数据文件不存在，请先运行模拟数据生成器")
        sys.exit(1)

    cmd = [
        sys.executable,
        "-m",
        "src",
        "--orders",
        str(orders),
        "--billing",
        str(billing),
        "--emr",
        str(emr),
        "--output",
        str(DEMO_OUTPUT),
        "--no-llm",
    ]

    print("=" * 60)
    print("EMR 时间矛盾检测演示")
    print("=" * 60)
    print(f"命令：{' '.join(cmd)}")
    print()

    result = subprocess.run(cmd, cwd=PROJECT_ROOT)

    if result.returncode != 0:
        print(f"演示运行失败，返回码：{result.returncode}")
        sys.exit(result.returncode)

    print()
    print("=" * 60)
    print("演示完成！输出文件：")
    print("=" * 60)

    for f in sorted(DEMO_OUTPUT.rglob("*")):
        if f.is_file():
            size = f.stat().st_size
            print(f"  {f.relative_to(PROJECT_ROOT)} ({size:,} bytes)")

    print()
    print(f"HTML 报告：{DEMO_OUTPUT / 'contradictions.html'}")
    print(f"矛盾清单：{DEMO_OUTPUT / 'contradictions.json'}")
    print(f"CSV 导出：{DEMO_OUTPUT / 'contradictions.csv'}")


if __name__ == "__main__":
    cleanup()
    run_demo()
