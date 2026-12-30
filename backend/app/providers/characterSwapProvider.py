"""P2 核心引擎：多厂商视频角色替换（Character Swap）与账号专属主播对口型复刻（LipSync）

支持 5 种工业级引擎（选厂商填 Key/地址即用，零硬编码）：
1. dashscopeAnimate  ：阿里云百炼 · 通义万相 Animate 角色替换 / LivePortrait 对口型
2. klingSwap         ：可灵 Kling AI · 多模态视频角色替换与 LipSync 对口型
3. falAnimate        ：Fal.ai 云端 Serverless（Wan2.2-Animate / VACE / MuseTalk，免买显卡）
4. comfyuiLocal      ：本地/自建 ComfyUI API（内置 SAM 2 `PersonMask - ProductMask` 锁商品 + Wan2.1-VACE 工作流 JSON）
5. localAvatarAnchor ：零门槛本地兜底主播复刻（基于账号主播图 + 真实 TTS 音频生成 9:16 呼吸动效 + 音频频谱口播镜头）
"""

import asyncio
import base64
from dataclasses import dataclass
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import uuid

import httpx
from PIL import Image, ImageOps
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal
from app.models.entities import AccountProfile, CharacterSwapConfig, ClipBucketAsset, Product
from app.providers.llmProvider import maskApiKey
from app.providers.ttsProvider import synthesizeScenesVoiceTrack
from app.services.bucketStudio import uploadClipToBucket


CHARACTER_SWAP_PRESETS: list[dict] = [
    {
        "providerId": "localAvatarAnchor",
        "displayName": "本地主播开场复刻（免 Key 零成本）",
        "region": "本地即用",
        "modes": ["lipSync", "characterSwap"],
        "requiresApiKey": False,
        "defaultBaseUrl": "local://ffmpeg-avatar",
        "defaultModel": "avatar-motion-v1",
        "models": [
            {"id": "avatar-motion-v1", "name": "主播形象呼吸运镜 + 真实人声频谱口播"},
        ],
        "keyPlaceholder": "无需 API Key，上传账号主播形象图即可出片",
        "docHint": "基于账号绑定主播形象图 + MiMo/TTS 真实口播自动合成 9:16 主播开场/尾帧镜头，用于零成本跑通分镜头复刻闭环。",
    },
    {
        "providerId": "dashscopeAnimate",
        "displayName": "阿里云百炼 · 通义万相 Animate / LivePortrait",
        "region": "国内主流",
        "modes": ["characterSwap", "lipSync"],
        "requiresApiKey": True,
        "defaultBaseUrl": "https://dashscope.aliyuncs.com/api/v1",
        "defaultModel": "wan2.2-animate-mix",
        "models": [
            {"id": "wan2.2-animate-mix", "name": "Wan2.2 Animate Mix（整段视频角色替换）"},
            {"id": "wan2.2-animate-move", "name": "Wan2.2 Animate Move（动作迁移）"},
            {"id": "liveportrait", "name": "LivePortrait（主播形象音频对口型）"},
        ],
        "keyPlaceholder": "sk-xxxxxxxxxxxxxxxx",
        "docHint": "填入阿里云百炼 DashScope API Key；支持输入原视频+目标主播图替换人物，并尽量保留原场景光影与商品。",
    },
    {
        "providerId": "klingSwap",
        "displayName": "可灵 Kling AI（角色替换 / LipSync）",
        "region": "国内主流",
        "modes": ["characterSwap", "lipSync"],
        "requiresApiKey": True,
        "defaultBaseUrl": "https://api.klingai.com/v1",
        "defaultModel": "kling-v1-6-lipsync",
        "models": [
            {"id": "kling-v1-6-lipsync", "name": "Kling LipSync（高自然度口播对口型）"},
            {"id": "kling-video-edit", "name": "Kling Video Edit（参考视频角色替换）"},
        ],
        "keyPlaceholder": "Bearer Token / API Key",
        "docHint": "适合高拟真口播带货对口型与参考视频角色替换。",
    },
    {
        "providerId": "falAnimate",
        "displayName": "Fal.ai Serverless（Wan-VACE / MuseTalk）",
        "region": "云端算力",
        "modes": ["characterSwap", "lipSync"],
        "requiresApiKey": True,
        "defaultBaseUrl": "https://queue.fal.run",
        "defaultModel": "fal-ai/wan-vace-14b",
        "models": [
            {"id": "fal-ai/wan-vace-14b", "name": "Wan-VACE 14B（开源天花板视频换人）"},
            {"id": "fal-ai/musetalk", "name": "MuseTalk（极速实时音频对口型）"},
        ],
        "keyPlaceholder": "Key xxxxxxxx:xxxxxxxx",
        "docHint": "按秒计费运行开源 Wan-VACE 与 MuseTalk，无需本地 4090 显卡。",
    },
    {
        "providerId": "comfyuiLocal",
        "displayName": "本地 / 自建 ComfyUI（SAM 2 锁商品 + Wan2.1-VACE）",
        "region": "开源自建",
        "modes": ["characterSwap"],
        "requiresApiKey": False,
        "defaultBaseUrl": "http://127.0.0.1:8188",
        "defaultModel": "wan2.1-vace-14b-sam2-product-lock",
        "models": [
            {"id": "wan2.1-vace-14b-sam2-product-lock", "name": "SAM 2 (人减商品遮罩) + Wan2.1-VACE 换人"},
        ],
        "keyPlaceholder": "可选鉴权 Token（本机 8188 留空即可）",
        "docHint": "直连 ComfyUI `/prompt` 接口，使用 PersonMask - ProductMask 锁定手持商品零形变，仅重绘出镜人物。",
    },
]

