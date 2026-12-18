"""应用全局配置模块

通过环境变量与默认值管理存储路径、数据库地址、大模型路由和 FFmpeg 渲染参数。
"""

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# 后端根目录与项目根目录
BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class AppSettings(BaseSettings):
    """MerchFlow 后端运行配置"""

    model_config = SettingsConfigDict(
        env_prefix="MERCHFLOW_",
        env_file=".env",
        extra="ignore",
    )

    appName: str = "MerchFlow"
    appVersion: str = "0.1.0"
    apiPrefix: str = "/api"
    databaseUrl: str = f"sqlite:///{BACKEND_DIR / 'data' / 'merchFlow.db'}"
    dataDir: Path = BACKEND_DIR / "data"
    mediaDir: Path = BACKEND_DIR / "data" / "media"
    frontendDistDir: Path = PROJECT_ROOT / "frontend" / "dist"

    # 可选的大模型环境变量配置（指定厂商后只需填 API Key 即可自动匹配默认地址与模型）
    llmProvider: str = ""
    llmApiBase: str = ""
    llmApiKey: str = ""
    llmModel: str = ""

    # 可选的小米 MiMo-TTS 语音合成配置（优先读取数据库可视化配置，其次读取环境变量）
    mimoApiBase: str = "https://api.xiaomimimo.com/v1/chat/completions"
    mimoApiKey: str = ""

    # 纯 FFmpeg 渲染默认参数
    ffmpegBin: str = "ffmpeg"
    ffprobeBin: str = "ffprobe"
    maxRenderConcurrency: int = 2
    defaultVideoWidth: int = 1080
    defaultVideoHeight: int = 1920
    defaultVideoFps: int = 30
    preferHardwareEncoder: bool = True

    def ensureDirectories(self) -> None:
        """确保数据与媒体产出目录存在"""
        self.dataDir.mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "uploads").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "renders").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "covers").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "previews").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "voiceSamples").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "clips").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "exports").mkdir(parents=True, exist_ok=True)
        (self.mediaDir / "temp").mkdir(parents=True, exist_ok=True)


settings = AppSettings()
