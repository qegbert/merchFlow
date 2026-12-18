"""多厂商视频生成大模型统一路由提供层（Video Gen Hub）

内置 7 大主流视频生成大模型厂商（选厂商填 API Key 即用）：
1. doubaoVideo      ：火山引擎豆包 Seedance（文生/图生视频异步任务协议）
2. wanxVideo        ：阿里通义万相 Wan（阿里云百炼 DashScope 异步协议）
3. zhipuVideo       ：智谱清言 CogVideoX（支持免费/低成本 cogvideox-flash）
4. minimaxVideo     ：MiniMax 海螺视频 Hailuo（高电影感电商动态运镜）
5. klingVideo       ：可灵 Kling AI（商品展示细节表现力强）
6. siliconflowVideo ：硅基流动 SiliconFlow（聚合 Wan2.1 等开源视频大模型）
7. customVideo      ：自定义视频生成中转 / 本地 ComfyUI 封装接口
"""

import asyncio
import base64
from dataclasses import dataclass
from pathlib import Path
import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.entities import VideoProviderConfig


VIDEO_PROVIDER_PRESETS: list[dict] = [
    {
        "providerId": "doubaoVideo",
        "displayName": "豆包 Seedance（火山方舟）",
        "region": "国内主流",
        "protocol": "arkVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://ark.cn-beijing.volces.com/api/v3",
        "defaultModel": "doubao-seedance-1-0-lite-t2v-250428",
        "models": [
            {"id": "doubao-seedance-1-0-lite-t2v-250428", "name": "Seedance 1.0 Lite 文生视频", "mode": "t2v"},
            {"id": "doubao-seedance-1-0-lite-i2v-250428", "name": "Seedance 1.0 Lite 图生视频", "mode": "i2v"},
            {"id": "doubao-seedance-1-0-pro-250528", "name": "Seedance 1.0 Pro 高清版", "mode": "both"},
        ],
        "keyPlaceholder": "xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx",
        "docHint": "填入火山引擎方舟 API Key，原生支持 9:16 竖屏电商商品动态运镜生成。",
    },
    {
        "providerId": "wanxVideo",
        "displayName": "通义万相 Wan（阿里云百炼）",
        "region": "国内主流",
        "protocol": "dashscopeVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://dashscope.aliyuncs.com/api/v1",
        "defaultModel": "wan2.1-t2v-turbo",
        "models": [
            {"id": "wan2.1-t2v-turbo", "name": "Wan 2.1 Turbo 文生视频（极速）", "mode": "t2v"},
            {"id": "wan2.1-t2v-plus", "name": "Wan 2.1 Plus 文生视频（高清）", "mode": "t2v"},
            {"id": "wan2.1-i2v-turbo", "name": "Wan 2.1 Turbo 图生视频", "mode": "i2v"},
            {"id": "wan2.1-i2v-plus", "name": "Wan 2.1 Plus 图生视频", "mode": "i2v"},
        ],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "使用阿里云百炼 DashScope API Key，默认使用 wan2.1-t2v-turbo 极速出片。",
    },
    {
        "providerId": "zhipuVideo",
        "displayName": "智谱清言 CogVideoX",
        "region": "国内主流",
        "protocol": "zhipuVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://open.bigmodel.cn/api/paas/v4",
        "defaultModel": "cogvideox-flash",
        "models": [
            {"id": "cogvideox-flash", "name": "CogVideoX-Flash（高性价比/免费额度）", "mode": "both"},
            {"id": "cogvideox-2", "name": "CogVideoX-2（高质量）", "mode": "both"},
        ],
        "keyPlaceholder": "xxxxxxxxxxxxxxxx.xxxxxxxx",
        "docHint": "填入智谱开放平台 API Key，cogvideox-flash 门槛极低，适合快速验证镜头。",
    },
    {
        "providerId": "minimaxVideo",
        "displayName": "MiniMax 海螺视频 Hailuo",
        "region": "国内主流",
        "protocol": "minimaxVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://api.minimaxi.com/v1",
        "defaultModel": "MiniMax-Hailuo-02",
        "models": [
            {"id": "MiniMax-Hailuo-02", "name": "Hailuo-02（物理真实感强）", "mode": "both"},
            {"id": "T2V-01-Director", "name": "T2V-01-Director（运镜可控）", "mode": "t2v"},
            {"id": "I2V-01-Director", "name": "I2V-01-Director（图生运镜）", "mode": "i2v"},
        ],
        "keyPlaceholder": "eyJhbGciOi...",
        "docHint": "填入 MiniMax 开放平台 API Key，商品展示与手持运镜表现力突出。",
    },
    {
        "providerId": "klingVideo",
        "displayName": "可灵 Kling AI",
        "region": "国内主流",
        "protocol": "klingVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://api.klingai.com/v1",
        "defaultModel": "kling-v2-master",
        "models": [
            {"id": "kling-v2-master", "name": "Kling V2 Master（大师级画质）", "mode": "both"},
            {"id": "kling-v1-6", "name": "Kling V1.6（高性价比）", "mode": "both"},
        ],
        "keyPlaceholder": "Bearer Token / API Key",
        "docHint": "填入可灵开放平台鉴权令牌，适合电商爆款高质感商品特写生成。",
    },
    {
        "providerId": "siliconflowVideo",
        "displayName": "硅基流动 Video (Wan2.1)",
        "region": "聚合平台",
        "protocol": "siliconflowVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "https://api.siliconflow.cn/v1",
        "defaultModel": "Wan-AI/Wan2.1-T2V-14B-Turbo",
        "models": [
            {"id": "Wan-AI/Wan2.1-T2V-14B-Turbo", "name": "Wan2.1 14B Turbo 文生视频", "mode": "t2v"},
            {"id": "Wan-AI/Wan2.1-I2V-14B-720P-Turbo", "name": "Wan2.1 14B 720P 图生视频", "mode": "i2v"},
        ],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "填入硅基流动 API Key，一站式调用开源 Wan2.1 加速版视频模型。",
    },
    {
        "providerId": "customVideo",
        "displayName": "自定义兼容 / 本地 ComfyUI",
        "region": "自定义",
        "protocol": "genericAsyncVideo",
        "supportsImageToVideo": True,
        "defaultBaseUrl": "http://127.0.0.1:8188/v1/videos/generations",
        "defaultModel": "wan2.1-local",
        "models": [
            {"id": "wan2.1-local", "name": "本地或中转自定义视频模型", "mode": "both"},
        ],
        "keyPlaceholder": "可选（本地部署可留空）",
        "docHint": "适配 Runway / Luma / Sora 中转站或本地 ComfyUI 封装的 REST 视频接口。",
    },
]

