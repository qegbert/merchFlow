"""商品实拍素材上传混剪 & 投流策略规则/MAB 回测集成测试"""

import io
from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.models.schemas import AudioConfig, SceneItem, SceneOverlay, StoryboardDsl, VideoResolution
from app.services.renderEngine import executeRenderPlan, filterGraphCompiler


def _createSamplePhotoBytes() -> bytes:
    """在内存中构造一张测试用商品实拍 PNG 图片"""
    img = Image.new("RGB", (800, 1200), (220, 110, 48))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def testUploadPhotoAssetAndRenderMixedVideo(tmp_path: Path) -> None:
    """验证上传真实商品图片后，纯 FFmpeg 引擎能成功将该实拍素材混剪进 9:16 成片"""
    with TestClient(app) as client:
        products = client.get("/api/products").json()
        productId = products[0]["id"]

        uploadResp = client.post(
            "/api/assets/upload",
            data={"productId": productId},
            files={"file": ("sampleProduct.png", _createSamplePhotoBytes(), "image/png")},
        )
        assert uploadResp.status_code == 200
        asset = uploadResp.json()
        assert asset["assetType"] == "image"
        assert asset["resolution"] == "800x1200"

        # 校验素材列表可见
        listResp = client.get(f"/api/assets?productId={productId}")
        assert any(item["id"] == asset["id"] for item in listResp.json())

        # 将真实素材直接传入 FilterGraphCompiler 验证实拍混剪链路
        assetPath = Path(__file__).resolve().parents[1] / "data" / asset["mediaUrl"].lstrip("/")
        dsl = StoryboardDsl(
            templateId="minimalReviewV1",
            productTitle="实拍混剪测试商品",
            priceLabel="¥29.9",
            resolution=VideoResolution(width=540, height=960, fps=24),
            audio=AudioConfig(bgmTone="warm"),
            scenes=[
                SceneItem(
                    sceneId="s1",
                    role="hook",
                    durationSec=2.2,
                    narration="这是使用真实商品实拍图生成的动态推镜带货视频！",
                    overlay=SceneOverlay(badgeText="实拍混剪", headline="真实商品图自动适配"),
                )
            ],
        )
        outMp4 = tmp_path / "realAssetMix.mp4"
        outCover = tmp_path / "realAssetCover.jpg"
        plan = filterGraphCompiler.compile(
            dsl=dsl,
            workDir=tmp_path / "work",
            outputVideoPath=outMp4,
            outputCoverPath=outCover,
            fastPreview=True,
            voiceProvider="offlineSynth",
            mediaAssets=[{"filePath": str(assetPath), "assetType": "image"}],
        )
        assert plan.realAssetCount == 1
        elapsedMs, qc = executeRenderPlan(plan)
        assert elapsedMs > 0
        assert qc["passed"] is True
        assert qc["realAssetCount"] == 1

        # 清理测试上传的素材
        delResp = client.delete(f"/api/assets/{asset['id']}")
        assert delResp.status_code == 200


def testStrategyRulesAndMabSimulationOutperformsBaseline() -> None:
    """验证默认策略规则已初始化且 MAB + 规则引擎回测综合 ROI 显著优于人工均分对照组"""
    with TestClient(app) as client:
        rulesResp = client.get("/api/strategy/rules")
        assert rulesResp.status_code == 200
        rules = rulesResp.json()
        assert len(rules) >= 3

        simResp = client.post(
            "/api/strategy/simulate",
            json={
                "dailyBudget": 2000,
                "days": 14,
                "targetRoi": 3.5,
                "enableMabAllocation": True,
                "seed": 42,
            },
        )
        assert simResp.status_code == 200
        data = simResp.json()
        assert len(data["dailySeries"]) == 14
        assert len(data["creativeBreakdown"]) == 5
        assert data["summary"]["strategyRoi"] > data["summary"]["baselineRoi"]
        assert data["summary"]["gmvLift"] > 0
        assert len(data["feedbackInsights"]) >= 2