SWAP_PRESET_MAP = {p["providerId"]: p for p in CHARACTER_SWAP_PRESETS}


def buildComfyUiProductLockWorkflowTemplate(
    sourceVideoName: str = "reference_clip.mp4",
    targetAvatarName: str = "account_avatar.png",
    productPrompt: str = "handheld product bottle",
) -> dict:
    """生成标准 ComfyUI API Workflow JSON：SAM 2（人物遮罩减去商品遮罩）+ Wan2.1-VACE 角色替换"""
    return {
        "meta": {
            "name": "MerchFlow_SAM2_ProductLock_WanVACE_CharacterSwap",
            "principle": "ReplaceMask = SAM2(person) - SAM2(product)，锁定商品像素零形变，仅替换出镜人物与服装",
        },
        "1": {
            "class_type": "VHS_LoadVideo",
            "inputs": {"video": sourceVideoName, "force_rate": 24, "frame_load_cap": 120},
        },
        "2": {
            "class_type": "LoadImage",
            "inputs": {"image": targetAvatarName},
        },
        "3": {
            "class_type": "Sam2Segmentation",
            "inputs": {"images": ["1", 0], "prompt": "person, human body, face, hair, clothes"},
        },
        "4": {
            "class_type": "Sam2Segmentation",
            "inputs": {"images": ["1", 0], "prompt": productPrompt},
        },
        "5": {
            "class_type": "MaskComposite",
            "inputs": {
                "destination": ["3", 0],
                "source": ["4", 0],
                "operation": "subtract",
            },
        },
        "6": {
            "class_type": "WanVACECharacterReplace",
            "inputs": {
                "source_video": ["1", 0],
                "replace_mask": ["5", 0],
                "reference_character": ["2", 0],
                "steps": 25,
                "cfg": 5.5,
                "preserve_background": True,
            },
        },
        "7": {
            "class_type": "VHS_VideoCombine",
            "inputs": {"images": ["6", 0], "frame_rate": 24, "format": "video/h264-mp4", "filename_prefix": "merchflow_swap"},
        },
    }


