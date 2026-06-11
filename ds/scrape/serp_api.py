import json
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from config.settings import SERP_API_ENDPOINT, SERP_API_KEY, SERP_ENGINE


def get_urls(query: str, num_results: int = 10) -> list[str]:
    """
    Query SerpAPI and return organic result URLs.

    Uses `SERP_API_ENDPOINT` (default: `https://serpapi.com/search`)
    and passes `engine=google` (default: `SERP_ENGINE`).
    """
    if not SERP_API_KEY:
        raise RuntimeError(
            "SERP_API_KEY is missing. Add it to your .env and restart."
        )

    safe_num = max(1, min(int(num_results), 20))  # keep within typical SerpAPI caps

    params = {
        "engine": SERP_ENGINE,
        "q": query,
        "api_key": SERP_API_KEY,
        "num": safe_num,
    }

    url = f"{SERP_API_ENDPOINT}?{urlencode(params)}"
    req = Request(url, headers={"Accept": "application/json", "User-Agent": "Marketing-Agent"})

    try:
        with urlopen(req, timeout=60) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except Exception as e:
        raise RuntimeError(f"SerpAPI request failed: {e}") from e

    data = json.loads(raw)
    if isinstance(data, dict) and data.get("error"):
        raise RuntimeError(f"SerpAPI error: {data.get('error')}")

    organic: list[dict] = []
    if isinstance(data, dict):
        organic = data.get("organic_results") or data.get("results") or []

    urls: list[str] = []
    seen: set[str] = set()
    for item in organic:
        link = None
        if isinstance(item, dict):
            link = item.get("link") or item.get("url")

        if not link or link in seen:
            continue

        seen.add(link)
        urls.append(link)
        if len(urls) >= safe_num:
            break

    return urls
