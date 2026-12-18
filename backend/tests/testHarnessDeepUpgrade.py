"""MerchFlow V3.0 深度升级（1 + 2 + 3 + 4）全链路真机测试

覆盖：
1. 第 7 维多模态 VLM + 确定性 CV 视觉语义质检（3 关键帧抽取 + 清晰度/防遮挡/吸睛度实测）
2. 多商品批量 Eval Suite（跨商品 Pass@1 / P50 / P95 / 标准差 / 总成本与汇总 Markdown）
3. 参考爆款原片一键 ASR 抽音轨 + 4 段爆款结构拆解 + 同步 FFmpeg 切镜入 5 桶
4. 审片打回「按人工意见定向自愈重渲」+ 单视频真实归因爆款基因胜率统计与自动反哺
"""

from pathlib import Path
import subprocess
import tempfile
import uuid

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.entities import AccountProfile, Product, VideoVariant


def _generateSampleMp4WithAudio(outPath: Path, durationSec: float = 4.5) -> None:
    """使用本机 FFmpeg 生成一段带测试画面与正弦波音轨的标准 9:16 MP4"""
    proc = subprocess.run(
        [
            settings.ffmpegBin,
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=360x640:rate=24:duration={durationSec}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:sample_rate=44100:duration={durationSec}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            "-shortest",
            str(outPath),
        ],
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert proc.returncode == 0 and outPath.exists() and outPath.stat().st_size > 2000


def testVisualSeventhDimensionAndHumanDirectedRepairAndGenes() -> None:
    """联合验证升级 ①（第 7 维视觉质检）与升级 ④（人工批注定向自愈 + 单视频基因胜率反哺）"""
    with TestClient(app) as client:
        with SessionLocal() as db:
            product = db.query(Product).first()
            account = db.query(AccountProfile).first()
            assert product is not None and account is not None

            v = VideoVariant(
                trackingCode=f"DR-{uuid.uuid4().hex[:4].upper()}",
                productId=product.id,
                accountId=account.id,
                title="人工定向自愈与基因闭环测试视频",
                styleTag="定向测试",
                templateId="hookTopBarV2",
                combinationHash=f"dr_{uuid.uuid4().hex[:8]}",
                clipIds=[],
                perturbConfig={
                    "speedFactor": 1.0,
                    "zoomFactor": 1.03,
                    "brightness": 0.0,
                    "saturation": 1.03,
                    "accentColor": "#EA580C",
                },
                scenesDsl={
                    "scenes": [
                        {
                            "role": "hook",
                            "headline": "普通开场标题需要优化一下",
                            "badgeText": "好物",
                            "narration": "这是一个很普通平淡的开场口播，字数偏多而且不够有冲击力需要运营审片后定向优化。",
                            "durationSec": 3.4,
                        },
                        {
                            "role": "cta",
                            "headline": "点击左下角入手",
                            "badgeText": "同款",
                            "narration": "现在限时福利价只要一杯奶茶钱，趁还有库存赶紧点左下角链接带回家吧。",
                            "durationSec": 3.2,
                        },
                    ]
                },
                publishCaption="普通实测标题 [DR-TEST]",
                publishHashtags=["好物推荐"],
                renderStatus="queued",
                progress=0,
                currentStep="待渲染",
                reviewStatus="rejected",
                reviewNote="前3秒钩子弱",
            )
            db.add(v)
            db.commit()
            vid = v.id
            pid = product.id
            aid = account.id

        # 1. 触发「按人工批注定向自愈重渲」（前3秒钩子弱 + 口播节奏偏慢 + 字幕需微调）
        repResp = client.post(
            f"/api/harness/repair/{vid}",
            json={
                "maxRepairRounds": 1,
                "passScoreThreshold": 78.0,
                "fastPreview": True,
                "humanFeedback": "前3秒钩子弱，口播节奏偏慢，字幕需微调",
            },
        )
        assert repResp.status_code == 200
        runData = repResp.json()
        assert runData["triggerSource"] == "humanDirected"
        assert runData["finalStatus"] == "repaired"
        assert runData["finalScore"] >= 78.0
        assert runData["trace"][0]["phase"] == "humanDirectedRepair"
        assert runData["trace"][0]["humanFeedback"] == "前3秒钩子弱，口播节奏偏慢，字幕需微调"
        assert len(runData["trace"][0]["repairActions"]) >= 3

        # 2. 验证第 7 维多模态视觉质检完整接入且总权重=100
        vResp = client.post(f"/api/harness/verify/{vid}?passScoreThreshold=78")
        assert vResp.status_code == 200
        vReport = vResp.json()
        assert len(vReport["checks"]) == 7
        assert round(sum(c["weight"] for c in vReport["checks"]), 1) == 100.0
        visCheck = next(c for c in vReport["checks"] if c["checkId"] == "visualQualityVlm")
        assert visCheck["weight"] == 14.0
        assert visCheck["metrics"]["frameCount"] == 3
        assert visCheck["metrics"]["visualScore100"] > 0.0

        # 验证定向修复生效：变速提升、版式切至 cleanFullScreenV2、审片状态自动回待审
        with SessionLocal() as db:
            updated = db.get(VideoVariant, vid)
            assert updated is not None
            assert updated.reviewStatus == "pending"
            assert updated.templateId == "cleanFullScreenV2"
            assert float(updated.perturbConfig["speedFactor"]) >= 1.04

        # 3. 录入高 ROI 真实归因并验证单视频爆款基因胜率统计
        perfResp = client.post(
            "/api/v2/attribution",
            json={
                "videoVariantId": vid,
                "impressions": 68000,
                "hookRetention3s": 52.4,
                "completionRate": 33.8,
                "clicks": 3400,
                "orders": 140,
                "gmv": 5586.0,
                "adSpend": 650.0,
                "sourceLabel": "升级4真机测试",
            },
        )
        assert perfResp.status_code == 200

        geneResp = client.get(f"/api/v2/attribution/genes?productId={pid}")
        assert geneResp.status_code == 200
        genes = geneResp.json()
        assert genes["totalAttributedSamples"] >= 1
        assert genes["recommendedTemplate"] is not None
        assert genes["bestHookSample"] is not None
        assert len(genes["templateRanking"]) >= 1
        assert len(genes["voiceRanking"]) >= 1
        assert len(genes["topHooks"]) >= 1

        # 4. 验证开启 useWinningGene 的矩阵生成自动注入高转化基因
        batchResp = client.post(
            "/api/v2/variants/batchGenerate",
            json={
                "productId": pid,
                "accountIds": [aid],
                "countPerAccount": 1,
                "templateOverride": "accountDefault",
                "useWinningGene": True,
                "fastPreview": True,
            },
        )
        assert batchResp.status_code == 200
        genList = batchResp.json()
        assert len(genList) == 1
        assert any("已注入高转化基因" in log for log in genList[0]["logs"])


def testMultiProductEvalSuiteBenchmark() -> None:
    """验证升级 ②：多商品批量 Eval Suite（跨商品 Pass@1 / P50 / P95 / 标准差汇总）"""
    with TestClient(app) as client:
        prods = client.get("/api/products").json()
        assert len(prods) >= 2
        targetIds = [prods[0]["id"], prods[1]["id"]]

        suiteResp = client.post(
            "/api/harness/eval/suite",
            json={
                "name": "升级2多商品跨类目真机Suite",
                "productIds": targetIds,
                "maxProducts": 2,
                "includeRepairLoop": True,
                "maxRepairRounds": 1,
                "passScoreThreshold": 78.0,
                "fastPreview": True,
                "candidates": [
                    {
                        "label": "Suite组合A · 顶部钩子",
                        "llmProviderId": "local",
                        "ttsProviderId": "local",
                        "templateId": "hookTopBarV2",
                    },
                    {
                        "label": "Suite组合B · 纯净全屏",
                        "llmProviderId": "local",
                        "ttsProviderId": "local",
                        "templateId": "cleanFullScreenV2",
                    },
                ],
            },
        )
        assert suiteResp.status_code == 200
        data = suiteResp.json()
        assert data["candidateCount"] == 2
        assert "多商品基准集 (2款)" in data["productTitle"]
        assert "P50 耗时" in data["markdownReport"]
        assert "P95 耗时" in data["markdownReport"]
        for item in data["results"]:
            assert item["isSuite"] is True
            assert item["sampleCount"] == 2
            assert item["finalPassRate"] == 100.0
            assert item["p50LatencyMs"] > 0
            assert item["p95LatencyMs"] >= item["p50LatencyMs"]
            assert len(item["perProductBreakdown"]) == 2


def testReferenceVideoAsrExtractAndAutoSplit() -> None:
    """验证升级 ③：参考爆款原片 FFmpeg 抽音轨 + 结构拆解 + 同步切镜入 5 桶"""
    with TestClient(app) as client:
        asrStatusResp = client.get("/api/v2/asr/providers")
        assert asrStatusResp.status_code == 200
        assert "activeEngine" in asrStatusResp.json()

        prodId = client.get("/api/products").json()[0]["id"]
        with tempfile.TemporaryDirectory(prefix="merchflow_test_asr_") as tmpDir:
            sampleMp4 = Path(tmpDir) / "viralRef.mp4"
            _generateSampleMp4WithAudio(sampleMp4, durationSec=4.5)

            resp = client.post(
                f"/api/v2/campaigns/{prodId}/breakdownVideo",
                data={
                    "fallbackTranscript": "别再买又大又笨的老式榨汁机了！每次洗刀头洗到怀疑人生！看看这款无线迷你榨汁杯，四十秒现榨还能一键冲洗，今天只要一杯奶茶钱点左下角直接入手！",
                    "alsoSplitToBuckets": "true",
                },
                files={"file": ("viralRef.mp4", sampleMp4.read_bytes(), "video/mp4")},
            )
            assert resp.status_code == 200
            body = resp.json()
            assert body["ok"] is True
            assert body["hasAudioTrack"] is True
            assert body["audioDurationSec"] >= 4.0
            assert body["breakdownId"] is not None
            assert len(body["storyboardAnalysis"]["segments"]) == 4
            assert body["splitClipCount"] >= 1