VIDEO_PRESET_MAP: dict[str, dict] = {item["providerId"]: item for item in VIDEO_PROVIDER_PRESETS}


@dataclass
class ResolvedVideoProviderConfig:
    """解析后的当前生效视频生成大模型配置"""

    providerId: str
    displayName: str
    protocol: str
    apiBase: str
    apiKey: str
    model: str
    aspectRatio: str
    durationSec: int
    resolution: str


def getVideoPresetOrRaise(providerId: str) -> dict:
    """校验并返回视频厂商预设"""
    if providerId not in VIDEO_PRESET_MAP:
        raise ValueError(f"不支持的视频大模型厂商: {providerId}")
    return VIDEO_PRESET_MAP[providerId]


def resolveActiveVideoProvider(
    providerId: str | None = None,
    db: Session | None = None,
) -> ResolvedVideoProviderConfig | None:
    """读取指定或当前激活的视频大模型配置"""
    ownSession = db is None
    session = db if db is not None else SessionLocal()
    try:
        row: VideoProviderConfig | None = None
        if providerId:
            row = session.get(VideoProviderConfig, providerId)
        else:
            row = session.scalars(
                select(VideoProviderConfig).where(VideoProviderConfig.isActive == 1).limit(1)
            ).first()

        if not row:
            return None
        preset = VIDEO_PRESET_MAP.get(row.providerId)
        if not preset:
            return None
        if row.providerId != "customVideo" and not row.apiKey.strip():
            return None

        return ResolvedVideoProviderConfig(
            providerId=row.providerId,
            displayName=preset["displayName"],
            protocol=preset["protocol"],
            apiBase=(row.apiBase or preset["defaultBaseUrl"]).strip(),
            apiKey=row.apiKey.strip(),
            model=(row.model or preset["defaultModel"]).strip(),
            aspectRatio=row.aspectRatio or "9:16",
            durationSec=row.durationSec or 5,
            resolution=row.resolution or "720p",
        )
    finally:
        if ownSession:
            session.close()


def _encodeImageDataUrl(imagePath: Path | None) -> str | None:
    """将本地参考商品图转为 base64 Data URL 供图生视频（I2V）调用"""
    if not imagePath or not imagePath.exists():
        return None
    ext = imagePath.suffix.lower().lstrip(".")
    mime = "image/jpeg" if ext in {"jpg", "jpeg"} else f"image/{ext or 'png'}"
    b64 = base64.b64encode(imagePath.read_bytes()).decode("ascii")
    return f"data:{mime};base64,{b64}"


