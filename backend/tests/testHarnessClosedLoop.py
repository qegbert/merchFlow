"""MerchFlow V3.0 Agent Harness 全链路自动化测试

真机验证三大核心子系统（零假数据、真实 FFmpeg 滤镜检测与真实子进程通信）：
1. 模块 A：6 维确定性 Verifier 故障拦截 + Generate → Verify → Repair 自动自愈重渲闭环
2. 模块 B：merchflow CLI 命令行 + 标准 MCP Server（stdio 子进程 & HTTP JSON-RPC 2.0）
3. 模块 C：多模型端到端自动化评测（Eval Harness）与 Markdown 对比报告生成
"""

import json
from pathlib import Path
import subprocess
import sys
import uuid

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.entities import AccountProfile, Product, VideoVariant


def testHarnessVerifierAndSelfRepairClosedLoop() -> None:
    """故意注入违禁词与越界微扰动，验证 Verifier 精准阻断并由 Harness 自动修复重渲达标"""
    with TestClient(app) as client:
        with SessionLocal() as db:
            product = db.query(Product).first()
            account = db.query(AccountProfile).first()
            assert product is not None and account is not None

            # 故意创建一条包含广告法违禁词、标题溢出与越界变速的待修复视频变体
            badVariant = VideoVariant(
                trackingCode=f"HR-{uuid.uuid4().hex[:4].upper()}",
                productId=product.id,
                accountId=account.id,
                title="Harness 故障注入自愈验证视频",
                styleTag="自愈测试",
                templateId="hookTopBarV2",
                combinationHash=f"fault_{uuid.uuid4().hex[:8]}",
                clipIds=[],
                perturbConfig={
                    "speedFactor": 1.48,  # 故意越界（安全上限 1.12）
                    "zoomFactor": 1.32,  # 故意越界（安全上限 1.15）
                    "brightness": 0.01,
                    "saturation": 1.04,
                    "accentColor": "#EA580C",
                },
                scenesDsl={
                    "scenes": [
                        {
                            "role": "hook",
                            "headline": "全网最低第一名绝对100%秒杀一切的超级无敌便携榨汁杯大标题测试溢出",
                            "badgeText": "全网最低",
                            "narration": "这是全网最低第一款绝对100%秒杀一切的便携榨汁杯，买到就是赚到！",
                            "durationSec": 3.0,
                        },
                        {
                            "role": "demo",
                            "headline": "实测表现出色",
                            "badgeText": "实拍亮点",
                            "narration": "四十秒就能打出一杯细腻果汁，无线充一次电能用好多次，清洗也很轻松。",
                            "durationSec": 3.0,
                        },
                    ]
                },
                publishCaption="全网最低！100% 第一推荐",
                publishHashtags=["好物实测"],
                renderStatus="queued",
                progress=0,
                currentStep="等待 Harness 质检与自愈",
                reviewStatus="discarded",
            )
            db.add(badVariant)
            db.commit()
            badId = badVariant.id

        # 1. 首轮仅做确定性质检（未渲染且含违禁词+参数越界），必须拦截失败
        vResp = client.post(f"/api/harness/verify/{badId}?passScoreThreshold=80")
        assert vResp.status_code == 200
        vData = vResp.json()
        assert vData["passed"] is False
        assert any("scriptCompliance" in msg for msg in vData["blockingFailures"])
        assert any("matrixDeduplication" in msg for msg in vData["blockingFailures"])

        # 2. 触发 Generate/Verify → Diagnose → Repair → Re-render 自动自愈闭环
        rResp = client.post(
            f"/api/harness/repair/{badId}",
            json={
                "maxRepairRounds": 2,
                "passScoreThreshold": 80.0,
                "fastPreview": True,
                "bgmTone": "upbeat",
                "forceRerenderFirst": True,
            },
        )
        assert rResp.status_code == 200
        runData = rResp.json()
        assert runData["finalStatus"] == "repaired", f"自愈未达标: {runData}"
        assert runData["repaired"] == 1
        assert runData["attemptCount"] >= 2
        assert runData["finalScore"] >= 80.0
        assert runData["finalScore"] > runData["initialScore"]
        assert len(runData["trace"]) >= 2
        assert len(runData["trace"][0]["repairActions"]) >= 2

        # 3. 确认总览接口统计已实时更新
        ov = client.get("/api/harness/overview")
        assert ov.status_code == 200
        ovData = ov.json()
        assert ovData["totalCheckedVariants"] >= 1
        assert ovData["repairedCount"] >= 1
        assert ovData["mcpToolCount"] == 18


