"""MerchFlow 纯 FFmpeg 滤镜编译引擎性能基准压测脚本

用法：
    cd backend
    .venv/bin/python benchmarks/renderBenchmark.py

输出不同分辨率（540p 快速预览 / 1080p 高清成片）的编译耗时、编码耗时与成片体积 Markdown 表格，
便于写入开源项目 README 或简历量化亮点。
"""

from pathlib import Path
import tempfile
import time

from app.models.schemas import AudioConfig, SceneItem, SceneOverlay, StoryboardDsl, VideoResolution
from app.services.renderEngine import detectFfmpegCapabilities, executeRenderPlan, filterGraphCompiler


def _buildBenchmarkDsl() -> StoryboardDsl:
    """构造标准 4 分镜带货测试 DSL"""
    return StoryboardDsl(
        templateId="commerceHighlightV1",
        productTitle="迷你无线便携榨汁杯 350ml",
        priceLabel="¥39.9",
        resolution=VideoResolution(width=1080, height=1920, fps=30),
        audio=AudioConfig(bgmTone="upbeat"),
        scenes=[
            SceneItem(
                sceneId="s1",
                role="hook",
                durationSec=3.0,
                narration="别再买占地方的笨重大机器了，看看这款巴掌大的无线榨汁杯！",
                overlay=SceneOverlay(badgeText="痛点反转", headline="告别笨重老式榨汁机"),
                transitionOut="wipeleft",
            ),
            SceneItem(
                sceneId="s2",
                role="painPoint",
                durationSec=3.0,
                narration="40秒现榨鲜果汁，随手塞进通勤包，随时随地喝到新鲜果饮。",
                overlay=SceneOverlay(badgeText="核心卖点 01", headline="40秒现榨 随身便携"),
                transitionOut="slideup",
            ),
            SceneItem(
                sceneId="s3",
                role="demo",
                durationSec=3.0,
                narration="六叶精钢刀头细腻无渣，用完加水一键自动冲洗，完全免拆洗。",
                overlay=SceneOverlay(badgeText="核心卖点 02", headline="一键自动冲洗免拆洗"),
                transitionOut="fade",
            ),
            SceneItem(
                sceneId="s4",
                role="cta",
                durationSec=3.0,
                narration="今天限时福利只要 ¥39.9 直接带回家，点下方链接马上拍！",
                overlay=SceneOverlay(badgeText="限时 ¥39.9", headline="一杯奶茶钱直接带走"),
                transitionOut="fade",
            ),
        ],
    )


def runBenchmark() -> None:
    """依次压测 540p 与 1080p 渲染吞吐并打印 Markdown 表格"""
    caps = detectFfmpegCapabilities()
    print(f"# MerchFlow FFmpeg FilterGraph Benchmark\n")
    print(f"- FFmpeg: `{caps.get('version', 'unknown')}`")
    print(f"- Hardware Encoders: `{caps.get('hardwareEncoders', [])}`\n")
    print("| 档位 | 分辨率 | 帧率 | DSL编译耗时 | FFmpeg渲染耗时 | 成片时长 | 体积 |")
    print("| :--- | :--- | :--- | :--- | :--- | :--- | :--- |")

    dsl = _buildBenchmarkDsl()
    with tempfile.TemporaryDirectory(prefix="merchflow_bench_") as tmpDir:
        base = Path(tmpDir)
        for label, fastPreview in [("极速预览 (540p)", True), ("高清成片 (1080p)", False)]:
            t0 = time.perf_counter()
            outVideo = base / f"bench_{'540p' if fastPreview else '1080p'}.mp4"
            outCover = base / f"bench_{'540p' if fastPreview else '1080p'}.jpg"
            plan = filterGraphCompiler.compile(
                dsl=dsl,
                workDir=base / ("work_540" if fastPreview else "work_1080"),
                outputVideoPath=outVideo,
                outputCoverPath=outCover,
                fastPreview=fastPreview,
                voiceProvider="offlineSynth",
            )
            compileMs = (time.perf_counter() - t0) * 1000
            renderMs, qc = executeRenderPlan(plan)
            fps = 24 if fastPreview else 30
            print(
                f"| {label} | {qc.get('resolution', '-')} | {fps}fps | "
                f"{compileMs / 1000:.2f}s | {renderMs / 1000:.2f}s | "
                f"{qc.get('durationSec', 0)}s | {qc.get('fileSizeKb', 0)} KB |"
            )


if __name__ == "__main__":
    runBenchmark()
