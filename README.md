# EMR-Temporal-Inconsistency-Detector

病历时间矛盾智能检测系统

## 项目简介

对接医嘱系统、计费系统、电子病历归档系统时间戳，自动检测「先计费后补写」「医嘱时间早于入院时间」等时间矛盾，输出带原始数据引用的矛盾清单和科室整改说明文草稿（LLM 辅助措辞）。

## 核心模块

- **数据适配层**：CSV 数据适配器，支持医嘱、计费、病历数据的读取与时间戳归一化
- **时间链对齐引擎**：按患者 ID 聚合医嘱、计费、病历记录，按时间排序构建时间链
- **矛盾检测规则引擎**：4 种时间矛盾检测规则（先计费后补写、医嘱时间早于入院、病历书写早于医嘱、执行时间早于医嘱）
- **LLM 整改说明文生成器**：调用 LLM API 生成科室整改说明文草稿
- **CLI 接口**：命令行工具，支持 JSON/CSV/HTML 多格式导出
- **HTML 可视化报告**：概览统计、时间链可视化、矛盾详情表格

## 技术栈

- Python 3.10+
- pandas：数据处理
- python-dateutil：时间解析
- plotly：可视化
- jinja2：HTML 模板
- pytest：测试框架

## 安装

```bash
pip install -r requirements.txt
```

## 使用方法

### 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 使用示例数据运行
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/

# 3. 查看输出报告
# - output/contradictions.json  # 矛盾清单（JSON）
# - output/contradictions.csv    # 矛盾清单（CSV）
# - output/contradictions.html   # HTML 可视化报告
```

### 演示脚本

一键运行完整演示，生成示例报告到 `demo_output/`：

```bash
python demo.py
```

> 演示脚本使用 `--no-llm` 参数，跳过 LLM 调用，使用模拟数据快速演示。

### 命令行模式

```bash
# 完整模式：检测所有矛盾并生成说明文
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/

# 跳过 LLM 说明文生成（仅检测）
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/ --no-llm

# 仅输出统计摘要
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/ --summary

# 多格式导出
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --format json csv html --output output/

# 详细日志模式
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --verbose
```

### 参数说明

| 参数 | 说明 |
|------|------|
| `--orders` | 医嘱数据 CSV 路径 |
| `--billing` | 计费数据 CSV 路径 |
| `--emr` | 电子病历数据 CSV 路径 |
| `--output` | 输出目录路径 |
| `--no-llm` | 跳过 LLM 整改说明文生成 |
| `--summary` | 仅输出统计摘要 |
| `--format` | 输出格式（json, csv, html），可多选 |
| `--verbose` | 输出详细日志 |

### 输出文件

- `contradictions.json`：矛盾清单（JSON 格式）
- `contradictions.csv`：矛盾清单（CSV 格式）
- `report.html`：HTML 可视化报告
- `timeline.svg`：患者时间链图

## 矛盾类型

| 类型 | 说明 | 严重程度 |
|------|------|----------|
| BILLING_BEFORE_ORDER | 先计费后补写 | CRITICAL |
| ORDER_BEFORE_ADMISSION | 医嘱时间早于入院 | CRITICAL |
| EMR_WRITE_BEFORE_ORDER | 病历书写早于医嘱 | WARNING |
| EXEC_BEFORE_ORDER | 执行时间早于医嘱 | WARNING |

## 环境变量

项目支持通过环境变量配置 API 密钥。建议使用 `.env.example` 文件配置：

```bash
# 1. 复制环境变量示例文件
cp .env.example .env

# 2. 编辑 .env，填入您的 API Key
# ANTHROPIC_API_KEY=your_key_here

# 3. 如使用 .env 文件，可通过 python-dotenv 自动加载（可选）
# 或手动设置环境变量：
export ANTHROPIC_API_KEY=your_key_here
```

> **注意**：`.env` 文件已加入 `.gitignore`，不会提交到 GitHub。

## 目录结构

```
emr-temporal-inconsistency-detector/
├── README.md
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
├── data/                    # 示例数据
│   ├── orders_sim.csv
│   ├── billing_sim.csv
│   ├── emr_sim.csv
│   └── ground_truth.json
├── src/
│   ├── adapters/           # 数据适配层
│   ├── api/                # REST API 服务
│   ├── engine/             # 核心引擎
│   ├── llm/                # LLM 生成器
│   ├── cli/                # CLI 接口
│   ├── reports/            # 报告生成
│   └── visualization/       # 可视化
├── templates/              # HTML 模板
└── tests/                 # 测试
```

## REST API

项目提供 REST API 服务，方便与其他系统集成。

### 启动 API 服务

```bash
# 安装依赖（包含 Flask）
pip install -r requirements.txt

# 启动服务（默认端口 5000）
python -m src.api.server

# 自定义端口
python -m src.api.server --port 8080
```

### API 端点

#### GET /health

健康检查接口。

```bash
curl http://localhost:5000/health
```

响应示例：
```json
{
  "status": "ok",
  "service": "EMR-Temporal-Inconsistency-Detector-API",
  "version": "1.0.0"
}
```

#### POST /detect

上传 CSV 数据，检测矛盾。

```bash
curl -X POST http://localhost:5000/detect \
  -F "orders=@data/orders_sim.csv" \
  -F "billing=@data/billing_sim.csv" \
  -F "emr=@data/emr_sim.csv"
```

响应示例：
```json
{
  "success": true,
  "data": {
    "contradictions": [...],
    "statistics": {
      "total": 5,
      "by_type": {...},
      "by_severity": {...},
      "by_patient": {...}
    }
  },
  "message": "检测完成，发现 5 个矛盾"
}
```

#### POST /remediation

生成整改说明文。

```bash
curl -X POST http://localhost:5000/remediation \
  -H "Content-Type: application/json" \
  -d '{
    "contradictions": [
      {
        "patient_id": "P001",
        "contradiction_type": "BILLING_BEFORE_ORDER",
        "timestamp_a": "2024-01-01T08:00:00",
        "timestamp_b": "2024-01-01T10:00:00",
        "severity": "CRITICAL",
        "description": "计费时间早于医嘱开具时间"
      }
    ],
    "dept_names": {
      "P001": "内科"
    }
  }'
```

### Python 客户端

使用 `APIClient` 方便集成：

```python
from src.api.client import APIClient

client = APIClient(base_url="http://localhost:5000")

# 健康检查
health = client.health_check()

# 检测矛盾
contradictions, remediations, stats = client.detect_and_remediate(
    orders_path="data/orders_sim.csv",
    billing_path="data/billing_sim.csv",
    emr_path="data/emr_sim.csv"
)

print(f"发现矛盾: {stats['total']} 个")
```

或分步调用：

```python
# 仅检测矛盾
detection_data = client.detect_contradictions(
    orders_path="data/orders_sim.csv",
    billing_path="data/billing_sim.csv",
    emr_path="data/emr_sim.csv"
)

# 生成整改说明文
remediation_data = client.generate_remediation(
    contradictions=detection_data["contradictions"],
    dept_names={"P001": "内科"}
)
```

## License

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |