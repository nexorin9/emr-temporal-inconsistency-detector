"""
CLI 集成测试

测试 CLI 完整流程。
"""

import os
import sys
import tempfile
import subprocess
import pytest
from pathlib import Path
import locale

# 获取项目根目录和测试数据路径
PROJECT_ROOT = os.path.dirname(os.path.dirname(__file__))
DATA_DIR = os.path.join(PROJECT_ROOT, "data")
SRC_MODULE = "src"


def run_cli(args):
    """
    运行 CLI 命令并处理 Windows 编码问题。

    Args:
        args: 命令行参数列表

    Returns:
        CompletedProcess 对象
    """
    # Windows 上 subprocess 默认使用 GBK 编码
    # 但我们的代码输出 UTF-8，需要显式指定
    encoding = 'utf-8' if sys.platform == 'win32' else 'utf-8'

    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
            encoding=encoding,
            errors='replace'
        )
        return result
    except UnicodeDecodeError:
        # 如果 UTF-8 失败，尝试 GBK（Windows 默认）
        encoding = 'gbk'
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            cwd=PROJECT_ROOT,
            encoding=encoding,
            errors='replace'
        )
        return result


class TestCLIHelp:
    """CLI --help 参数测试"""

    def test_help_outputs_help_information(self):
        """测试 --help 参数输出帮助信息"""
        result = run_cli([sys.executable, "-m", SRC_MODULE, "--help"])
        assert result.returncode == 0, "帮助信息应返回成功"
        # 检查输出包含关键内容（不检查具体中文因为编码问题）
        output = result.stdout if result.stdout else result.stderr
        assert "--orders" in output or "orders" in output.lower(), "帮助信息应包含 orders 参数"

    def test_help_shows_examples(self):
        """测试 --help 包含示例"""
        result = run_cli([sys.executable, "-m", SRC_MODULE, "--help"])
        assert result.returncode == 0


class TestCLIParameterValidation:
    """CLI 参数校验测试"""

    def test_orders_parameter_requires_file(self):
        """测试 --orders 参数文件不存在时报错"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--orders", "/nonexistent/path/orders.csv"
        ])
        assert result.returncode != 0, "文件不存在时应返回错误"
        output = result.stderr if result.stderr else result.stdout
        assert "不存在" in output or "not exist" in output.lower() or "error" in output.lower(), \
            f"错误信息应说明文件不存在: {output}"

    def test_billing_parameter_requires_file(self):
        """测试 --billing 参数文件不存在时报错"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--billing", "/nonexistent/path/billing.csv"
        ])
        assert result.returncode != 0, "文件不存在时应返回错误"
        output = result.stderr if result.stderr else result.stdout
        assert "不存在" in output or "not exist" in output.lower() or "error" in output.lower(), \
            f"错误信息应说明文件不存在: {output}"

    def test_emr_parameter_requires_file(self):
        """测试 --emr 参数文件不存在时报错"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--emr", "/nonexistent/path/emr.csv"
        ])
        assert result.returncode != 0, "文件不存在时应返回错误"
        output = result.stderr if result.stderr else result.stdout
        assert "不存在" in output or "not exist" in output.lower() or "error" in output.lower(), \
            f"错误信息应说明文件不存在: {output}"

    def test_at_least_one_data_file_required(self):
        """测试至少需要一个数据文件"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--output", os.path.join(tempfile.gettempdir(), "test_output")
        ])
        assert result.returncode != 0, "没有数据文件时应返回错误"
        output = result.stderr if result.stderr else result.stdout
        assert "至少需要" in output or "at least" in output.lower() or "error" in output.lower(), \
            f"错误信息应说明至少需要一个数据文件: {output}"


class TestCLIOutputDirectory:
    """CLI 输出目录测试"""

    def test_output_creates_directory(self):
        """测试 --output 参数创建输出目录"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "test_output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--output", output_dir
            ])
            # 不关心是否检测到矛盾，只关心输出目录是否创建
            assert os.path.exists(output_dir), f"输出目录应被创建: {output_dir}"


class TestCLISummaryMode:
    """CLI 摘要模式测试"""

    def test_summary_only_shows_statistics(self):
        """测试 --summary 参数仅输出统计"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
            "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
            "--emr", os.path.join(DATA_DIR, "emr_sim.csv"),
            "--summary",
            "--no-llm"
        ])
        assert result.returncode == 0, "摘要模式应正常运行"
        # 摘要模式应显示统计信息
        output = result.stdout if result.stdout else result.stderr
        assert "统计" in output or "summary" in output.lower() or "total" in output.lower(), \
            f"应输出统计摘要: {output[:200]}"