def listCharacterSwapProviders(db: Session) -> dict:
    """列出全部角色替换与对口型引擎配置（密钥严格脱敏）"""
    rows = {r.providerId: r for r in db.scalars(select(CharacterSwapConfig)).all()}
    activeRow = next((r for r in rows.values() if r.isActive == 1), None)
    activeId = activeRow.providerId if activeRow and activeRow.providerId in SWAP_PRESET_MAP else "localAvatarAnchor"

    items: list[dict] = []
    for preset in CHARACTER_SWAP_PRESETS:
        pid = preset["providerId"]
        row = rows.get(pid)
        rawKey = row.apiKey.strip() if row else ""
        items.append(
            {
                **preset,
                "hasApiKey": bool(rawKey),
                "maskedApiKey": maskApiKey(rawKey),
                "configuredBaseUrl": (row.apiBase if row and row.apiBase else preset["defaultBaseUrl"]),
                "configuredModel": (row.model if row and row.model else preset["defaultModel"]),
                "isActive": pid == activeId,
            }
        )

    activeItem = next((x for x in items if x["providerId"] == activeId), items[0])
    return {
        "activeProviderId": activeItem["providerId"],
        "activeDisplayName": activeItem["displayName"],
        "activeModel": activeItem["configuredModel"],
        "providers": items,
        "comfyWorkflowTemplate": buildComfyUiProductLockWorkflowTemplate(),
    }


def saveCharacterSwapConfig(
    db: Session,
    providerId: str,
    apiKey: str = "",
    apiBase: str | None = None,
    model: str | None = None,
    activate: bool = True,
) -> dict:
    """保存并启用指定的视频角色替换/对口型引擎"""
    if providerId not in SWAP_PRESET_MAP:
        raise ValueError(f"不支持的角色替换引擎: {providerId}")
    preset = SWAP_PRESET_MAP[providerId]
    row = db.get(CharacterSwapConfig, providerId)
    if not row:
        row = CharacterSwapConfig(providerId=providerId)
        db.add(row)

    if apiKey.strip():
        row.apiKey = apiKey.strip()
    row.apiBase = (apiBase or row.apiBase or preset["defaultBaseUrl"]).strip()
    row.model = (model or row.model or preset["defaultModel"]).strip()

    if activate:
        for other in db.scalars(select(CharacterSwapConfig)).all():
            other.isActive = 0
        row.isActive = 1
    db.commit()
    return listCharacterSwapProviders(db)


def _encodeFileB64DataUrl(path: Path, mime: str) -> str:
    return f"data:{mime};base64,{base64.b64encode(path.read_bytes()).decode('ascii')}"


