"""标准渠道插件协议与内置适配器

通过统一的 BaseChannelAdapter 抽象解耦分发渠道，方便开源社区按需扩展外部平台插件。
"""

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import uuid

import httpx

from app.core.config import settings


class BaseChannelAdapter(ABC):
    """渠道分发适配器标准抽象基类"""

    name: str
    displayName: str
    description: str
    version: str = "1.0.0"

    @abstractmethod
    async def execute(self, payload: dict) -> dict:
        """执行分发或归档动作，返回标准执行回执"""


class LocalBundleAdapter(BaseChannelAdapter):
    """内置本地分发包导出适配器：将成片、封面、标题与标签打包为标准发布目录"""

    name = "localBundleAdapter"
    displayName = "本地发布素材包导出"
    description = "将成片 MP4、封面图及发布元数据 JSON 归档到本地 bundles 目录，开箱即用。"

    async def execute(self, payload: dict) -> dict:
        bundleId = f"bnd_{uuid.uuid4().hex[:8]}"
        bundleDir = settings.mediaDir / "bundles" / bundleId
        bundleDir.mkdir(parents=True, exist_ok=True)

        videoPath = Path(payload["videoFilePath"])
        if videoPath.exists():
            shutil.copy2(videoPath, bundleDir / videoPath.name)

        coverPathStr = payload.get("coverFilePath")
        if coverPathStr and Path(coverPathStr).exists():
            coverPath = Path(coverPathStr)
            shutil.copy2(coverPath, bundleDir / coverPath.name)

        manifest = {
            "bundleId": bundleId,
            "accountRef": payload["accountRef"],
            "caption": payload["caption"],
            "hashtags": payload["hashtags"],
            "scheduledAt": payload["scheduledAt"],
            "exportedAt": datetime.now(timezone.utc).isoformat(),
        }
        (bundleDir / "manifest.json").write_text(
            json.dumps(manifest, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return {
            "status": "published",
            "externalPostId": bundleId,
            "bundlePath": str(bundleDir),
            "message": f"已归档标准发布包至 {bundleDir.name}",
        }


class WebhookChannelAdapter(BaseChannelAdapter):
    """标准 Webhook 回调适配器：将成片地址与挂品元数据推送给外部自动化服务"""

    name = "webhookAdapter"
    displayName = "Webhook 自动化推送"
    description = "将成片链接、文案与标签以标准 JSON 推送至自定义 Webhook 接收端（支持飞书/n8n/自建服务）。"

    async def execute(self, payload: dict) -> dict:
        webhookUrl = payload.get("accountRef", "")
        if webhookUrl.startswith(("http://", "https://")):
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    resp = await client.post(
                        webhookUrl,
                        json={
                            "event": "merchflow.video.ready",
                            "caption": payload["caption"],
                            "hashtags": payload["hashtags"],
                            "videoUrl": payload.get("videoUrl"),
                            "coverUrl": payload.get("coverUrl"),
                            "scheduledAt": payload["scheduledAt"],
                        },
                    )
                return {
                    "status": "published" if resp.status_code < 400 else "failed",
                    "externalPostId": f"wh_{uuid.uuid4().hex[:8]}",
                    "httpStatus": resp.status_code,
                    "message": f"Webhook 已投递，状态码 {resp.status_code}",
                }
            except Exception as exc:
                return {
                    "status": "failed",
                    "externalPostId": None,
                    "message": f"Webhook 推送失败: {exc}",
                }

        # 未填写 URL 时以模拟回执返回，方便本地验收插件协议
        return {
            "status": "scheduled",
            "externalPostId": f"dryrun_{uuid.uuid4().hex[:8]}",
            "message": "未提供 http(s) Webhook 地址，已生成 Dry-Run 调度记录",
        }


class AdapterRegistry:
    """插件注册表"""

    def __init__(self) -> None:
        self._adapters: dict[str, BaseChannelAdapter] = {}
        self.register(LocalBundleAdapter())
        self.register(WebhookChannelAdapter())

    def register(self, adapter: BaseChannelAdapter) -> None:
        """注册新适配器"""
        self._adapters[adapter.name] = adapter

    def get(self, name: str) -> BaseChannelAdapter:
        """按名称获取适配器"""
        if name not in self._adapters:
            raise KeyError(f"未注册的渠道插件: {name}")
        return self._adapters[name]

    def listMetadata(self) -> list[dict]:
        """列出全部已注册插件元信息"""
        return [
            {
                "name": item.name,
                "displayName": item.displayName,
                "description": item.description,
                "version": item.version,
            }
            for item in self._adapters.values()
        ]


adapterRegistry = AdapterRegistry()
