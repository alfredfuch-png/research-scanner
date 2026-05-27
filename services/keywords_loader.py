import json
import logging
from pathlib import Path

from config import KEYWORDS_FILE

logger = logging.getLogger(__name__)

_DEFAULT_KEYWORDS = [
    "AI vertical model agent finance 2025",
    "AI content creation entertainment agent latest",
    "AI mental health emotional counseling agent",
    "AI video image generation model news",
    "垂类大模型 agent 金融 进展",
    "AI agent 内容创作 文娱 视频",
    "心理咨询 情感 AI agent 大模型",
    "multimodal AI agent fintech vertical",
]


def load_base_keywords() -> list[str]:
    path = KEYWORDS_FILE
    if not path.exists():
        logger.warning("keywords.json 不存在，使用内置默认关键词")
        return list(_DEFAULT_KEYWORDS)
    try:
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
        keywords = data.get("base_keywords") or data.get("keywords") or []
        keywords = [str(k).strip() for k in keywords if str(k).strip()]
        if keywords:
            return keywords
    except Exception as exc:
        logger.warning("读取 keywords.json 失败: %s，使用默认关键词", exc)
    return list(_DEFAULT_KEYWORDS)
