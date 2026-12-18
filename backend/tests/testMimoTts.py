"""小米 MiMo-TTS 协议规范构造、脱敏保存与模型切换单元测试"""

from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.providers.ttsProvider import buildMimoTtsPayload


def testBuildMimoPayloadsConformToOfficialSpec(tmp_path: Path) -> None:
    """校验 mimo-v2.5-tts / voicedesign / voiceclone 三款模型的请求体严格符合官方文档"""
    # 1. 预置音色模型
    p1 = buildMimoTtsPayload(text="测试带货口播", model="mimo-v2.5-tts", voice="冰糖", audioFormat="wav")
    assert p1["model"] == "mimo-v2.5-tts"
    assert p1["messages"] == [{"role": "assistant", "content": "测试带货口播"}]
    assert p1["audio"] == {"format": "wav", "voice": "冰糖"}

    # 2. 音色设计模型（必须包含 user 描述，且绝不包含 audio.voice）
    p2 = buildMimoTtsPayload(
        text="测试音色设计",
        model="mimo-v2.5-tts-voicedesign",
        voice="冰糖",
        voiceDesignPrompt="热情电商主播女声",
        optimizeTextPreview=True,
        audioFormat="mp3",
    )
    assert p2["messages"][0] == {"role": "user", "content": "热情电商主播女声"}
    assert p2["messages"][1] == {"role": "assistant", "content": "测试音色设计"}
    assert "voice" not in p2["audio"]
    assert p2["audio"]["optimize_text_preview"] is True
    assert p2["audio"]["format"] == "mp3"

    # 3. 声音克隆模型（将样本文件转 base64 放入 audio.voice）
    sampleFile = tmp_path / "voice.wav"
    sampleFile.write_bytes(b"RIFFdemo")
    p3 = buildMimoTtsPayload(
        text="测试克隆音色",
        model="mimo-v2.5-tts-voiceclone",
        voiceCloneSamplePath=str(sampleFile),
    )
    assert p3["audio"]["voice"] == "UklGRmRlbW8="
    assert p3["messages"] == [{"role": "assistant", "content": "测试克隆音色"}]


def testTtsConfigApiMasksApiKeyAndPreservesState() -> None:
    """校验 /api/tts/config 接口保存、脱敏与模型切换且不泄露完整明文密钥"""
    with TestClient(app) as client:
        # 备份原有配置状态，避免覆盖用户已配置密钥
        before = client.get("/api/tts/config").json()
        assert len(before["mimoVoices"]) == 9
        assert len(before["mimoModels"]) == 3

        if not before["hasApiKey"]:
            saved = client.put(
                "/api/tts/config",
                json={
                    "apiKey": "sk-mimo-unit-test-secret-9988",
                    "model": "mimo-v2.5-tts-voicedesign",
                    "voice": "茉莉",
                    "voiceDesignPrompt": "知性种草女声",
                    "optimizeTextPreview": True,
                    "audioFormat": "wav",
                },
            )
            assert saved.status_code == 200
            body = saved.json()
            assert body["hasApiKey"] is True
            assert body["maskedApiKey"] == "sk-mi****9988"
            assert "secret-9988" not in str(body)
            assert body["model"] == "mimo-v2.5-tts-voicedesign"
            # 清理测试假密钥
            cleared = client.delete("/api/tts/config/key")
            assert cleared.status_code == 200
            assert cleared.json()["hasApiKey"] is False
