# ── Dataset Configuration ──────────────────────
# Change this one line to switch datasets
DATASET = "datasets/Windows_2k_log_structured.csv"
DATASET_NAME = "Windows 2k Logs"

import os
from dotenv import load_dotenv

load_dotenv()

# Anthropic API
ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")



# Paths
DATA_DIR = os.path.join(os.path.dirname(__file__), "data")
SRC_DIR = os.path.join(os.path.dirname(__file__), "src")
OUTPUTS_DIR = os.path.join(os.path.dirname(__file__), "outputs")

# Log generation settings
NUM_LOG_ENTRIES = 1000
ANOMALY_RATE = 0.05  # 5% of entries will be anomalous

# Great Expectations settings
GE_DATA_CONTEXT_ROOT = os.path.join(os.path.dirname(__file__), "great_expectations")

# Reporting settings
REPORT_FILENAME = "log_quality_report.html"