def buildVideoGenerationRequest(
    cfg: ResolvedVideoProviderConfig,
    prompt: str,
    imageDataUrl: str | None = None,
    aspectRatio: str | None = None,
    durationSec: int | None = None,
) -> tuple[str, dict, dict]:
    """按各主流视频厂商官方协议构造 (submitUrl, headers, jsonPayload)"""
    ratio = aspectRatio or cfg.aspectRatio or "9:16"
    dur = durationSec or cfg.durationSec or 5
    base = cfg.apiBase.rstrip("/")
    headers = {"Content-Type": "application/json"}
    if cfg.apiKey:
        headers["Authorization"] = f"Bearer {cfg.apiKey}"

    # 1. 火山引擎豆包 Seedance（Ark contents/generations/tasks）
    if cfg.protocol == "arkVideo":
        content: list[dict] = [
            {"type": "text", "text": f"{prompt} --ratio {ratio} --dur {dur}"}
        ]
        if imageDataUrl:
            content.append({"type": "image_url", "image_url": {"url": imageDataUrl}})
        return (
            f"{base}/contents/generations/tasks",
            headers,
            {"model": cfg.model, "content": content},
        )

    # 2. 阿里通义万相 Wan（DashScope video-synthesis）
    if cfg.protocol == "dashscopeVideo":
        headers["X-DashScope-Async"] = "enable"
        sizeMap = {"9:16": "720*1280", "16:9": "1280*720", "1:1": "960*960"}
        inputObj: dict = {"prompt": prompt}
        if imageDataUrl:
            inputObj["img_url"] = imageDataUrl
        return (
            f"{base}/services/aigc/video-generation/video-synthesis",
            headers,
            {
                "model": cfg.model,
                "input": inputObj,
                "parameters": {"size": sizeMap.get(ratio, "720*1280"), "duration": dur},
            },
        )

    # 3. 智谱清言 CogVideoX
    if cfg.protocol == "zhipuVideo":
        payload: dict = {
            "model": cfg.model,
            "prompt": prompt,
            "quality": "speed",
            "size": "720x1280" if ratio == "9:16" else "1280x720",
            "fps": 30,
        }
        if imageDataUrl:
            payload["image_url"] = imageDataUrl
        return f"{base}/videos/generations", headers, payload

    # 4. MiniMax 海螺视频
    if cfg.protocol == "minimaxVideo":
        payload = {
            "model": cfg.model,
            "prompt": prompt,
            "duration": 6 if dur >= 6 else 5,
            "resolution": "768P",
        }
        if imageDataUrl:
            payload["first_frame_image"] = imageDataUrl
        return f"{base}/video_generation", headers, payload

    # 5. 可灵 Kling AI
    if cfg.protocol == "klingVideo":
        if imageDataUrl:
            return (
                f"{base}/videos/image2video",
                headers,
                {"model_name": cfg.model, "prompt": prompt, "image": imageDataUrl, "duration": str(dur)},
            )
        return (
            f"{base}/videos/text2video",
            headers,
            {"model_name": cfg.model, "prompt": prompt, "aspect_ratio": ratio, "duration": str(dur)},
        )

    # 6. 硅基流动 SiliconFlow
    if cfg.protocol == "siliconflowVideo":
        payload = {
            "model": cfg.model,
            "prompt": prompt,
            "image_size": "720x1280" if ratio == "9:16" else "1280x720",
        }
        if imageDataUrl:
            payload["image"] = imageDataUrl
        return f"{base}/video/submit", headers, payload

    # 7. 自定义兼容接口
    payload = {"model": cfg.model, "prompt": prompt, "aspect_ratio": ratio, "duration": dur}
    if imageDataUrl:
        payload["image_url"] = imageDataUrl
    return base, headers, payload


def _extractTaskId(protocol: str, body: dict) -> str:
    """从各厂商提交回执中统一提取异步任务 ID"""
    if protocol == "dashscopeVideo":
        return str((body.get("output") or {}).get("task_id") or "")
    if protocol == "siliconflowVideo":
        return str(body.get("requestId") or body.get("id") or "")
    if protocol == "minimaxVideo":
        return str(body.get("task_id") or "")
    if protocol == "klingVideo":
        return str((body.get("data") or {}).get("task_id") or "")
    return str(body.get("id") or body.get("task_id") or "")


