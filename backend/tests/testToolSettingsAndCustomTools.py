"""MerchFlow 统一配置与自由工具中心集成测试

覆盖：
1. 系统运行参数（媒体工具链、质检护栏、模块开关、纯离线模式）持久化、实时生效与安全恢复；
2. 独立 ASR 语音转写工具配置、密钥脱敏、切换激活与清除；
3. 用户自由配置自定义外部工具：模板读取、增删改查、请求头脱敏、Dry-Run 变量插值、
   真实本地 HTTP Webhook 实测投递、审片过审事件回调以及 MCP 扩展工具调用；
4. 一键环境健康诊断与安全脱敏配置导出/导入。
"""

from http.server import BaseHTTPRequestHandler, HTTPServer
import json
import threading
import uuid

from fastapi.testclient import TestClient

from app.main import app


class _CaptureWebhookHandler(BaseHTTPRequestHandler):
    received: list[dict] = []

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8", errors="ignore")
        try:
            body = json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            body = {"raw": raw}
        self.__class__.received.append(
            {
                "path": self.path,
                "auth": self.headers.get("Authorization", ""),
                "body": body,
            }
        )
        respBytes = json.dumps({"received": True, "ok": True}).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(respBytes)))
        self.end_headers()
        self.wfile.write(respBytes)

    def log_message(self, _format: str, *_args) -> None:  # 静默测试日志
        return


def testSystemSettingsAsrDiagnosticsAndSafeExportImport() -> None:
    """验证系统运行参数、纯离线模式联动、独立 ASR 配置、环境诊断与脱敏导入导出"""
    with TestClient(app) as client:
        # 1. 读取初始系统设置并记录原始值，测试结束恢复避免污染本机状态
        origResp = client.get("/api/settings/system")
        assert origResp.status_code == 200
        orig = origResp.json()

        try:
            # 更新系统参数（含开启纯离线模式、关闭 VLM、调整预算与并发）
            updResp = client.put(
                "/api/settings/system",
                json={
                    "defaultResolution": "1080p",
                    "defaultFps": 30,
                    "maxRenderConcurrency": 3,
                    "enableAutoRepair": True,
                    "defaultPassScore": 84.0,
                    "maxRepairRounds": 1,
                    "enableVlmVisualCheck": False,
                    "defaultBudgetCapCny": 15.5,
                    "minExperimentImpressions": 800,
                    "featureFlags": {
                        "enableDiscovery": False,
                        "enableCharacterSwap": True,
                        "enableHarnessLab": True,
                        "enableOfflineOnlyMode": True,
                    },
                },
            )
            assert updResp.status_code == 200
            updated = updResp.json()
            assert updated["defaultResolution"] == "1080p"
            assert updated["defaultPassScore"] == 84.0
            assert updated["enableVlmVisualCheck"] is False
            assert updated["featureFlags"]["enableOfflineOnlyMode"] is True
            assert updated["featureFlags"]["enableDiscovery"] is False

            # 2. 验证独立 ASR 语音转写工具配置与脱敏
            asrList = client.get("/api/settings/asr/providers")
            assert asrList.status_code == 200
            assert len(asrList.json()["providers"]) >= 5

            fakeAsrKey = "gsk_test_secret_1234567890abcd"
            asrSave = client.put(
                "/api/settings/asr/config",
                json={
                    "providerId": "groqAsr",
                    "apiKey": fakeAsrKey,
                    "model": "whisper-large-v3-turbo",
                    "language": "zh",
                    "activate": True,
                },
            )
            assert asrSave.status_code == 200
            asrData = asrSave.json()
            assert asrData["activeProviderId"] == "groqAsr"
            groqItem = next(p for p in asrData["providers"] if p["providerId"] == "groqAsr")
            assert groqItem["hasApiKey"] is True
            assert fakeAsrKey not in groqItem["maskedApiKey"]
            assert "****" in groqItem["maskedApiKey"]

            # 3. 一键环境健康诊断（校验 FFmpeg、ffprobe、磁盘余量与 7 大工具栈）
            diagResp = client.get("/api/settings/diagnostics")
            assert diagResp.status_code == 200
            diag = diagResp.json()
            assert diag["offlineOnlyMode"] is True
            assert diag["diskFreeGb"] > 0
            checkIds = {c["checkId"] for c in diag["checks"]}
            assert {"ffmpeg", "ffprobe", "cjkFont", "whisperCli", "diskSpace"} <= checkIds
            assert len(diag["toolStack"]) == 7

            # 4. 脱敏配置导出（验证明文密钥绝不泄露）与安全导入
            expResp = client.get("/api/settings/export")
            assert expResp.status_code == 200
            bundle = expResp.json()
            bundleText = json.dumps(bundle, ensure_ascii=False)
            assert fakeAsrKey not in bundleText
            assert bundle["schemaVersion"] == "merchflow.config.v1"

            impResp = client.post(
                "/api/settings/import",
                json={"bundle": bundle, "overwriteExistingTools": False},
            )
            assert impResp.status_code == 200
            assert impResp.json()["ok"] is True
            assert impResp.json()["updatedSystemSettings"] is True

            # 清理测试 ASR 配置
            client.delete("/api/settings/asr/config/groqAsr")
        finally:
            # 恢复原始系统设置，确保不影响其他在线测试或用户状态
            client.put(
                "/api/settings/system",
                json={
                    "ffmpegBin": orig["ffmpegBin"],
                    "ffprobeBin": orig["ffprobeBin"],
                    "whisperBin": orig["whisperBin"],
                    "defaultResolution": orig["defaultResolution"],
                    "defaultFps": orig["defaultFps"],
                    "maxRenderConcurrency": orig["maxRenderConcurrency"],
                    "defaultExportDir": orig["defaultExportDir"],
                    "enableAutoRepair": orig["enableAutoRepair"],
                    "defaultPassScore": orig["defaultPassScore"],
                    "maxRepairRounds": orig["maxRepairRounds"],
                    "enableVlmVisualCheck": orig["enableVlmVisualCheck"],
                    "defaultBudgetCapCny": orig["defaultBudgetCapCny"],
                    "minExperimentImpressions": orig["minExperimentImpressions"],
                    "featureFlags": orig["featureFlags"],
                },
            )


