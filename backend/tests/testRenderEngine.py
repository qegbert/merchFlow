"""纯 FFmpeg 滤镜编译引擎端到端渲染与质检测试"""

from pathlib import Path

from app.models.schemas import AudioConfig, SceneItem, SceneOverlay, StoryboardDsl, VideoResolution
from app.services.renderEngine import detectFfmpegCapabilities, executeRenderPlan, filterGraphCompiler


def testCompileAndRenderRealMp4(tmp_path: Path) -> None:
    """验证 DSL 编译为 filter_complex 后可产出真实有效 MP4 与封面并通过 ffprobe 质检"""
    caps = detectFfmpegCapabilities()
    assert caps["available"] is True

    dsl = StoryboardDsl(
        templateId="commerceHighlightV1",
        productTitle="迷你无线便携榨汁杯 350ml",
        priceLabel="¥39.9",
        resolution=VideoResolution(width=540, height=960, fps=24),
        audio=AudioConfig(bgmTone="upbeat"),
        scenes=[
            SceneItem(
                sceneId="s1",
                role="hook",
                durationSec=2.2,
                narration="还在为大榨汁机清洗麻烦发愁？看看这款巴掌大的无线榨汁杯！",
                bgPalette=["#1C1917", "#431407"],
                overlay=SceneOverlay(badgeText="痛点反转 #1", headline="告别笨重老式榨汁机", accentColor="#EA580C"),
                transitionOut="wipeleft",
            ),
            SceneItem(
                sceneId="s2",
                role="cta",
                durationSec=2.2,
                narration="今天限时只要 ¥39.9 直接带回家，点下方链接马上入手！",
                bgPalette=["#0F172A", "#1E293B"],
                overlay=SceneOverlay(badgeText="限时 ¥39.9", headline="40秒现榨 一键冲洗", accentColor="#EA580C"),
                transitionOut="fade",
            ),
        ],
    )

    outVideo = tmp_path / "demoOutput.mp4"
    outCover = tmp_path / "demoCover.jpg"
    plan = filterGraphCompiler.compile(
        dsl=dsl,
        workDir=tmp_path / "work",
        outputVideoPath=outVideo,
        outputCoverPath=outCover,
        fastPreview=True,
    )

    assert "xfade=" in plan.filterComplex
    assert "sidechaincompress=" in plan.filterComplex
    assert "loudnorm=" in plan.filterComplex

    elapsedMs, qcReport = executeRenderPlan(plan)
    assert elapsedMs > 0
    assert outVideo.exists() and outVideo.stat().st_size > 10_000
    assert outCover.exists() and outCover.stat().st_size > 1_000
    assert qcReport["passed"] is True
    assert qcReport["resolution"] == "540x960"
    assert qcReport["videoCodec"] == "h264"
    assert qcReport["audioCodec"] == "aac"