def testMcpStdioSubprocessHttpAndCli() -> None:
    """真机测试 merchflow CLI 与标准 MCP Server（stdio 子进程握手 + HTTP JSON-RPC 2.0）"""
    backendDir = Path(__file__).resolve().parents[1]
    pythonBin = sys.executable

    # 1. 验证 CLI status --json 与 products list --json（测试 --json 位于子命令末尾）
    cliRes = subprocess.run(
        [pythonBin, "-m", "app.harness.cli", "status", "--json"],
        cwd=str(backendDir),
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert cliRes.returncode == 0, f"CLI status 失败: {cliRes.stderr}"
    cliData = json.loads(cliRes.stdout)
    assert cliData["app"] == "MerchFlow"
    assert "harness" in cliData and "models" in cliData

    # 2. 启动真实 stdio MCP Server 子进程并执行标准 JSON-RPC 2.0 握手、发现与调用
    mcpMessages = [
        {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {"protocolVersion": "2024-11-05", "clientInfo": {"name": "pytest", "version": "1.0"}},
        },
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}},
        {
            "jsonrpc": "2.0",
            "id": 3,
            "method": "tools/call",
            "params": {"name": "merchflow_list_products", "arguments": {"limit": 3}},
        },
        {
            "jsonrpc": "2.0",
            "id": 4,
            "method": "resources/read",
            "params": {"uri": "merchflow://accounts"},
        },
    ]
    stdinPayload = "\n".join(json.dumps(m, ensure_ascii=False) for m in mcpMessages) + "\n"
    mcpProc = subprocess.run(
        [pythonBin, "-m", "app.harness.cli", "mcp"],
        cwd=str(backendDir),
        input=stdinPayload,
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert mcpProc.returncode == 0, f"MCP stdio 异常: {mcpProc.stderr}"
    respLines = [json.loads(line) for line in mcpProc.stdout.strip().splitlines() if line.strip()]
    assert len(respLines) == 4  # notifications/initialized 无响应

    assert respLines[0]["id"] == 1
    assert respLines[0]["result"]["serverInfo"]["name"] == "merchflow-harness"

    assert respLines[1]["id"] == 2
    toolNames = {t["name"] for t in respLines[1]["result"]["tools"]}
    assert "merchflow_generate_matrix" in toolNames
    assert "merchflow_repair_variant" in toolNames
    assert "merchflow_run_eval" in toolNames
    assert "merchflow_run_eval_suite" in toolNames
    assert "merchflow_breakdown_video" in toolNames
    assert "merchflow_character_swap" in toolNames
    assert "merchflow_discover_trends" in toolNames
    assert "merchflow_list_custom_tools" in toolNames
    assert "merchflow_invoke_custom_tool" in toolNames
    assert len(toolNames) == 18

    assert respLines[2]["id"] == 3
    assert respLines[2]["result"]["isError"] is False
    assert respLines[2]["result"]["structuredContent"]["count"] >= 1

    assert respLines[3]["id"] == 4
    assert respLines[3]["result"]["contents"][0]["uri"] == "merchflow://accounts"

    # 3. 验证 HTTP JSON-RPC 2.0 端点与客户端配置模板接口
    with TestClient(app) as client:
        metaResp = client.get("/api/harness/mcp/tools")
        assert metaResp.status_code == 200
        assert len(metaResp.json()["tools"]) == 18
        assert "mcpServers" in metaResp.json()["clientConfig"]["claudeOrCursorConfig"]

        rpcResp = client.post(
            "/api/harness/mcp",
            json={
                "jsonrpc": "2.0",
                "id": "http-1",
                "method": "tools/call",
                "params": {"name": "merchflow_overview", "arguments": {}},
            },
        )
        assert rpcResp.status_code == 200
        assert rpcResp.json()["result"]["isError"] is False


def testEvalHarnessMultiCandidateBenchmark() -> None:
    """真机执行多模型/多版式端到端 Eval 对比评测并校验排名与 Markdown 报表"""
    with TestClient(app) as client:
        presetsResp = client.get("/api/harness/eval/presets")
        assert presetsResp.status_code == 200
        assert len(presetsResp.json()["defaultCandidates"]) >= 2

        evalResp = client.post(
            "/api/harness/eval/run",
            json={
                "name": "Pytest 真机双版式端到端基准",
                "includeRepairLoop": True,
                "maxRepairRounds": 1,
                "passScoreThreshold": 80.0,
                "fastPreview": True,
                "candidates": [
                    {
                        "label": "候选 A · 顶部钩子 + 离线快速轨",
                        "llmProviderId": "local",
                        "ttsProviderId": "local",
                        "templateId": "hookTopBarV2",
                    },
                    {
                        "label": "候选 B · 纯净全屏 + 离线快速轨",
                        "llmProviderId": "local",
                        "ttsProviderId": "local",
                        "templateId": "cleanFullScreenV2",
                    },
                ],
            },
        )
        assert evalResp.status_code == 200
        ev = evalResp.json()
        assert ev["candidateCount"] == 2
        assert ev["winnerLabel"]
        assert "| 排名 | 候选组合 |" in ev["markdownReport"]
        assert len(ev["results"]) == 2
        for item in ev["results"]:
            assert item["passFinal"] is True
            assert item["finalScore"] >= 80.0
            assert item["sampleVideoUrl"].startswith("/media/renders/")
            assert item["outputDurationSec"] > 3.0

        listResp = client.get("/api/harness/eval/runs")
        assert listResp.status_code == 200
        assert any(r["id"] == ev["id"] for r in listResp.json())