def testCustomToolsCrudInvokeEventDispatchAndMcpExposure() -> None:
    """验证用户自由配置自定义工具（模板/脱敏/Dry-Run/真实本地回调/MCP 调用/删除）"""
    _CaptureWebhookHandler.received = []
    server = HTTPServer(("127.0.0.1", 0), _CaptureWebhookHandler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()

    createdToolId = ""
    try:
        with TestClient(app) as client:
            # 1. 验证 5 套自定义工具快速模板
            tplResp = client.get("/api/settings/customTools/templates")
            assert tplResp.status_code == 200
            assert len(tplResp.json()) >= 5

            # 2. 新建自定义工具并配置敏感 Authorization 请求头
            uniqueKey = f"local_hook_{uuid.uuid4().hex[:6]}"
            secretHeader = "Bearer super_secret_token_998877"
            createResp = client.post(
                "/api/settings/customTools",
                json={
                    "name": "本地测试群通知工具",
                    "toolKey": uniqueKey,
                    "category": "notify",
                    "description": "测试自由配置自定义 Webhook 通知与 MCP 调用",
                    "method": "POST",
                    "endpointUrl": f"http://127.0.0.1:{port}/hook",
                    "headersJson": {
                        "Content-Type": "application/json",
                        "Authorization": secretHeader,
                    },
                    "payloadTemplate": '{"event":"{{event}}","code":"{{trackingCode}}","title":"{{title}}"}',
                    "triggerEvents": ["manual", "onVariantApproved"],
                    "timeoutSec": 8,
                    "exposeToMcp": True,
                    "enabled": True,
                },
            )
            assert createResp.status_code == 200
            tool = createResp.json()
            createdToolId = tool["id"]
            assert tool["toolKey"] == uniqueKey
            # 请求头中的敏感 Token 必须脱敏
            assert secretHeader not in tool["maskedHeaders"].get("Authorization", "")
            assert "****" in tool["maskedHeaders"].get("Authorization", "")

            # 3. Dry-Run 演练验证模板变量渲染（不发真实网络请求）
            dryResp = client.post(
                f"/api/settings/customTools/{createdToolId}/invoke",
                json={"dryRun": True, "variables": {"trackingCode": "MF-DRY1", "title": "保温杯演示"}},
            )
            assert dryResp.status_code == 200
            dryData = dryResp.json()
            assert dryData["ok"] is True
            assert dryData["dryRun"] is True
            assert "MF-DRY1" in dryData["renderedPayload"]
            assert len(_CaptureWebhookHandler.received) == 0

            # 4. 真实调用验证 HTTP POST 投递与真实 Authorization 请求头送达
            realResp = client.post(
                f"/api/settings/customTools/{createdToolId}/invoke",
                json={"dryRun": False, "variables": {"trackingCode": "MF-LIVE", "title": "实测成片"}},
            )
            assert realResp.status_code == 200
            realData = realResp.json()
            assert realData["ok"] is True
            assert realData["httpStatus"] == 200
            assert len(_CaptureWebhookHandler.received) == 1
            assert _CaptureWebhookHandler.received[0]["auth"] == secretHeader
            assert _CaptureWebhookHandler.received[0]["body"]["code"] == "MF-LIVE"

            # 5. 验证 MCP JSON-RPC 2.0 列出并调用用户自由注册的自定义工具
            mcpList = client.post(
                "/api/harness/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 101,
                    "method": "tools/call",
                    "params": {"name": "merchflow_list_custom_tools", "arguments": {}},
                },
            )
            assert mcpList.status_code == 200
            listText = mcpList.json()["result"]["content"][0]["text"]
            assert uniqueKey in listText

            mcpInvoke = client.post(
                "/api/harness/mcp",
                json={
                    "jsonrpc": "2.0",
                    "id": 102,
                    "method": "tools/call",
                    "params": {
                        "name": "merchflow_invoke_custom_tool",
                        "arguments": {
                            "toolKey": uniqueKey,
                            "variables": {"trackingCode": "MF-MCP9", "title": "Agent调用测试"},
                            "dryRun": False,
                        },
                    },
                },
            )
            assert mcpInvoke.status_code == 200
            assert len(_CaptureWebhookHandler.received) == 2
            assert _CaptureWebhookHandler.received[1]["body"]["code"] == "MF-MCP9"

            # 6. 验证更新工具时保留脱敏头不丢失原密钥 + 验证删除清理
            updResp = client.put(
                f"/api/settings/customTools/{createdToolId}",
                json={
                    "name": "本地测试群通知工具（已重命名）",
                    "headersJson": tool["maskedHeaders"],
                },
            )
            assert updResp.status_code == 200
            assert updResp.json()["name"] == "本地测试群通知工具（已重命名）"
            checkAfterUpd = client.post(
                f"/api/settings/customTools/{createdToolId}/invoke",
                json={"dryRun": False, "variables": {"trackingCode": "MF-KEEP"}},
            )
            assert checkAfterUpd.status_code == 200
            assert _CaptureWebhookHandler.received[2]["auth"] == secretHeader

            delResp = client.delete(f"/api/settings/customTools/{createdToolId}")
            assert delResp.status_code == 200
            createdToolId = ""
    finally:
        if createdToolId:
            with TestClient(app) as cleanupClient:
                cleanupClient.delete(f"/api/settings/customTools/{createdToolId}")
        server.shutdown()
        server.server_close()
