# EMR-Temporal-Inconsistency-Detector

Intelligent Medical Record Temporal Inconsistency Detection System

## Project Overview

Integrates timestamps from order systems, billing systems, and electronic medical record archiving systems to automatically detect temporal inconsistencies such as "billing before order补写" (billing recorded before order creation) and "order timestamp earlier than admission timestamp", outputting an inconsistency list with raw data references and department remediation draft text (LLM-assisted phrasing).

## Core Modules

- **Data Adapter Layer**: CSV data adapter supporting reading and timestamp normalization of orders, billing, and medical record data
- **Temporal Chain Alignment Engine**: Aggregates orders, billing, and medical records by patient ID,排序 constructing temporal chains
- **Contradiction Detection Rule Engine**: 4 types of temporal inconsistency detection rules (billing before order, order before admission, medical record writing before order, execution before order)
- **LLM Remediation Text Generator**: Calls LLM API to generate department remediation draft text
- **CLI Interface**: Command-line tool supporting JSON/CSV/HTML multi-format export
- **HTML Visual Report**: Overview statistics, temporal chain visualization, inconsistency detail tables

## Tech Stack

- Python 3.10+
- pandas: Data processing
- python-dateutil: Date parsing
- plotly: Visualization
- jinja2: HTML templates
- pytest: Testing framework

## Installation

```bash
pip install -r requirements.txt
```

## Usage

### Quick Start

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Run with sample data
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/

# 3. View output reports
# - output/contradictions.json  # Inconsistency list (JSON)
# - output/contradictions.csv    # Inconsistency list (CSV)
# - output/contradictions.html   # HTML visualization report
```

### Demo Script

Run the complete demo with one command, generating sample reports to `demo_output/`:

```bash
python demo.py
```

> The demo script uses `--no-llm` to skip LLM calls and quickly demonstrate with simulated data.

### Command Line Mode

```bash
# Full mode: detect all inconsistencies and generate remediation text
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/

# Skip LLM remediation text generation (detection only)
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/ --no-llm

# Output statistics summary only
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --output output/ --summary

# Multi-format export
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --format json csv html --output output/

# Verbose logging mode
python -m src --orders data/orders_sim.csv --billing data/billing_sim.csv --emr data/emr_sim.csv --verbose
```

### Parameter Description

| Parameter | Description |
|-----------|-------------|
| `--orders` | Orders data CSV path |
| `--billing` | Billing data CSV path |
| `--emr` | Electronic medical record data CSV path |
| `--output` | Output directory path |
| `--no-llm` | Skip LLM remediation text generation |
| `--summary` | Output statistics summary only |
| `--format` | Output format (json, csv, html), multiple allowed |
| `--verbose` | Enable verbose logging |

### Output Files

- `contradictions.json`: Inconsistency list (JSON format)
- `contradictions.csv`: Inconsistency list (CSV format)
- `report.html`: HTML visualization report
- `timeline.svg`: Patient temporal chain diagram

## Inconsistency Types

| Type | Description | Severity |
|------|-------------|----------|
| BILLING_BEFORE_ORDER | Billing before order creation | CRITICAL |
| ORDER_BEFORE_ADMISSION | Order timestamp earlier than admission | CRITICAL |
| EMR_WRITE_BEFORE_ORDER | Medical record writing before order | WARNING |
| EXEC_BEFORE_ORDER | Execution time before order | WARNING |

## Environment Variables

The project supports configuring API keys via environment variables. It is recommended to use the `.env.example` file for configuration:

```bash
# 1. Copy the environment variable example file
cp .env.example .env

# 2. Edit .env and fill in your API Key
# ANTHROPIC_API_KEY=your_key_here

# 3. If using .env file, can be auto-loaded via python-dotenv (optional)
# Or manually set environment variable:
export ANTHROPIC_API_KEY=your_key_here
```

> **Note**: The `.env` file is already in `.gitignore` and will not be committed to GitHub.

## Directory Structure

```
emr-temporal-inconsistency-detector/
├── README.md
├── requirements.txt
├── .gitignore
├── buymeacoffee.png
├── data/                    # Sample data
│   ├── orders_sim.csv
│   ├── billing_sim.csv
│   ├── emr_sim.csv
│   └── ground_truth.json
├── src/
│   ├── adapters/           # Data adapter layer
│   ├── api/                # REST API service
│   ├── engine/             # Core engine
│   ├── llm/                # LLM generator
│   ├── cli/                # CLI interface
│   ├── reports/            # Report generation
│   └── visualization/       # Visualization
├── templates/              # HTML templates
└── tests/                 # Tests
```

## REST API

The project provides a REST API service for easy integration with other systems.

### Start API Service

```bash
# Install dependencies (includes Flask)
pip install -r requirements.txt

# Start service (default port 5000)
python -m src.api.server

# Custom port
python -m src.api.server --port 8080
```

### API Endpoints

#### GET /health

Health check endpoint.

```bash
curl http://localhost:5000/health
```

Response example:
```json
{
  "status": "ok",
  "service": "EMR-Temporal-Inconsistency-Detector-API",
  "version": "1.0.0"
}
```

#### POST /detect

Upload CSV data to detect inconsistencies.

```bash
curl -X POST http://localhost:5000/detect \
  -F "orders=@data/orders_sim.csv" \
  -F "billing=@data/billing_sim.csv" \
  -F "emr=@data/emr_sim.csv"
```

Response example:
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
  "message": "Detection complete, found 5 inconsistencies"
}
```

#### POST /remediation

Generate remediation text.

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
        "description": "Billing time earlier than order creation time"
      }
    ],
    "dept_names": {
      "P001": "Internal Medicine"
    }
  }'
```

### Python Client

Use `APIClient` for easy integration:

```python
from src.api.client import APIClient

client = APIClient(base_url="http://localhost:5000")

# Health check
health = client.health_check()

# Detect inconsistencies
contradictions, remediations, stats = client.detect_and_remediate(
    orders_path="data/orders_sim.csv",
    billing_path="data/billing_sim.csv",
    emr_path="data/emr_sim.csv"
)

print(f"Found {stats['total']} inconsistencies")
```

Or call step by step:

```python
# Detect inconsistencies only
detection_data = client.detect_contradictions(
    orders_path="data/orders_sim.csv",
    billing_path="data/billing_sim.csv",
    emr_path="data/emr_sim.csv"
)

# Generate remediation text
remediation_data = client.generate_remediation(
    contradictions=detection_data["contradictions"],
    dept_names={"P001": "Internal Medicine"}
)
```

## License

MIT License
