"""P3 核心模块 1：多厂商合规联网搜索提供层（Search Hub）

内置 4 大主流合规联网搜索接口（选厂商填 API Key 即用，零反爬风险）：
1. bocha        ：博查 Bocha AI 中文搜索（强烈推荐国内抖音/小红书/电商趋势中文检索）
2. tavily       ：Tavily AI Search（专为 AI Agent 设计的结构化检索，国内与跨境通用）
3. serper       ：Serper Google Search（高精度 Google 公开索引）
4. customSearch ：自定义 SearXNG / 自建搜索代理 JSON 接口
"""

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.entities import SearchProviderConfig
from app.providers.llmProvider import maskApiKey


SEARCH_PROVIDER_PRESETS: list[dict] = [
    {
        "providerId": "bocha",
        "displayName": "博查 Bocha AI 搜索（中文电商推荐）",
        "region": "国内主流",
        "defaultBaseUrl": "https://api.bochaai.com/v1/web-search",
        "requiresApiKey": True,
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "中文全网资讯、公开榜单与测评种草检索准确度高，在博查开放平台创建 API Key 即用。",
    },
    {
        "providerId": "tavily",
        "displayName": "Tavily AI Search（Agent 专用检索）",
        "region": "国际通用",
        "defaultBaseUrl": "https://api.tavily.com/search",
        "requiresApiKey": True,
        "keyPlaceholder": "tvly-xxxxxxxxxxxxxxxx",
        "docHint": "每月提供免费调用额度，天然返回干净网页摘要，适合国内与跨境 TikTok 选品。",
    },
    {
        "providerId": "serper",
        "displayName": "Serper.dev（Google 搜索接口）",
        "region": "国际通用",
        "defaultBaseUrl": "https://google.serper.dev/search",
        "requiresApiKey": True,
        "keyPlaceholder": "xxxxxxxxxxxxxxxxxxxxxxxx",
        "docHint": "毫秒级返回 Google 公开搜索结果，适合跨境热品与海外社媒趋势调研。",
    },
    {
        "providerId": "customSearch",
        "displayName": "自定义 SearXNG / 自建聚合搜索",
        "region": "自托管",
        "defaultBaseUrl": "http://127.0.0.1:8080/search",
        "requiresApiKey": False,
        "keyPlaceholder": "可选鉴权 Token（自建 SearXNG 可留空）",
        "docHint": "兼容 SearXNG `?q=...&format=json` 或返回 `{results: [{title, url, snippet}]}` 的自建服务。",
    },
]

SEARCH_PRESET_MAP = {p["providerId"]: p for p in SEARCH_PROVIDER_PRESETS}


def listSearchProviders(db: Session) -> dict:
    """返回全部联网搜索厂商状态（密钥严格脱敏）"""
    rows = {r.providerId: r for r in db.scalars(select(SearchProviderConfig)).all()}
    activeRow = next(
        (
            r
            for r in rows.values()
            if r.isActive == 1
            and r.providerId in SEARCH_PRESET_MAP
            and (not SEARCH_PRESET_MAP[r.providerId]["requiresApiKey"] or bool(r.apiKey.strip()))
        ),
        None,
    )

    items: list[dict] = []
    for preset in SEARCH_PROVIDER_PRESETS:
        pid = preset["providerId"]
        row = rows.get(pid)
        rawKey = row.apiKey.strip() if row else ""
        items.append(
            {
                **preset,
                "hasApiKey": bool(rawKey),
                "maskedApiKey": maskApiKey(rawKey),
                "configuredBaseUrl": (row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]),
                "isActive": bool(activeRow and activeRow.providerId == pid),
            }
        )

    return {
        "activeProviderId": activeRow.providerId if activeRow else "none",
        "activeDisplayName": (
            SEARCH_PRESET_MAP[activeRow.providerId]["displayName"]
            if activeRow
            else "未配置联网搜索（支持粘贴公开语料离线统计）"
        ),
        "ready": activeRow is not None,
        "providers": items,
    }


def saveSearchProviderConfig(
    db: Session,
    providerId: str,
    apiKey: str = "",
    apiBase: str | None = None,
    activate: bool = True,
) -> dict:
    """保存并启用指定联网搜索厂商"""
    if providerId not in SEARCH_PRESET_MAP:
        raise ValueError(f"不支持的搜索引擎: {providerId}")
    preset = SEARCH_PRESET_MAP[providerId]
    row = db.get(SearchProviderConfig, providerId)
    if not row:
        row = SearchProviderConfig(providerId=providerId)
        db.add(row)

    incomingKey = apiKey.strip()
    if incomingKey:
        row.apiKey = incomingKey
    if preset["requiresApiKey"] and not row.apiKey.strip():
        raise ValueError(f"请先填写 {preset['displayName']} 的 API Key")

    row.apiBase = (apiBase or row.apiBase or preset["defaultBaseUrl"]).strip()
    if activate:
        for other in db.scalars(select(SearchProviderConfig)).all():
            other.isActive = 0
        row.isActive = 1
    db.commit()
    return listSearchProviders(db)


