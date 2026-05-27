import os
from pathlib import Path

from dotenv import load_dotenv

ROOT_DIR = Path(__file__).resolve().parent
load_dotenv(ROOT_DIR / ".env", override=True)

DATA_DIR = ROOT_DIR / "data"
REPORTS_DIR = DATA_DIR / "reports"

AI_BUILDER_TOKEN = (
    os.getenv("AI_BUILDER_TOKEN", "").strip()
    or os.getenv("AI_BUILDERS_API_KEY", "").strip()
)
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "").strip()

AI_BUILDERS_BASE = "https://space.ai-builders.com/backend"
AI_BUILDERS_V1 = f"{AI_BUILDERS_BASE}/v1"
DEEPSEEK_BASE = "https://api.deepseek.com/v1"

KEYWORDS_FILE = ROOT_DIR / "keywords.json"

AVAILABLE_MODELS = [
    {
        "id": "deepseek-direct",
        "label": "DeepSeek（自有 API · 默认）",
        "provider": "deepseek",
        "model": "deepseek-chat",
    },
    {
        "id": "deepseek",
        "label": "DeepSeek（AI Builders）",
        "provider": "ai_builders",
        "model": "deepseek",
    },
    {
        "id": "grok-4-fast",
        "label": "Grok 4 Fast",
        "provider": "ai_builders",
        "model": "grok-4-fast",
    },
    {
        "id": "supermind-agent-v1",
        "label": "Supermind Agent v1",
        "provider": "ai_builders",
        "model": "supermind-agent-v1",
    },
    {
        "id": "gemini-3-flash-preview",
        "label": "Gemini 3 Flash",
        "provider": "ai_builders",
        "model": "gemini-3-flash-preview",
    },
    {
        "id": "gemini-2.5-pro",
        "label": "Gemini 2.5 Pro",
        "provider": "ai_builders",
        "model": "gemini-2.5-pro",
    },
    {
        "id": "kimi-k2.5",
        "label": "Kimi K2.5",
        "provider": "ai_builders",
        "model": "kimi-k2.5",
    },
    {
        "id": "gpt-5",
        "label": "GPT-5",
        "provider": "ai_builders",
        "model": "gpt-5",
    },
]

DEFAULT_MODEL_ID = "deepseek-direct"

# Phase 2: auto scan every N days at 11:00 (Asia/Shanghai)
AUTO_SCAN_ENABLED = os.getenv("AUTO_SCAN_ENABLED", "true").lower() in (
    "1",
    "true",
    "yes",
)
AUTO_SCAN_INTERVAL_DAYS = int(os.getenv("AUTO_SCAN_INTERVAL_DAYS", "3"))
AUTO_SCAN_CRON_HOUR = int(os.getenv("AUTO_SCAN_CRON_HOUR", "11"))
AUTO_SCAN_CRON_MINUTE = int(os.getenv("AUTO_SCAN_CRON_MINUTE", "0"))
AUTO_SCAN_TIMEZONE = os.getenv("AUTO_SCAN_TIMEZONE", "Asia/Shanghai")
AUTO_SCAN_MODEL = os.getenv("AUTO_SCAN_MODEL", DEFAULT_MODEL_ID).strip()
AUTO_SCAN_EMAIL_TO = os.getenv("AUTO_SCAN_EMAIL_TO", "alfredfuch@163.com").strip()
AUTO_SCAN_MAX_RETRIES = int(os.getenv("AUTO_SCAN_MAX_RETRIES", "2"))
AUTO_SCAN_RETRY_DELAY_SEC = int(os.getenv("AUTO_SCAN_RETRY_DELAY_SEC", "90"))

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.163.com").strip()
SMTP_PORT = int(os.getenv("SMTP_PORT", "465"))
SMTP_USER = os.getenv("SMTP_USER", "").strip()
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "").strip()

DEFAULT_PORT = int(os.getenv("PORT", "17890"))
APP_BASE_URL = os.getenv(
    "APP_BASE_URL", f"http://127.0.0.1:{DEFAULT_PORT}"
).strip()

SCAN_DOC_FILE = ROOT_DIR / "行业及竞品扫描.md"


def load_scan_criteria() -> str:
    """Load scan rules from 行业及竞品扫描.md (restart required after edits)."""
    if SCAN_DOC_FILE.exists():
        return SCAN_DOC_FILE.read_text(encoding="utf-8").strip()
    return (
        "核心关注：AI垂类模型和agent的进展，尤其在内容文娱、心理/情感咨询、金融领域。"
    )


SCAN_CRITERIA = load_scan_criteria()
