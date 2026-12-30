"""主流大模型多厂商统一路由提供层

内置国内外主流大模型厂商预设地址与默认模型：
用户只需选择厂商并填写 API Key，无需查阅 Base URL 或修改环境变量即可实时生效。
支持 OpenAI 兼容协议与 Anthropic Claude 原生 Messages 协议，未配置时平滑回退内置本地引擎。
"""

from dataclasses import dataclass
import json
import re
import time
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import LlmProviderConfig


# 主流大模型厂商预设目录（按中文用户高频使用顺序排列）
LLM_PROVIDER_PRESETS: list[dict] = [
    {
        "providerId": "deepseek",
        "displayName": "DeepSeek",
        "region": "国内主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://api.deepseek.com/v1",
        "defaultModel": "deepseek-chat",
        "models": ["deepseek-chat", "deepseek-reasoner"],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "在 DeepSeek 开放平台创建 API Key，填入即可直连。",
    },
    {
        "providerId": "qwen",
        "displayName": "通义千问 Qwen（阿里云百炼）",
        "region": "国内主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://dashscope.aliyuncs.com/compatible-mode/v1",
        "defaultModel": "qwen-plus",
        "models": ["qwen-plus", "qwen-max", "qwen-turbo", "qwen-long"],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "在阿里云百炼控制台申请 DashScope API Key，默认使用 qwen-plus。",
    },
    {
        "providerId": "doubao",
        "displayName": "豆包 Doubao（火山引擎方舟）",
        "region": "国内主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://ark.cn-beijing.volces.com/api/v3",
        "defaultModel": "doubao-1-5-pro-32k-250115",
        "models": ["doubao-1-5-pro-32k-250115", "doubao-1-5-lite-32k-250115"],
        "keyPlaceholder": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
        "docHint": "填入火山引擎方舟 API Key；若使用自定义推理接入点，可在模型栏填 ep-xxxx。",
    },
    {
        "providerId": "zhipu",
        "displayName": "智谱清言 GLM",
        "region": "国内主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://open.bigmodel.cn/api/paas/v4",
        "defaultModel": "glm-4-flash",
        "models": ["glm-4-flash", "glm-4-plus", "glm-4-air"],
        "keyPlaceholder": "xxxxxxxxxxxxxxxx.xxxxxxxx",
        "docHint": "在智谱开放平台获取 API Key，glm-4-flash 响应快且成本极低。",
    },
    {
        "providerId": "moonshot",
        "displayName": "Kimi（Moonshot AI）",
        "region": "国内主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://api.moonshot.cn/v1",
        "defaultModel": "moonshot-v1-8k",
        "models": ["moonshot-v1-8k", "moonshot-v1-32k"],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "在 Moonshot 开放平台创建 API Key 填入即可。",
    },
    {
        "providerId": "siliconflow",
        "displayName": "硅基流动 SiliconFlow",
        "region": "聚合平台",
        "protocol": "openai",
        "defaultBaseUrl": "https://api.siliconflow.cn/v1",
        "defaultModel": "Qwen/Qwen2.5-72B-Instruct",
        "models": ["Qwen/Qwen2.5-72B-Instruct", "deepseek-ai/DeepSeek-V3", "THUDM/glm-4-9b-chat"],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "聚合多家主流开源大模型，填入硅基流动 API Key 即用。",
    },
    {
        "providerId": "openai",
        "displayName": "OpenAI (GPT)",
        "region": "国际主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://api.openai.com/v1",
        "defaultModel": "gpt-4o-mini",
        "models": ["gpt-4o-mini", "gpt-4o", "gpt-4.1-mini"],
        "keyPlaceholder": "sk-proj-xxxxxxxxxxxxxxxx",
        "docHint": "填入 OpenAI API Key，默认使用性价比最高的 gpt-4o-mini。",
    },
    {
        "providerId": "gemini",
        "displayName": "Google Gemini",
        "region": "国际主流",
        "protocol": "openai",
        "defaultBaseUrl": "https://generativelanguage.googleapis.com/v1beta/openai",
        "defaultModel": "gemini-2.5-flash",
        "models": ["gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.0-flash"],
        "keyPlaceholder": "AIzaSyxxxxxxxxxxxxxxxx",
        "docHint": "在 Google AI Studio 获取 Gemini API Key，通过官方 OpenAI 兼容端点直连。",
    },
    {
        "providerId": "claude",
        "displayName": "Anthropic Claude",
        "region": "国际主流",
        "protocol": "anthropic",
        "defaultBaseUrl": "https://api.anthropic.com/v1",
        "defaultModel": "claude-3-5-sonnet-latest",
        "models": ["claude-3-5-sonnet-latest", "claude-3-5-haiku-latest"],
        "keyPlaceholder": "sk-ant-xxxxxxxxxxxxxxxx",
        "docHint": "填入 Anthropic API Key，直连 Claude 原生 Messages API。",
    },
    {
        "providerId": "custom",
        "displayName": "自定义兼容接口 / Ollama",
        "region": "自定义",
        "protocol": "openai",
        "defaultBaseUrl": "http://127.0.0.1:11434/v1",
        "defaultModel": "qwen2.5:7b",
        "models": ["qwen2.5:7b", "deepseek-r1:8b", "llama3.1:8b"],
        "keyPlaceholder": "ollama 或中转站 API Key",
        "docHint": "适配本地 Ollama、OneAPI / NewAPI 等任意 OpenAI 兼容接口。",
    },
]