def _renderLocalAvatarAnchorClip(
    avatarPath: Path,
    narration: str,
    ttsProviderId: str,
    ttsModel: str,
    ttsVoice: str,
    ttsDesignPrompt: str,
    outMp4Path: Path,
    sourceVideoPath: Path | None = None,
) -> tuple[float, str]:
    """零门槛本地主播复刻兜底：基于账号专属主播图 + 真实 TTS 音轨生成 9:16 柔和运镜+动态声波口播镜头

    若同时提供了参考视频，会在右下角/主画面做参考商品画中画融合，保证零穿帮且立刻可进 5 桶混剪。
    """
    with tempfile.TemporaryDirectory(prefix="merchflow_avatar_") as tmpDir:
        tmp = Path(tmpDir)
        audioRes = synthesizeScenesVoiceTrack(
            narrations=[narration],
            defaultDurations=[4.2],
            workDir=tmp,
            provider=ttsProviderId,
            voiceName=ttsVoice,
            speechRate=1.08,
            mimoModel=ttsModel,
            voiceDesignPrompt=ttsDesignPrompt,
        )
        durSec = max(2.6, min(10.0, float(audioRes.sceneDurations[0])))

        # 将主播形象图高质等比填满 580x1032（为缓慢呼吸推拉留出余量）
        fittedAvatar = tmp / "avatar_fitted.png"
        with Image.open(avatarPath) as im:
            fit = ImageOps.fit(im.convert("RGB"), (594, 1056), method=Image.Resampling.LANCZOS)
            fit.save(fittedAvatar, format="PNG")

        # FFmpeg 合成：主播柔和呼吸推拉运镜 + 底部轻量声波律动条 + 真实口播人声
        if sourceVideoPath and sourceVideoPath.exists():
            # 画中画模式：全屏主播口播 + 右上角 180x320 参考实拍小窗（突出“边讲边展示商品”）
            fc = (
                "[0:v]fps=24,crop=540:960:x='(iw-540)/2 + 12*sin(t*0.9)':y='(ih-960)/2 + 10*cos(t*0.7)',setsar=1[av];"
                "[1:v]fps=24,scale=176:312:force_original_aspect_ratio=increase,crop=176:312,setsar=1[pip];"
                "[2:a]showwaves=s=280x36:mode=cline:colors=0xFB923C:rate=24,format=rgba[wave];"
                "[av][pip]overlay=W-w-22:130:shortest=1[m1];"
                "[m1][wave]overlay=(W-w)/2:H-110:shortest=1,format=yuv420p[vout];"
                "[2:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
            cmd = [
                settings.ffmpegBin,
                "-y",
                "-loop",
                "1",
                "-t",
                f"{durSec:.2f}",
                "-i",
                str(fittedAvatar),
                "-stream_loop",
                "-1",
                "-t",
                f"{durSec:.2f}",
                "-i",
                str(sourceVideoPath),
                "-i",
                str(audioRes.voiceTrackPath),
                "-filter_complex",
                fc,
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-t",
                f"{durSec:.2f}",
                str(outMp4Path),
            ]
        else:
            fc = (
                "[0:v]fps=24,crop=540:960:x='(iw-540)/2 + 14*sin(t*0.9)':y='(ih-960)/2 + 10*cos(t*0.7)',setsar=1[av];"
                "[1:a]showwaves=s=280x36:mode=cline:colors=0xFB923C:rate=24,format=rgba[wave];"
                "[av][wave]overlay=(W-w)/2:H-110:shortest=1,format=yuv420p[vout];"
                "[1:a]loudnorm=I=-16:TP=-1.5:LRA=11[aout]"
            )
            cmd = [
                settings.ffmpegBin,
                "-y",
                "-loop",
                "1",
                "-t",
                f"{durSec:.2f}",
                "-i",
                str(fittedAvatar),
                "-i",
                str(audioRes.voiceTrackPath),
                "-filter_complex",
                fc,
                "-map",
                "[vout]",
                "-map",
                "[aout]",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "22",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-t",
                f"{durSec:.2f}",
                str(outMp4Path),
            ]

        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
        if proc.returncode != 0 or not outMp4Path.exists():
            tail = "\n".join(proc.stderr.splitlines()[-8:])
            raise RuntimeError(f"本地主播镜头合成失败: {tail}")
        return round(durSec, 2), audioRes.providerUsed


async def _callCloudCharacterSwap(
    providerId: str,
    apiBase: str,
    apiKey: str,
    model: str,
    mode: str,
    avatarPath: Path,
    sourceVideoPath: Path | None,
    prompt: str,
) -> bytes:
    """调用云端或本地 ComfyUI 角色替换/对口型引擎并下载最终 MP4 字节"""
    if providerId == "comfyuiLocal":
        workflow = buildComfyUiProductLockWorkflowTemplate(
            sourceVideoName=sourceVideoPath.name if sourceVideoPath else "input.mp4",
            targetAvatarName=avatarPath.name,
            productPrompt=prompt or "handheld product",
        )
        headers = {"Authorization": f"Bearer {apiKey}"} if apiKey else {}
        async with httpx.AsyncClient(timeout=45.0) as client:
            submitResp = await client.post(
                f"{apiBase.rstrip('/')}/prompt",
                headers=headers,
                json={"prompt": workflow},
            )
            submitResp.raise_for_status()
            promptId = submitResp.json().get("prompt_id")
            if not promptId:
                raise RuntimeError("ComfyUI 未返回有效 prompt_id")
            for _ in range(45):
                await asyncio.sleep(2.0)
                hist = await client.get(f"{apiBase.rstrip('/')}/history/{promptId}", headers=headers)
                if hist.status_code == 200:
                    data = hist.json().get(promptId) or {}
                    outputs = data.get("outputs") or {}
                    for nodeOut in outputs.values():
                        gifs = nodeOut.get("gifs") or nodeOut.get("videos") or []
                        if gifs:
                            fname = gifs[0].get("filename")
                            sub = gifs[0].get("subfolder", "")
                            dl = await client.get(
                                f"{apiBase.rstrip('/')}/view",
                                params={"filename": fname, "subfolder": sub, "type": "output"},
                                headers=headers,
                            )
                            dl.raise_for_status()
                            return dl.content
            raise RuntimeError("ComfyUI 任务轮询超时，请确认本机 ComfyUI 已安装 SAM 2 与 Wan-VACE 节点")

    # DashScope / Fal / Kling 统一异步提交与轮询协议
    avatarDataUrl = _encodeFileB64DataUrl(avatarPath, "image/png" if avatarPath.suffix.lower() == ".png" else "image/jpeg")
    headers = {"Authorization": f"Bearer {apiKey}", "Content-Type": "application/json"}
    if providerId == "dashscopeAnimate":
        headers["X-DashScope-Async"] = "enable"
        url = f"{apiBase.rstrip('/')}/services/aigc/image2video/video-synthesis"
        payload: dict = {
            "model": model,
            "input": {
                "image_url": avatarDataUrl,
                "prompt": prompt or "保持原视频背景与手持商品完全不变，自然替换为目标人物出镜带货讲解",
            },
            "parameters": {"mode": mode},
        }
        if sourceVideoPath and sourceVideoPath.exists():
            payload["input"]["video_url"] = _encodeFileB64DataUrl(sourceVideoPath, "video/mp4")
    elif providerId == "falAnimate":
        headers["Authorization"] = f"Key {apiKey}"
        url = f"{apiBase.rstrip('/')}/{model.lstrip('/')}"
        payload = {
            "image_url": avatarDataUrl,
            "prompt": prompt or "Replace person in video while preserving handheld product and background",
        }
        if sourceVideoPath and sourceVideoPath.exists():
            payload["video_url"] = _encodeFileB64DataUrl(sourceVideoPath, "video/mp4")
    else:
        url = f"{apiBase.rstrip('/')}/videos/character-swap"
        payload = {
            "model": model,
            "mode": mode,
            "character_image": avatarDataUrl,
            "prompt": prompt,
        }
        if sourceVideoPath and sourceVideoPath.exists():
            payload["source_video"] = _encodeFileB64DataUrl(sourceVideoPath, "video/mp4")

    async with httpx.AsyncClient(timeout=60.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        body = resp.json()
        directUrl = (
            body.get("video_url")
            or (body.get("video") or {}).get("url")
            or (body.get("output") or {}).get("video_url")
        )
        if directUrl:
            dl = await client.get(directUrl)
            dl.raise_for_status()
            return dl.content

        taskId = body.get("task_id") or body.get("request_id") or (body.get("output") or {}).get("task_id")
        pollUrl = body.get("status_url") or (
            f"{apiBase.rstrip('/')}/tasks/{taskId}" if providerId == "dashscopeAnimate" and taskId else ""
        )
        if not pollUrl:
            raise RuntimeError(f"{providerId} 未返回有效视频链接或轮询地址: {str(body)[:180]}")

        for _ in range(40):
            await asyncio.sleep(3.0)
            stResp = await client.get(pollUrl, headers={"Authorization": headers["Authorization"]})
            if stResp.status_code != 200:
                continue
            stBody = stResp.json()
            vUrl = (
                stBody.get("video_url")
                or (stBody.get("video") or {}).get("url")
                or (stBody.get("output") or {}).get("video_url")
            )
            if vUrl:
                dl = await client.get(vUrl)
                dl.raise_for_status()
                return dl.content
            state = str(stBody.get("status") or (stBody.get("output") or {}).get("task_status") or "").upper()
            if state in {"FAILED", "ERROR", "CANCELED"}:
                raise RuntimeError(f"云端换人任务失败: {str(stBody)[:200]}")

        raise RuntimeError(f"{providerId} 角色替换任务超时未返回成片")


async def generateCharacterSwapClip(
    db: Session,
    productId: str,
    accountId: str,
    bucketType: str = "hook",
    mode: str = "lipSync",
    sourceClipId: str | None = None,
    narration: str = "",
    prompt: str = "",
    providerId: str | None = None,
) -> dict:
    """执行视频角色替换或账号主播对口型复刻，生成 MP4 自动归入商品指定分桶"""
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"商品不存在: {productId}")
    account = db.get(AccountProfile, accountId)
    if not account:
        raise ValueError(f"账号不存在: {accountId}")

    avatarPath = Path(account.avatarPath) if account.avatarPath else None
    if not avatarPath or not avatarPath.exists():
        raise ValueError(f"账号「{account.name}」尚未上传专属主播形象图，请先在「账号矩阵」上传主播照片")

    sourceVideoPath: Path | None = None
    if sourceClipId:
        srcClip = db.get(ClipBucketAsset, sourceClipId)
        if srcClip and srcClip.assetType == "video" and Path(srcClip.filePath).exists():
            sourceVideoPath = Path(srcClip.filePath)

    overview = listCharacterSwapProviders(db)
    targetProviderId = providerId or overview["activeProviderId"]
    cfgRow = db.get(CharacterSwapConfig, targetProviderId)
    preset = SWAP_PRESET_MAP.get(targetProviderId, SWAP_PRESET_MAP["localAvatarAnchor"])
    apiKey = (cfgRow.apiKey.strip() if cfgRow else "")
    apiBase = (cfgRow.apiBase.strip() if cfgRow and cfgRow.apiBase else preset["defaultBaseUrl"])
    modelUsed = (cfgRow.model.strip() if cfgRow and cfgRow.model else preset["defaultModel"])

    # 若选中需要 Key 的云端厂商但未配 Key，给出清晰引导并允许回退 localAvatarAnchor
    effectiveNarration = (
        narration.strip()
        or f"姐妹们快看！这款{product.title[:14]}我实测了一周真的太省心了，今天限时只要{product.price:.0f}块！"
    )

    with tempfile.TemporaryDirectory(prefix="merchflow_swap_out_") as tmpDir:
        outMp4 = Path(tmpDir) / f"swap_{uuid.uuid4().hex[:8]}.mp4"
        note = ""
        if targetProviderId != "localAvatarAnchor" and (not preset["requiresApiKey"] or apiKey):
            try:
                mp4Bytes = await _callCloudCharacterSwap(
                    providerId=targetProviderId,
                    apiBase=apiBase,
                    apiKey=apiKey,
                    model=modelUsed,
                    mode=mode,
                    avatarPath=avatarPath,
                    sourceVideoPath=sourceVideoPath,
                    prompt=prompt or f"保持手持商品「{product.title}」不变，替换为该账号主播自然讲解",
                )
                outMp4.write_bytes(mp4Bytes)
                note = f"已通过 {preset['displayName']} 完成视频角色替换并自动入桶"
            except Exception as exc:
                # 云端失败时不阻塞闭环，若为本地 ComfyUI 未启动等情况清晰报错给用户
                raise ValueError(f"{preset['displayName']} 调用失败：{exc}") from exc
        else:
            if targetProviderId != "localAvatarAnchor" and preset["requiresApiKey"] and not apiKey:
                note = f"未配置 {preset['displayName']} API Key，已自动使用本地主播开场复刻引擎合成"
                targetProviderId = "localAvatarAnchor"
                modelUsed = "avatar-motion-v1"
            durSec, voiceUsed = await asyncio.to_thread(
                _renderLocalAvatarAnchorClip,
                avatarPath,
                effectiveNarration,
                account.ttsProviderId,
                account.ttsModel,
                account.ttsVoice,
                account.ttsDesignPrompt,
                outMp4,
                sourceVideoPath,
            )
            if not note:
                note = (
                    f"已用账号「{account.name}」主播形象 + {voiceUsed} 音色合成 {durSec}s "
                    f"{'画中画商品讲解' if sourceVideoPath else '主播口播'}镜头并入 {bucketType} 桶"
                )

        clip = uploadClipToBucket(
            db=db,
            productId=productId,
            bucketType=bucketType,
            originalFilename=f"主播复刻_{account.name[:8]}_{uuid.uuid4().hex[:4]}.mp4",
            contentBytes=outMp4.read_bytes(),
            sourceType="characterSwap",
        )

    return {
        "ok": True,
        "providerUsed": targetProviderId,
        "modelUsed": modelUsed,
        "mode": mode,
        "clip": clip,
        "message": note,
    }