def _extractDirectVideoUrl(body: dict) -> str | None:
    """若同步接口或轮询结果已含 MP4 地址，兼容多种 JSON 路径提取"""
    candidates = [
        (body.get("content") or {}).get("video_url") if isinstance(body.get("content"), dict) else None,
        (body.get("output") or {}).get("video_url") if isinstance(body.get("output"), dict) else None,
        body.get("video_url"),
        (body.get("video_result") or [{}])[0].get("url") if isinstance(body.get("video_result"), list) and body.get("video_result") else None,
        ((body.get("results") or {}).get("videos") or [{}])[0].get("url")
        if isinstance((body.get("results") or {}).get("videos"), list) and (body.get("results") or {}).get("videos")
        else None,
        (((body.get("data") or {}).get("task_result") or {}).get("videos") or [{}])[0].get("url")
        if isinstance(((body.get("data") or {}).get("task_result") or {}).get("videos"), list)
        and ((body.get("data") or {}).get("task_result") or {}).get("videos")
        else None,
    ]
    for url in candidates:
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            return url
    return None


async def generateVideoClipBytes(
    cfg: ResolvedVideoProviderConfig,
    prompt: str,
    referenceImagePath: Path | None = None,
    aspectRatio: str | None = None,
    durationSec: int | None = None,
    maxWaitSec: int = 120,
) -> tuple[str, bytes]:
    """向配置好的视频大模型提交异步任务、轮询直至成片生成，并下载返回 MP4 二进制"""
    imageDataUrl = _encodeImageDataUrl(referenceImagePath)
    submitUrl, headers, payload = buildVideoGenerationRequest(
        cfg=cfg,
        prompt=prompt,
        imageDataUrl=imageDataUrl,
        aspectRatio=aspectRatio,
        durationSec=durationSec,
    )
    base = cfg.apiBase.rstrip("/")

    async with httpx.AsyncClient(timeout=45.0) as client:
        submitResp = await client.post(submitUrl, headers=headers, json=payload)
        submitResp.raise_for_status()
        submitData = submitResp.json()

        # 若兼容接口直接同步返回视频地址
        directUrl = _extractDirectVideoUrl(submitData)
        taskId = _extractTaskId(cfg.protocol, submitData) or "sync"

        videoUrl = directUrl
        if not videoUrl:
            if not taskId or taskId == "sync":
                raise RuntimeError(f"视频模型未返回有效 task_id: {str(submitData)[:200]}")

            # 轮询异步视频生成结果
            deadline = asyncio.get_event_loop().time() + maxWaitSec
            while asyncio.get_event_loop().time() < deadline:
                await asyncio.sleep(3.5)
                if cfg.protocol == "arkVideo":
                    pollResp = await client.get(f"{base}/contents/generations/tasks/{taskId}", headers=headers)
                elif cfg.protocol == "dashscopeVideo":
                    pollResp = await client.get(f"{base}/tasks/{taskId}", headers=headers)
                elif cfg.protocol == "zhipuVideo":
                    pollResp = await client.get(f"{base}/async-result/{taskId}", headers=headers)
                elif cfg.protocol == "minimaxVideo":
                    pollResp = await client.get(f"{base}/query/video_generation?task_id={taskId}", headers=headers)
                elif cfg.protocol == "klingVideo":
                    kind = "image2video" if imageDataUrl else "text2video"
                    pollResp = await client.get(f"{base}/videos/{kind}/{taskId}", headers=headers)
                elif cfg.protocol == "siliconflowVideo":
                    pollResp = await client.post(
                        f"{base}/video/status",
                        headers=headers,
                        json={"requestId": taskId},
                    )
                else:
                    pollResp = await client.get(f"{base}/{taskId}", headers=headers)

                pollResp.raise_for_status()
                pollData = pollResp.json()
                videoUrl = _extractDirectVideoUrl(pollData)
                if videoUrl:
                    break

                # 检查失败状态立即中止
                statusStr = str(
                    pollData.get("status")
                    or (pollData.get("output") or {}).get("task_status")
                    or pollData.get("task_status")
                    or (pollData.get("data") or {}).get("task_status")
                    or ""
                ).upper()
                if statusStr in {"FAILED", "FAIL", "ERROR", "CANCELLED"}:
                    raise RuntimeError(f"{cfg.displayName} 生成失败: {str(pollData)[:200]}")

        if not videoUrl:
            raise TimeoutError(f"{cfg.displayName} 生成超时（超过 {maxWaitSec}s），任务 ID: {taskId}")

        dlResp = await client.get(videoUrl, timeout=60.0)
        dlResp.raise_for_status()
        if len(dlResp.content) < 4096:
            raise RuntimeError("下载到的视频文件体积异常过小")
        return taskId, dlResp.content
