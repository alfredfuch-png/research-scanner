import json
import re
from typing import Any

import httpx

from config import (
    AI_BUILDER_TOKEN,
    AI_BUILDERS_V1,
    AVAILABLE_MODELS,
    DEEPSEEK_API_KEY,
    DEEPSEEK_BASE,
)


def get_model_config(model_id: str) -> dict:
    for m in AVAILABLE_MODELS:
        if m["id"] == model_id:
            return m
    return AVAILABLE_MODELS[0]


async def chat_completion(
    model_id: str,
    messages: list[dict[str, str]],
    *,
    temperature: float = 0.3,
    max_tokens: int = 4096,
) -> str:
    cfg = get_model_config(model_id)
    payload = {
        "model": cfg["model"],
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    if cfg["provider"] == "deepseek":
        if not DEEPSEEK_API_KEY:
            raise ValueError("未配置 DEEPSEEK_API_KEY")
        url = f"{DEEPSEEK_BASE}/chat/completions"
        headers = {
            "Authorization": f"Bearer {DEEPSEEK_API_KEY}",
            "Content-Type": "application/json",
        }
    else:
        if not AI_BUILDER_TOKEN:
            raise ValueError("未配置 AI_BUILDER_TOKEN")
        url = f"{AI_BUILDERS_V1}/chat/completions"
        headers = {
            "Authorization": f"Bearer {AI_BUILDER_TOKEN}",
            "Content-Type": "application/json",
        }

    async with httpx.AsyncClient(timeout=180.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        data = resp.json()

    content = data["choices"][0]["message"]["content"]
    if not content:
        raise ValueError("模型返回空内容")
    return content


def extract_json(text: str) -> Any:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise
