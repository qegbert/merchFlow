"""MerchFlow V2.0 真实运营级全链路集成测试

覆盖：
1. 多厂商语音中心 TTS Hub（MiMo / OpenAI / 硅基流动 / MiniMax / Edge / 自定义兼容）查询与脱敏管理
2. 账号矩阵预置与按号绑定不同语音厂商
3. 5 槽位分桶镜头上传 + 长视频 FFmpeg 自动切镜拆条入桶
4. V2 全屏无遮挡真带货渲染（hookTopBarV2 / beforeAfterSplitV2）与去重指纹防重
5. 高速审片过审 → 一键智能错峰填槽（含 24h 防撞车）→ 按账号目录打包导出发布包
6. 原样平台 CSV 自动对账（按 MF-XXXX 短码匹配 Video ID）→ 爆款一键追裂衍生版
"""

import io
from pathlib import Path
import time
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from app.services.renderEngineV2 import compileV2MatrixVideo, executeV2RenderPlan


def _makePhoto(color: tuple[int, int, int]) -> bytes:
    img = Image.new("RGB", (720, 1280), color)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def testV2FullOperationsFlowEndToEnd(tmp_path: Path) -> None:
    """端到端验收 V2.0 真实带货矩阵运营全链路"""
    # 1. 先单独验证 V2 全屏无遮挡版式编译与真 MP4 产出
    sampleImg = tmp_path / "sample.png"
    sampleImg.write_bytes(_makePhoto((230, 140, 60)))
    outVideo = tmp_path / "v2Sample.mp4"
    outCover = tmp_path / "v2Cover.jpg"
    plan = compileV2MatrixVideo(
        scenes=[
            {
                "role": "hook",
                "headline": "别再买贵的笨重大榨汁机了",
                "badgeText": "实拍测",
                "narration": "还在手洗老式榨汁机？看看这款巴掌大的无线榨汁杯！",
                "durationSec": 2.4,
                "clipFilePath": str(sampleImg),
                "clipAssetType": "image",
                "transitionOut": "wipeleft",
            },
            {
                "role": "cta",
                "headline": "限时福利价直接冲",
                "badgeText": "限时",
                "narration": "今天只要三十九块九，点左下角直接入手！",
                "durationSec": 2.2,
                "clipFilePath": str(sampleImg),
                "clipAssetType": "image",
                "transitionOut": "fade",
            },
        ],
        productTitle="无线便携榨汁杯",
        priceLabel="¥39.9",
        templateId="hookTopBarV2",
        workDir=tmp_path / "v2work",
        outputVideoPath=outVideo,
        outputCoverPath=outCover,
        ttsProviderId="offlineSynth",
        perturbConfig={"speedFactor": 1.04, "zoomFactor": 1.05, "brightness": 0.01, "saturation": 1.05},
        fastPreview=True,
    )
    assert "enable='between(t," in plan.filterComplex
    assert "eq=brightness=" in plan.filterComplex
    elapsed, qc = executeV2RenderPlan(plan)
    assert elapsed > 0 and qc["passed"] is True and outVideo.exists()

    with TestClient(app) as client:
        # 2. 验证多厂商 TTS Hub 完整列出 6 大语音厂商
        ttsHub = client.get("/api/tts/hub/providers")
        assert ttsHub.status_code == 200
        ttsIds = {p["providerId"] for p in ttsHub.json()["providers"]}
        for expected in ["mimo", "openaiTts", "siliconflowTts", "minimaxTts", "edgeTts", "customTts"]:
            assert expected in ttsIds

        # 3. 验证账号矩阵预置 3 个带货号且可查看作战台
        accounts = client.get("/api/v2/accounts").json()
        assert len(accounts) >= 3
        targetAccId = accounts[0]["id"]
        productId = client.get("/api/products").json()[0]["id"]

        # 4. 测试长视频 FFmpeg 自动切镜拆条入 5 桶（使用刚生成的真实 MP4）
        splitResp = client.post(
            f"/api/v2/campaigns/{productId}/clips/autoSplit",
            files={"file": ("longRawShoot.mp4", outVideo.read_bytes(), "video/mp4")},
        )
        assert splitResp.status_code == 200
        assert splitResp.json()["createdCount"] >= 1

        # 5. 上传实拍图入 hook 桶
        upResp = client.post(
            f"/api/v2/campaigns/{productId}/clips/upload",
            data={"bucketType": "hook"},
            files={"file": ("hookCover.png", _makePhoto((210, 90, 45)), "image/png")},
        )
        assert upResp.status_code == 200
        assert upResp.json()["bucketType"] == "hook"

        # 6. 触发矩阵去重批量混剪（1 条）并等待渲染完成
        genResp = client.post(
            "/api/v2/variants/batchGenerate",
            json={
                "productId": productId,
                "accountIds": [targetAccId],
                "countPerAccount": 1,
                "templateOverride": "hookTopBarV2",
                "bgmTone": "upbeat",
                "enableAntiDupPerturb": True,
                "fastPreview": True,
            },
        )
        assert genResp.status_code == 200
        createdVariant = genResp.json()[0]
        vidId = createdVariant["id"]
        trackingCode = createdVariant["trackingCode"]
        assert trackingCode.startswith("MF-")

        # 等待后台渲染完成
        finished = None
        for _ in range(60):
            allVars = client.get("/api/v2/variants").json()
            found = next((v for v in allVars if v["id"] == vidId), None)
            if found and found["renderStatus"] in {"completed", "failed"}:
                finished = found
                break
            time.sleep(0.5)
        assert finished is not None
        assert finished["renderStatus"] == "completed", f"V2渲染失败: {finished.get('errorMessage')}"
        assert finished["qcReport"]["passed"] is True

        # 7. 高速审片过审 -> 一键智能错峰填槽 -> 按账号目录结构化打包导出
        revResp = client.post(
            f"/api/v2/variants/{vidId}/review",
            json={"reviewStatus": "approved", "reviewNote": ""},
        )
        assert revResp.status_code == 200
        assert revResp.json()["reviewStatus"] == "approved"

        fillResp = client.post("/api/v2/schedule/autoFill", json={"days": 7})
        assert fillResp.status_code == 200

        exportResp = client.post("/api/v2/schedule/export")
        assert exportResp.status_code == 200
        assert exportResp.json()["exportedCount"] >= 1

        # 8. 原样平台 CSV 自动对账（按 MF-XXXX 短码 + 明确单日统计日期精准匹配 Video ID）
        csvData = (
            "统计日期,作品标题,播放量,3秒停留率,完播率,点击量,成交订单,成交金额,投流消耗\n"
            f"2026-12-18,测试爆款成片 [{trackingCode}],68500,49.2%,31.4%,3120,145,5785.5,820\n"
        ).encode("utf-8")
        recResp = client.post(
            "/api/v2/attribution/importCsv",
            files={"file": ("qianchuan_export.csv", csvData, "text/csv")},
        )
        assert recResp.status_code == 200
        recBody = recResp.json()
        assert recBody["matchedCount"] == 1
        assert recBody["records"][0]["videoVariantId"] == vidId
        assert recBody["records"][0]["roi"] > 6.0

        # 9. 爆款一键追裂 1 条衍生版，验证血缘 parentWinnerId 正确
        forkResp = client.post(
            f"/api/v2/variants/{vidId}/forkWinner",
            json={"count": 1, "lockHookClip": True, "fastPreview": True},
        )
        assert forkResp.status_code == 200
        forked = forkResp.json()[0]
        assert forked["parentWinnerId"] == vidId
        assert forked["combinationHash"] != createdVariant["combinationHash"]

        # 10. 今日作战台聚合接口验证
        cockpit = client.get("/api/v2/cockpit")
        assert cockpit.status_code == 200
        assert len(cockpit.json()["accountProgress"]) >= 3
