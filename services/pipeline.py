import json
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from config import SCAN_CRITERIA

from services.llm import chat_completion, extract_json
from services.search import build_keyword_list, flatten_search_results, tavily_search


def _search_context(raw_items: list[dict], limit: int = 40) -> str:
    chunks = []
    for i, item in enumerate(raw_items[:limit], 1):
        chunks.append(
            f"[{i}] title: {item.get('title', '')}\n"
            f"url: {item.get('url', '')}\n"
            f"keyword: {item.get('source_keyword', '')}\n"
            f"snippet: {(item.get('content') or '')[:500]}"
        )
    return "\n\n".join(chunks)


PHASE1_PROMPT = """你是行业及竞品扫描助手。根据以下搜索结果，完成「第一部分：信息扫描」。

硬性规则（必须遵守）：
1. 只能使用下方搜索结果中的条目，通过 source_index 引用（对应 [N] 编号）。
2. 禁止编造新闻、禁止虚构 URL、禁止使用 example.com 或任何占位链接。
3. 不要输出 title 和 url 字段，系统会从搜索结果自动填充。
4. 优先过去约3天内的信息；无法确认日期的，在 summary 末尾注明「日期未验证」。
5. 选出 5-10 条，优先 Relevant，其余标 Others；去重同一事件。

筛选标准：
{criteria}

搜索结果：
{context}

输出 JSON 格式：
{{
  "articles": [
    {{
      "id": "a1",
      "source_index": 1,
      "summary": "2-4句摘要，基于该条 snippet",
      "category": "Relevant",
      "language": "zh"
    }}
  ]
}}

category 只能是 "Relevant" 或 "Others"。language 为 zh、en 或 mixed。source_index 必须是正整数且存在于搜索结果中。"""


PHASE2_PROMPT = """你是行业及竞品扫描助手。根据已筛选文章，完成「第二部分：深入分析报告」。

要求：
1. 产出 3-5 条深入分析。
2. 每条含：重要程度（高/中/低）、分析（3-5句话）、解释（为何该重要程度）。
3. 可含对未来发展的简要构想。
4. 中英文均可；只输出合法 JSON，不要 markdown 代码块。

筛选标准：
{criteria}

已筛选文章（JSON）：
{articles_json}

输出 JSON 格式：
{{
  "analyses": [
    {{
      "id": "an1",
      "importance": "高",
      "analysis": "3-5句话的分析",
      "explanation": "重要程度理由",
      "related_article_ids": ["a1", "a2"]
    }}
  ]
}}

importance 只能是 高、中、低。"""

_FAKE_URL_MARKERS = (
    "example.com",
    "example.org",
    "placeholder",
    "localhost",
    "127.0.0.1",
)


def _normalize_url(url: str) -> str:
    return (url or "").strip().rstrip("/").lower()


def _is_fake_url(url: str) -> bool:
    u = _normalize_url(url)
    return not u or any(m in u for m in _FAKE_URL_MARKERS)


def _ground_articles(articles: list[dict], raw_items: list[dict]) -> list[dict]:
    """Map LLM picks to real Tavily rows; drop hallucinated links."""
    url_map = {_normalize_url(item["url"]): item for item in raw_items if item.get("url")}
    grounded: list[dict] = []
    used_urls: set[str] = set()

    for i, art in enumerate(articles):
        source = None
        idx = art.get("source_index")
        if isinstance(idx, (int, float)) and 1 <= int(idx) <= len(raw_items):
            source = raw_items[int(idx) - 1]
        elif art.get("url"):
            source = url_map.get(_normalize_url(art["url"]))

        if not source or _is_fake_url(source.get("url", "")):
            continue

        url_key = _normalize_url(source["url"])
        if url_key in used_urls:
            continue
        used_urls.add(url_key)

        snippet = (source.get("content") or "")[:500]
        summary = (art.get("summary") or "").strip() or snippet[:400]
        grounded.append(
            {
                "id": art.get("id") or f"a{len(grounded) + 1}",
                "title": source.get("title") or art.get("title") or "（无标题）",
                "url": source["url"],
                "summary": summary,
                "category": art.get("category")
                if art.get("category") in ("Relevant", "Others")
                else "Others",
                "source_keyword": source.get("source_keyword") or art.get("source_keyword", ""),
                "language": art.get("language") or "mixed",
                "source_index": int(idx) if idx else None,
            }
        )

    return grounded


