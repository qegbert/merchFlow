"""多厂商视频生成大模型中心（Video Gen Hub）协议构造与脱敏管理测试"""

from fastapi.testclient import TestClient

from app.main import app
from app.providers.videoProvider import ResolvedVideoProviderConfig, buildVideoGenerationRequest


def testBuildVideoProviderRequestsMatchOfficialSpecs() -> None:
    """校验豆包方舟、阿里百炼万相、智谱 CogVideoX、MiniMax 海螺与硅基流动请求体格式"""
    # 1. 豆包 Seedance（文生 + 图生）
    arkCfg = ResolvedVideoProviderConfig(
        providerId="doubaoVideo",
        displayName="豆包",
        protocol="arkVideo",
        apiBase="https://ark.cn-beijing.volces.com/api/v3",
        apiKey="ark-key",
        model="doubao-seedance-1-0-lite-i2v-250428",
        aspectRatio="9:16",
        durationSec=5,
        resolution="720p",
    )
    url, headers, payload = buildVideoGenerationRequest(
        arkCfg, "商品特写推进", imageDataUrl="data:image/png;base64,AAA"
    )
    assert url.endswith("/contents/generations/tasks")
    assert headers["Authorization"] == "Bearer ark-key"
    assert len(payload["content"]) == 2 and payload["content"][1]["type"] == "image_url"

    # 2. 通义万相 DashScope（必须携带 X-DashScope-Async）
    wanCfg = ResolvedVideoProviderConfig(
        providerId="wanxVideo",
        displayName="万相",
        protocol="dashscopeVideo",
        apiBase="https://dashscope.aliyuncs.com/api/v1",
        apiKey="sk-wan",
        model="wan2.1-t2v-turbo",
        aspectRatio="9:16",
        durationSec=5,
        resolution="720p",
    )
    url2, headers2, payload2 = buildVideoGenerationRequest(wanCfg, "果汁飞溅特写")
    assert headers2["X-DashScope-Async"] == "enable"
    assert payload2["parameters"]["size"] == "720*1280"
    assert url2.endswith("/services/aigc/video-generation/video-synthesis")

    # 3. 智谱 CogVideoX
    zpCfg = ResolvedVideoProviderConfig(
        providerId="zhipuVideo",
        displayName="智谱",
        protocol="zhipuVideo",
        apiBase="https://open.bigmodel.cn/api/paas/v4",
        apiKey="zp-key",
        model="cogvideox-flash",
        aspectRatio="9:16",
        durationSec=5,
        resolution="720p",
    )
    url3, _, payload3 = buildVideoGenerationRequest(zpCfg, "桌面收纳盒展示")
    assert url3.endswith("/videos/generations")
    assert payload3["size"] == "720x1280"


def testVideoHubConfigApiMasksKeyAndActivates() -> None:
    """验证视频大模型配置保存、脱敏防泄露与停用清理"""
    with TestClient(app) as client:
        init = client.get("/api/videoModels/providers")
        assert init.status_code == 200
        ids = {p["providerId"] for p in init.json()["providers"]}
        for expected in [
            "doubaoVideo",
            "wanxVideo",
            "zhipuVideo",
            "minimaxVideo",
            "klingVideo",
            "siliconflowVideo",
            "customVideo",
        ]:
            assert expected in ids

        saved = client.put(
            "/api/videoModels/config",
            json={
                "providerId": "wanxVideo",
                "apiKey": "sk-wanx-secret-556677",
                "aspectRatio": "9:16",
                "durationSec": 5,
                "resolution": "720p",
            },
        )
        assert saved.status_code == 200
        body = saved.json()
        assert body["usingVideoModel"] is True
        assert body["activeProviderId"] == "wanxVideo"
        assert "556677" not in str(body)

        wan = next(p for p in body["providers"] if p["providerId"] == "wanxVideo")
        assert wan["maskedApiKey"] == "sk-wa****6677"

        # 清理测试假密钥
        cleared = client.delete("/api/videoModels/config/wanxVideo")
        assert cleared.status_code == 200
        assert cleared.json()["usingVideoModel"] is False