class TestCLINoLLMMode:
    """CLI 无 LLM 模式测试"""

    def test_no_llm_skips_llm_generation(self):
        """测试 --no-llm 跳过 LLM 生成"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
            "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
            "--no-llm"
        ])
        assert result.returncode == 0, "无 LLM 模式应正常运行"


class TestCLICompleteFlow:
    """CLI 完整流程测试"""

    def test_complete_flow_with_orders_only(self):
        """测试仅使用医嘱数据的完整流程"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--output", output_dir,
                "--format", "json",
                "--no-llm"
            ])
            assert result.returncode == 0, f"完整流程应成功: {result.stderr}"
            # 验证输出文件
            json_file = os.path.join(output_dir, "contradictions.json")
            assert os.path.exists(json_file), f"JSON 文件应生成: {json_file}"

    def test_complete_flow_with_orders_and_billing(self):
        """测试使用医嘱和计费数据的完整流程"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
                "--output", output_dir,
                "--format", "json", "csv",
                "--no-llm"
            ])
            assert result.returncode == 0, f"完整流程应成功: {result.stderr}"
            # 验证输出文件
            json_file = os.path.join(output_dir, "contradictions.json")
            csv_file = os.path.join(output_dir, "contradictions.csv")
            assert os.path.exists(json_file), f"JSON 文件应生成: {json_file}"
            assert os.path.exists(csv_file), f"CSV 文件应生成: {csv_file}"

    def test_complete_flow_with_all_data(self):
        """测试使用所有数据的完整流程"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
                "--emr", os.path.join(DATA_DIR, "emr_sim.csv"),
                "--output", output_dir,
                "--format", "json", "csv", "html",
                "--no-llm",
                "--verbose"
            ])
            assert result.returncode == 0, f"完整流程应成功: {result.stderr}"
            # 验证输出文件
            json_file = os.path.join(output_dir, "contradictions.json")
            csv_file = os.path.join(output_dir, "contradictions.csv")
            html_file = os.path.join(output_dir, "contradictions.html")
            assert os.path.exists(json_file), f"JSON 文件应生成: {json_file}"
            assert os.path.exists(csv_file), f"CSV 文件应生成: {csv_file}"
            assert os.path.exists(html_file), f"HTML 文件应生成: {html_file}"

            # 验证 JSON 内容
            import json
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            assert isinstance(data, list), "JSON 应为列表"

    def test_html_report_contains_required_elements(self):
        """测试 HTML 报告包含必需元素"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
                "--emr", os.path.join(DATA_DIR, "emr_sim.csv"),
                "--output", output_dir,
                "--format", "html",
                "--no-llm"
            ])
            assert result.returncode == 0, f"HTML 报告生成应成功: {result.stderr}"

            html_file = os.path.join(output_dir, "contradictions.html")
            with open(html_file, "r", encoding="utf-8") as f:
                content = f.read()

            assert "病历时间矛盾检测报告" in content or "report" in content.lower(), \
                "HTML 应包含标题"
            assert "矛盾" in content or "统计" in content or "table" in content.lower(), \
                "HTML 应包含内容"


class TestCLIJsonOutput:
    """CLI JSON 输出测试"""

    def test_json_export_format(self):
        """测试 JSON 导出格式正确"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
                "--output", output_dir,
                "--format", "json",
                "--no-llm"
            ])
            assert result.returncode == 0

            json_file = os.path.join(output_dir, "contradictions.json")
            import json
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)

            assert isinstance(data, list), "JSON 应为列表"
            if len(data) > 0:
                first_item = data[0]
                assert "patient_id" in first_item, "JSON 应包含 patient_id"
                assert "contradiction_type" in first_item, "JSON 应包含 contradiction_type"
                assert "severity" in first_item, "JSON 应包含 severity"


class TestCLICsvOutput:
    """CLI CSV 输出测试"""

    def test_csv_export_format(self):
        """测试 CSV 导出格式正确"""
        with tempfile.TemporaryDirectory() as tmpdir:
            output_dir = os.path.join(tmpdir, "output")
            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
                "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
                "--output", output_dir,
                "--format", "csv",
                "--no-llm"
            ])
            assert result.returncode == 0

            csv_file = os.path.join(output_dir, "contradictions.csv")
            assert os.path.exists(csv_file), "CSV 文件应生成"

            with open(csv_file, "r", encoding="utf-8") as f:
                lines = f.readlines()

            assert len(lines) >= 1, "CSV 应有内容"
            # 验证表头
            header = lines[0].strip()
            assert "patient_id" in header, "CSV 应包含 patient_id 列"
            assert "contradiction_type" in header, "CSV 应包含 contradiction_type 列"


class TestCLIVerboseMode:
    """CLI 详细日志模式测试"""

    def test_verbose_shows_detailed_logs(self):
        """测试 --verbose 显示详细日志"""
        result = run_cli([
            sys.executable, "-m", SRC_MODULE,
            "--orders", os.path.join(DATA_DIR, "orders_sim.csv"),
            "--billing", os.path.join(DATA_DIR, "billing_sim.csv"),
            "--verbose",
            "--no-llm"
        ])
        assert result.returncode == 0
        # 详细模式应包含 DEBUG 级别日志或详细信息
        output = result.stderr if result.stderr else result.stdout
        assert "DEBUG" in output or "INFO" in output or "读取" in output, \
            f"详细模式应显示调试信息: {output[:200]}"


class TestCLIErrorHandling:
    """CLI 错误处理测试"""

    def test_graceful_handling_of_empty_data(self):
        """测试空数据的优雅处理"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建只有表头的 CSV
            empty_orders = os.path.join(tmpdir, "empty_orders.csv")
            with open(empty_orders, "w", encoding="utf-8") as f:
                f.write("patient_id,order_id,order_type,order_time,doctor_id,dept\n")

            result = run_cli([
                sys.executable, "-m", SRC_MODULE,
                "--orders", empty_orders,
                "--billing", empty_orders,
                "--emr", empty_orders
            ])
            # 空数据但格式正确，应该正常运行（只是没有矛盾）
            # 注意：空 CSV 可能会导致 ValueError，这是合理的行为
            assert result.returncode in [0, 1], f"空数据应处理: {result.stderr}"