def _fallback_articles(raw_items: list[dict], limit: int = 8) -> list[dict]:
    """If LLM grounding fails, return top search hits as Others pending review."""
    articles = []
    for i, item in enumerate(raw_items[:limit], 1):
        articles.append(
            {
                "id": f"a{i}",
                "title": item.get("title") or "（无标题）",
                "url": item.get("url", ""),
                "summary": (item.get("content") or "")[:400] + "（日期未验证）",
                "category": "Others",
                "source_keyword": item.get("source_keyword", ""),
                "language": "mixed",
                "source_index": i,
            }
        )
    return articles


async def run_phase1(
    model_id: str,
    raw_items: list[dict],
) -> dict[str, Any]:
    prompt = PHASE1_PROMPT.format(
        criteria=SCAN_CRITERIA,
        context=_search_context(raw_items),
    )
    content = await chat_completion(
        model_id,
        [
            {
                "role": "system",
                "content": "你只输出 JSON。严禁编造 URL 或使用 example.com。只能通过 source_index 引用搜索结果。",
            },
            {"role": "user", "content": prompt},
        ],
        temperature=0.2,
        max_tokens=4096,
    )
    data = extract_json(content)
    articles = _ground_articles(data.get("articles", []), raw_items)
    if len(articles) < 3:
        articles = _fallback_articles(raw_items)
    return {"articles": articles}


async def run_phase2(
    model_id: str,
    phase1: dict[str, Any],
) -> dict[str, Any]:
    prompt = PHASE2_PROMPT.format(
        criteria=SCAN_CRITERIA,
        articles_json=json.dumps(phase1, ensure_ascii=False, indent=2),
    )
    content = await chat_completion(
        model_id,
        [
            {"role": "system", "content": "你只输出 JSON，严格遵守 schema。"},
            {"role": "user", "content": prompt},
        ],
        temperature=0.3,
        max_tokens=4096,
    )
    data = extract_json(content)
    analyses = data.get("analyses", [])
    for i, item in enumerate(analyses):
        if not item.get("id"):
            item["id"] = f"an{i + 1}"
    return {"analyses": analyses}


async def run_full_scan(
    *,
    model_id: str,
    extra_keywords: list[str] | None = None,
    competitors: list[str] | None = None,
    on_progress: Any = None,
) -> dict[str, Any]:
    report_id = str(uuid4())
    keywords = build_keyword_list(extra_keywords, competitors)

    async def progress(step: str, message: str, payload: dict | None = None) -> None:
        if on_progress:
            await on_progress(step, message, payload)

    await progress("searching", "正在搜索中英文信息源…", {"keywords": keywords})
    search_response = await tavily_search(keywords)
    raw_items = flatten_search_results(search_response)

    if not raw_items:
        errors = search_response.get("errors") or []
        detail = (
            "; ".join(f"{e.get('keyword')}: {e.get('error')}" for e in errors)
            if errors
            else "搜索 API 未返回可解析的结果"
        )
        raise ValueError(f"搜索无结果（{detail}）")

    await progress(
        "curating",
        f"已收集 {len(raw_items)} 条原始结果，正在筛选 5-10 篇文章…",
        {"raw_count": len(raw_items)},
    )
    phase1 = await run_phase1(model_id, raw_items)

    await progress(
        "phase1_done",
        f"信息扫描完成，共 {len(phase1.get('articles', []))} 条",
        {"phase1": phase1},
    )

    await progress("analyzing", "正在生成深入分析报告…")
    phase2 = await run_phase2(model_id, phase1)

    report = {
        "id": report_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": model_id,
        "extra_keywords": extra_keywords or [],
        "competitors": competitors or [],
        "phase1": phase1,
        "phase2": phase2,
        "meta": {
            "status": "completed",
            "search_keywords_used": keywords,
            "raw_result_count": len(raw_items),
            "combined_answer": search_response.get("combined_answer"),
            "search_errors": search_response.get("errors"),
        },
    }

    await progress("done", "扫描完成", {"report": report})
    return report
