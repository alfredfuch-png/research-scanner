import httpx

from config import AI_BUILDER_TOKEN, AI_BUILDERS_V1
from services.keywords_loader import load_base_keywords


def build_keyword_list(
    extra_keywords: list[str] | None = None,
    competitors: list[str] | None = None,
) -> list[str]:
    keywords: list[str] = list(load_base_keywords())
    seen: set[str] = set()

    def add(k: str) -> None:
        k = k.strip()
        if k and k.lower() not in seen:
            seen.add(k.lower())
            keywords.append(k)

    for k in keywords:
        seen.add(k.lower())

    for item in extra_keywords or []:
        add(item)
    for item in competitors or []:
        add(f"{item} AI agent product news")
        add(f"{item} 大模型 产品 动态")

    return keywords[:24]


async def tavily_search(keywords: list[str], max_results: int = 5) -> dict:
    if not AI_BUILDER_TOKEN:
        raise ValueError("未配置 AI_BUILDER_TOKEN")

    payload = {"keywords": keywords, "max_results": max_results}
    headers = {
        "Authorization": f"Bearer {AI_BUILDER_TOKEN}",
        "Content-Type": "application/json",
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        resp = await client.post(
            f"{AI_BUILDERS_V1}/search/",
            headers=headers,
            json=payload,
        )
        resp.raise_for_status()
        return resp.json()


def _query_results(query: dict) -> list[dict]:
    """Support both legacy (results on query) and current API (results in response)."""
    direct = query.get("results")
    if direct:
        return direct
    response = query.get("response")
    if isinstance(response, dict):
        return response.get("results") or []
    return []


def flatten_search_results(search_response: dict) -> list[dict]:
    items: list[dict] = []
    seen_urls: set[str] = set()

    for query in search_response.get("queries", []):
        keyword = query.get("keyword", "")
        for result in _query_results(query):
            url = (result.get("url") or "").strip()
            if not url or url in seen_urls:
                continue
            seen_urls.add(url)
            items.append(
                {
                    "title": result.get("title") or "",
                    "url": url,
                    "content": result.get("content") or result.get("raw_content") or "",
                    "score": result.get("score"),
                    "source_keyword": keyword,
                }
            )

    items.sort(key=lambda x: (x.get("score") or 0), reverse=True)
    return items