PRESET_MAP: dict[str, dict] = {item["providerId"]: item for item in LLM_PROVIDER_PRESETS}


@dataclass
class ResolvedLlmConfig:
    """解析后的当前生效大模型调用参数"""

    providerId: str
    displayName: str
    protocol: str
    apiBase: str
    apiKey: str
    model: str


def maskApiKey(apiKey: str) -> str:
    """对 API Key 做安全脱敏，防止在列表接口中泄露完整密钥"""
    raw = (apiKey or "").strip()
    if not raw:
        return ""
    if len(raw) <= 8:
        return "*" * len(raw)
    return f"{raw[:5]}****{raw[-4:]}"


def extractJsonObject(text: str) -> dict | None:
    """容错提取大模型返回文本中的 JSON 对象（兼容 ```json 代码块包裹）"""
    cleaned = text.strip()
    if not cleaned:
        return None

    # 优先直接解析
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except Exception:
        pass

    # 提取 Markdown 代码块中的 JSON
    codeBlock = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", cleaned, flags=re.S)
    if codeBlock:
        try:
            parsed = json.loads(codeBlock.group(1))
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

    # 回退截取首尾大括号区间
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        try:
            parsed = json.loads(cleaned[start : end + 1])
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return None


def getPresetOrRaise(providerId: str) -> dict:
    """查找厂商预设配置"""
    if providerId not in PRESET_MAP:
        raise ValueError(f"不支持的大模型厂商: {providerId}")
    return PRESET_MAP[providerId]


def resolveActiveLlmConfig(db: Session | None = None) -> ResolvedLlmConfig | None:
    """解析当前激活的大模型配置：若开启纯离线隐私模式则强制走本地基线，否则优先读数据库再读环境变量"""
    ownSession = db is None
    session = db if db is not None else SessionLocal()
    try:
        from app.models.entities import SystemToolSetting

        sysRow = session.get(SystemToolSetting, "global")
        if sysRow and isinstance(sysRow.featureFlags, dict) and sysRow.featureFlags.get("enableOfflineOnlyMode"):
            return None

        activeRow = session.scalars(
            select(LlmProviderConfig).where(LlmProviderConfig.isActive == 1).limit(1)
        ).first()
        if activeRow and activeRow.apiKey.strip():
            preset = PRESET_MAP.get(activeRow.providerId, PRESET_MAP["custom"])
            return ResolvedLlmConfig(
                providerId=activeRow.providerId,
                displayName=preset["displayName"],
                protocol=preset["protocol"],
                apiBase=(activeRow.apiBase or preset["defaultBaseUrl"]).strip(),
                apiKey=activeRow.apiKey.strip(),
                model=(activeRow.model or preset["defaultModel"]).strip(),
            )
    finally:
        if ownSession:
            session.close()

    # 环境变量兜底：支持仅设置 MERCHFLOW_LLM_PROVIDER + MERCHFLOW_LLM_API_KEY
    envKey = settings.llmApiKey.strip()
    if envKey:
        envProvider = settings.llmProvider.strip().lower()
        preset = PRESET_MAP.get(envProvider)
        if preset:
            return ResolvedLlmConfig(
                providerId=preset["providerId"],
                displayName=preset["displayName"],
                protocol=preset["protocol"],
                apiBase=(settings.llmApiBase or preset["defaultBaseUrl"]).strip(),
                apiKey=envKey,
                model=(settings.llmModel or preset["defaultModel"]).strip(),
            )
        if settings.llmApiBase.strip():
            return ResolvedLlmConfig(
                providerId="custom",
                displayName="环境变量配置模型",
                protocol="openai",
                apiBase=settings.llmApiBase.strip(),
                apiKey=envKey,
                model=(settings.llmModel or "gpt-4o-mini").strip(),
            )

    return None


def resolveLlmConfigByProvider(
    providerId: str,
    modelOverride: str | None = None,
    db: Session | None = None,
) -> ResolvedLlmConfig | None:
    """按指定 providerId 解析已保存的外部大模型配置（供多模型 Eval 评测使用）"""
    if providerId == "active":
        cfg = resolveActiveLlmConfig(db=db)
        if cfg and modelOverride:
            cfg.model = modelOverride.strip()
        return cfg
    if providerId == "local":
        return None

    ownSession = db is None
    session = db if db is not None else SessionLocal()
    try:
        row = session.get(LlmProviderConfig, providerId)
        if not row or not row.apiKey.strip():
            return None
        preset = PRESET_MAP.get(providerId, PRESET_MAP["custom"])
        return ResolvedLlmConfig(
            providerId=row.providerId,
            displayName=preset["displayName"],
            protocol=preset["protocol"],
            apiBase=(row.apiBase or preset["defaultBaseUrl"]).strip(),
            apiKey=row.apiKey.strip(),
            model=(modelOverride or row.model or preset["defaultModel"]).strip(),
        )
    finally:
        if ownSession:
            session.close()