def clearSearchProviderConfig(db: Session, providerId: str) -> dict:
    """清除指定联网搜索厂商的密钥"""
    row = db.get(SearchProviderConfig, providerId)
    if row:
        db.delete(row)
        db.commit()
    return listSearchProviders(db)


async def executeWebSearchQuery(
    db: Session,
    query: str,
    count: int = 8,
    providerId: str | None = None,
) -> tuple[str, list[dict]]:
    """执行一次真实合规联网搜索，返回 (引擎标签, 标准化公开结果列表 [{title, url, snippet, source}])"""
    from app.services.toolSettingsService import isOfflineOnlyMode

    if isOfflineOnlyMode(db):
        return "offlineOnlyBlocked", []

    rows = {r.providerId: r for r in db.scalars(select(SearchProviderConfig)).all()}
    targetRow: SearchProviderConfig | None = None
    if providerId and providerId in rows:
        targetRow = rows[providerId]
    else:
        targetRow = next((r for r in rows.values() if r.isActive == 1), None)

    if not targetRow or targetRow.providerId not in SEARCH_PRESET_MAP:
        return "none", []

    pid = targetRow.providerId
    preset = SEARCH_PRESET_MAP[pid]
    apiKey = targetRow.apiKey.strip()
    apiBase = (targetRow.apiBase or preset["defaultBaseUrl"]).strip()
    if preset["requiresApiKey"] and not apiKey:
        return "none", []

    results: list[dict] = []
    async with httpx.AsyncClient(timeout=20.0) as client:
        if pid == "bocha":
            resp = await client.post(
                apiBase,
                headers={"Authorization": f"Bearer {apiKey}", "Content-Type": "application/json"},
                json={"query": query, "freshness": "oneMonth", "summary": True, "count": count},
            )
            resp.raise_for_status()
            body = resp.json()
            pages = ((body.get("data") or {}).get("webPages") or {}).get("value") or []
            for p in pages[:count]:
                results.append(
                    {
                        "title": str(p.get("name") or "").strip(),
                        "url": str(p.get("url") or "").strip(),
                        "snippet": str(p.get("summary") or p.get("snippet") or "").strip(),
                        "source": str(p.get("siteName") or "Bocha").strip(),
                        "query": query,
                    }
                )
        elif pid == "tavily":
            resp = await client.post(
                apiBase,
                headers={"Content-Type": "application/json"},
                json={
                    "api_key": apiKey,
                    "query": query,
                    "search_depth": "basic",
                    "max_results": count,
                    "days": 30,
                },
            )
            resp.raise_for_status()
            for p in (resp.json().get("results") or [])[:count]:
                results.append(
                    {
                        "title": str(p.get("title") or "").strip(),
                        "url": str(p.get("url") or "").strip(),
                        "snippet": str(p.get("content") or "").strip(),
                        "source": "Tavily",
                        "query": query,
                    }
                )
        elif pid == "serper":
            resp = await client.post(
                apiBase,
                headers={"X-API-KEY": apiKey, "Content-Type": "application/json"},
                json={"q": query, "gl": "cn", "hl": "zh-cn", "num": count},
            )
            resp.raise_for_status()
            for p in (resp.json().get("organic") or [])[:count]:
                results.append(
                    {
                        "title": str(p.get("title") or "").strip(),
                        "url": str(p.get("link") or "").strip(),
                        "snippet": str(p.get("snippet") or "").strip(),
                        "source": "Serper",
                        "query": query,
                    }
                )
        else:
            headers = {"Authorization": f"Bearer {apiKey}"} if apiKey else {}
            resp = await client.get(apiBase, params={"q": query, "format": "json"}, headers=headers)
            resp.raise_for_status()
            rawList = resp.json().get("results") or []
            for p in rawList[:count]:
                results.append(
                    {
                        "title": str(p.get("title") or "").strip(),
                        "url": str(p.get("url") or "").strip(),
                        "snippet": str(p.get("content") or p.get("snippet") or "").strip(),
                        "source": str(p.get("engine") or "CustomSearch").strip(),
                        "query": query,
                    }
                )

    return pid, [r for r in results if r.get("title") or r.get("snippet")]
