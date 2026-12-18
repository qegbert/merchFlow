"""全闭环增强能力集成测试

覆盖：
1. 逐句动态卡点字幕（FFmpeg enable='between(t,...)'）编译与真实出片
2. 上传真实 MP4 参考爆款视频执行镜头切点探测与四段式拆解
3. 成片 AI 发布标题包、分发幂等防重校验与后台定时调度触发
4. 实盘效果 CSV 回流 → 高转化基因画像更新 → 全自动工作流模板一键触发
"""

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import AudioConfig, SceneItem, SceneOverlay, StoryboardDsl, VideoResolution
from app.services.renderEngine import executeRenderPlan, filterGraphCompiler


def testDynamicSubtitlesAndReferenceVideoBreakdown(tmp_path: Path) -> None:
    """验证逐句动态字幕编译产片，并将该真实 MP4 作为参考视频上传解析镜头切点"""
    dsl = StoryboardDsl(
        templateId="commerceHighlightV1",
        productTitle="便携无线榨汁杯",
        priceLabel="¥39.9",
        resolution=VideoResolution(width=540, height=960, fps=24),
        audio=AudioConfig(bgmTone="upbeat"),
        scenes=[
            SceneItem(
                sceneId="s1",
                role="hook",
                durationSec=2.4,
                narration="别再手洗笨重大榨汁机了，看看这款巴掌大的无线榨汁杯，40秒就能喝到鲜果汁！",
                overlay=SceneOverlay(badgeText="痛点反转", headline="40秒现榨鲜果汁"),
                transitionOut="wipeleft",
            ),
            SceneItem(
                sceneId="s2",
                role="cta",
                durationSec=2.4,
                narration="今天限时福利只要39块9，点击下方链接直接入手！",
                overlay=SceneOverlay(badgeText="限时福利", headline="一杯奶茶钱带走"),
                transitionOut="fade",
            ),
        ],
    )
    outMp4 = tmp_path / "dynamicSubSample.mp4"
    outCover = tmp_path / "dynamicSubCover.jpg"
    plan = filterGraphCompiler.compile(
        dsl=dsl,
        workDir=tmp_path / "work",
        outputVideoPath=outMp4,
        outputCoverPath=outCover,
        fastPreview=True,
        voiceProvider="offlineSynth",
    )
    # 断言编译出了逐句动态卡点字幕的 enable='between(t,...)' 表达式
    assert "enable='between(t," in plan.filterComplex
    _, qc = executeRenderPlan(plan)
    assert qc["passed"] is True

    with TestClient(app) as client:
        productId = client.get("/api/products").json()[0]["id"]
        resp = client.post(
            "/api/viral/breakdownVideo",
            data={"productId": productId, "hintTranscript": ""},
            files={"file": ("viralRef.mp4", outMp4.read_bytes(), "video/mp4")},
        )
        assert resp.status_code == 200
        body = resp.json()
        videoMeta = body["storyboardAnalysis"]["videoMeta"]
        assert videoMeta["fileName"] == "viralRef.mp4"
        assert videoMeta["durationSec"] > 3.0
        assert isinstance(videoMeta["detectedSceneCuts"], list)
        assert len(body["storyboardAnalysis"]["segments"]) == 4


def testPerformanceCsvGeneFeedbackWorkflowAndIdempotentSchedule() -> None:
    """验证效果 CSV 回流更新基因画像、全自动工作流触发、AI 发布包及分发幂等定时调度"""
    with TestClient(app) as client:
        # 1. 导入实盘效果 CSV 并验证高转化基因画像实时更新
        csvPayload = (
            "商品名称,风格,模板,爆款钩子,曝光,点击,成交单,成交额,消耗\n"
            "便携高速小风扇,实测对比,comparisonSplitV1,35块和200块风扇实测风速差距惊呆了,60000,3200,260,9334.0,800.0\n"
        ).encode("utf-8")
        impResp = client.post(
            "/api/strategy/metrics/importCsv",
            files={"file": ("metrics.csv", csvPayload, "text/csv")},
        )
        assert impResp.status_code == 200
        assert len(impResp.json()) == 1
        assert impResp.json()[0]["roi"] > 10.0

        geneResp = client.get("/api/strategy/geneProfile")
        assert geneResp.status_code == 200
        gene = geneResp.json()
        assert gene["totalRecords"] >= 4
        assert "实测对比" in gene["promptInjectionPreview"] or gene["overallRoi"] > 3.0

        # 2. 验证默认全自动工作流模板存在并可一键触发
        wfs = client.get("/api/workflows").json()
        assert len(wfs) >= 2
        runResp = client.post(f"/api/workflows/{wfs[0]['id']}/run")
        assert runResp.status_code == 200
        runData = runResp.json()
        assert runData["generatedScriptCount"] >= 1
        assert len(runData["renderTaskIds"]) >= 1
        assert runData["scheduledDistributionCount"] >= 1

        # 3. 验证已完成成片的 AI 发布标题包与幂等定时分发
        completed = [r for r in client.get("/api/renders").json() if r["status"] == "completed"]
        if completed:
            targetRenderId = completed[0]["id"]
            kitResp = client.post(f"/api/renders/{targetRenderId}/publishKit")
            assert kitResp.status_code == 200
            kit = kitResp.json()
            assert len(kit["recommendedTitles"]) >= 2
            assert len(kit["recommendedHashtags"]) >= 3

            import uuid

            # 提交延迟 10 分钟定时任务，再次提交同一成片+账号应命中幂等返回同一 jobId
            uniqueAcc = f"idempotency-check-{uuid.uuid4().hex[:6]}"
            d1 = client.post(
                "/api/distributions",
                json={
                    "renderTaskId": targetRenderId,
                    "adapterName": "localBundleAdapter",
                    "accountRef": uniqueAcc,
                    "caption": kit["recommendedTitles"][0],
                    "hashtags": kit["recommendedHashtags"],
                    "scheduledAt": "10分钟后",
                    "delayMinutes": 10,
                },
            )
            assert d1.status_code == 200
            assert d1.json()["status"] == "scheduled"

            d2 = client.post(
                "/api/distributions",
                json={
                    "renderTaskId": targetRenderId,
                    "adapterName": "localBundleAdapter",
                    "accountRef": uniqueAcc,
                    "caption": kit["recommendedTitles"][0],
                    "hashtags": kit["recommendedHashtags"],
                    "scheduledAt": "10分钟后",
                    "delayMinutes": 10,
                },
            )
            assert d2.status_code == 200
            assert d2.json()["id"] == d1.json()["id"]

            # 手动立即触发该定时任务
            nowResp = client.post(f"/api/distributions/{d1.json()['id']}/runNow")
            assert nowResp.status_code == 200
            assert nowResp.json()["status"] == "published"