class LlmRouter:
    """统一大模型调用路由器（支持 OpenAI 兼容协议与 Anthropic Claude 原生协议）"""

    def isConfigured(self) -> bool:
        """判断当前是否存在已激活且配置了 API Key 的外部大模型"""
        return resolveActiveLlmConfig() is not None

    async def _callProviderRaw(
        self,
        cfg: ResolvedLlmConfig,
        systemPrompt: str,
        userPrompt: str,
        expectJson: bool = True,
        timeoutSec: float = 25.0,
    ) -> str:
        """按协议发起底层 HTTP 调用并返回纯文本结果"""
        if cfg.protocol == "anthropic":
            url = f"{cfg.apiBase.rstrip('/')}/messages"
            headers = {
                "x-api-key": cfg.apiKey,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            }
            payload = {
                "model": cfg.model,
                "max_tokens": 1800,
                "system": systemPrompt,
                "messages": [{"role": "user", "content": userPrompt}],
            }
            async with httpx.AsyncClient(timeout=timeoutSec) as client:
                response = await client.post(url, headers=headers, json=payload)
                response.raise_for_status()
                blocks = response.json().get("content", [])
                return "".join(
                    str(item.get("text", "")) for item in blocks if item.get("type") == "text"
                )

        # 默认 OpenAI 兼容协议（DeepSeek / 通义千问 / 豆包 / 智谱 / Kimi / OpenAI / Gemini / 硅基流动等）
        url = f"{cfg.apiBase.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {cfg.apiKey}",
            "Content-Type": "application/json",
        }
        payload: dict = {
            "model": cfg.model,
            "temperature": 0.7,
            "messages": [
                {"role": "system", "content": systemPrompt},
                {"role": "user", "content": userPrompt},
            ],
        }
        # 部分推理模型（如 deepseek-reasoner）不支持 response_format，按模型名智能兼容
        if expectJson and "reasoner" not in cfg.model.lower():
            payload["response_format"] = {"type": "json_object"}

        async with httpx.AsyncClient(timeout=timeoutSec) as client:
            response = await client.post(url, headers=headers, json=payload)
            # 若个别中转接口不支持 response_format 参数返回 400，自动去掉该字段重试一次
            if response.status_code == 400 and "response_format" in payload:
                payload.pop("response_format", None)
                response = await client.post(url, headers=headers, json=payload)
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"])

    async def generateJson(self, systemPrompt: str, userPrompt: str) -> dict | None:
        """使用当前激活的外部大模型生成结构化 JSON，未配置或调用失败时返回 None 平滑兜底"""
        cfg = resolveActiveLlmConfig()
        if not cfg:
            return None
        return await self.generateJsonWithConfig(cfg, systemPrompt, userPrompt)

    async def generateJsonWithConfig(
        self,
        cfg: ResolvedLlmConfig,
        systemPrompt: str,
        userPrompt: str,
    ) -> dict | None:
        """使用指定厂商配置生成结构化 JSON"""
        try:
            rawText = await self._callProviderRaw(
                cfg=cfg,
                systemPrompt=systemPrompt,
                userPrompt=userPrompt,
                expectJson=True,
                timeoutSec=25.0,
            )
            return extractJsonObject(rawText)
        except Exception:
            return None

    async def testConnection(self, cfg: ResolvedLlmConfig) -> tuple[bool, int, str]:
        """对指定厂商与 API Key 执行极小开销的连通性握手测试"""
        start = time.perf_counter()
        try:
            reply = await self._callProviderRaw(
                cfg=cfg,
                systemPrompt="你是连通性探针，只回复一个简短 JSON：{\"ok\": true}",
                userPrompt="ping",
                expectJson=False,
                timeoutSec=15.0,
            )
            elapsedMs = int((time.perf_counter() - start) * 1000)
            preview = reply.strip().replace("\n", " ")[:40]
            return True, elapsedMs, f"连接成功（{cfg.displayName} · {cfg.model}），响应：{preview}"
        except httpx.HTTPStatusError as exc:
            elapsedMs = int((time.perf_counter() - start) * 1000)
            errBody = exc.response.text[:160]
            return False, elapsedMs, f"HTTP {exc.response.status_code} 鉴权或模型错误：{errBody}"
        except Exception as exc:
            elapsedMs = int((time.perf_counter() - start) * 1000)
            return False, elapsedMs, f"连接失败：{exc}"


llmRouter = LlmRouter()
