"""主流大模型多厂商预设、仅填 API Key 接入与脱敏安全测试"""

from fastapi.testclient import TestClient

from app.main import app
from app.providers.llmProvider import extractJsonObject, maskApiKey, resolveActiveLlmConfig


def testMaskApiKeyAndExtractJson() -> None:
    """验证 API Key 脱敏及多种大模型返回格式的 JSON 容错提取"""
    assert maskApiKey("sk-1234567890abcdef") == "sk-12****cdef"
    assert maskApiKey("short") == "*****"
    assert extractJsonObject('```json\n{"ok": true, "count": 2}\n```') == {"ok": True, "count": 2}
    assert extractJsonObject('结果如下：{"status": "passed"} 感谢使用') == {"status": "passed"}


def testSaveActivateAndClearMainstreamProvidersByApiKeyOnly() -> None:
    """验证只需传 providerId + apiKey 即可自动补全官方 Base URL 与默认模型，且不泄露明文密钥"""
    with TestClient(app) as client:
        # 1. 查询内置主流厂商目录（应包含 DeepSeek / Qwen / OpenAI / Gemini / Claude 等）
        initResp = client.get("/api/llm/providers")
        assert initResp.status_code == 200
        initData = initResp.json()
        providerIds = {p["providerId"] for p in initData["providers"]}
        for expected in ["deepseek", "qwen", "doubao", "zhipu", "moonshot", "openai", "gemini", "claude"]:
            assert expected in providerIds

        # 2. 仅传 providerId 和 apiKey 接入 DeepSeek
        saveResp = client.put(
            "/api/llm/config",
            json={
                "providerId": "deepseek",
                "apiKey": "sk-deepseek-secret-99887766",
            },
        )
        assert saveResp.status_code == 200
        saved = saveResp.json()
        assert saved["usingExternalLlm"] is True
        assert saved["activeProviderId"] == "deepseek"
        assert saved["activeModel"] == "deepseek-chat"

        dsItem = next(p for p in saved["providers"] if p["providerId"] == "deepseek")
        assert dsItem["hasApiKey"] is True
        assert dsItem["maskedApiKey"] == "sk-de****7766"
        assert "99887766" not in str(saved)  # 确保响应中绝不泄露完整明文 Key

        # 验证底层路由器可直接解析出官方 Base URL 与默认模型
        resolved = resolveActiveLlmConfig()
        assert resolved is not None
        assert resolved.apiBase == "https://api.deepseek.com/v1"
        assert resolved.model == "deepseek-chat"

        # 3. 切回内置免 Key 引擎并清理测试 Key，不污染后续测试
        builtinResp = client.post("/api/llm/activate/builtin")
        assert builtinResp.status_code == 200
        assert builtinResp.json()["usingExternalLlm"] is False

        clearResp = client.delete("/api/llm/config/deepseek")
        assert clearResp.status_code == 200
        dsAfter = next(p for p in clearResp.json()["providers"] if p["providerId"] == "deepseek")
        assert dsAfter["hasApiKey"] is False
