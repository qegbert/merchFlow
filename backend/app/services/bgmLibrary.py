"""P1 核心服务：真实带货 BGM 音频曲库管理（上传 MP3/WAV/M4A/AAC、ffprobe 测时长、设为默认）"""

from pathlib import Path
import subprocess
import uuid

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import BgmTrack

ALLOWED_AUDIO_EXTS = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg"}


def _probeAudioDurationSec(audioPath: Path) -> float:
    """通过 ffprobe 获取音频真实时长（秒）"""
    try:
        proc = subprocess.run(
            [
                settings.ffprobeBin,
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(audioPath),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return round(float(proc.stdout.strip()), 2)
    except Exception:
        pass
    return 0.0


def listBgmTracks(db: Session) -> list[BgmTrack]:
    """列出曲库中全部真实背景音乐（默认曲目优先）"""
    return list(
        db.scalars(
            select(BgmTrack).order_by(desc(BgmTrack.isDefault), desc(BgmTrack.createdAt))
        ).all()
    )


def uploadBgmTrack(
    db: Session,
    originalFilename: str,
    contentBytes: bytes,
    name: str = "",
    category: str = "upbeat",
    setAsDefault: bool = False,
) -> BgmTrack:
    """上传真实带货 BGM 音频并入库"""
    ext = Path(originalFilename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTS:
        raise ValueError("仅支持 MP3 / WAV / M4A / AAC / FLAC / OGG 格式音频文件")

    settings.ensureDirectories()
    bgmDir = settings.mediaDir / "bgm"
    bgmDir.mkdir(parents=True, exist_ok=True)

    storedName = f"bgm_{uuid.uuid4().hex[:10]}{ext}"
    targetPath = bgmDir / storedName
    targetPath.write_bytes(contentBytes)

    durationSec = _probeAudioDurationSec(targetPath)
    sizeKb = round(len(contentBytes) / 1024.0, 1)
    displayName = name.strip() or Path(originalFilename).stem[:60]

    # 若尚无曲目或要求设为默认，则自动设为默认 BGM
    existingAny = db.scalars(select(BgmTrack.id).limit(1)).first()
    shouldBeDefault = setAsDefault or (existingAny is None)
    if shouldBeDefault:
        for row in db.scalars(select(BgmTrack).where(BgmTrack.isDefault == 1)).all():
            row.isDefault = 0

    track = BgmTrack(
        name=displayName,
        category=category or "upbeat",
        fileName=originalFilename,
        filePath=str(targetPath),
        mediaUrl=f"/media/bgm/{storedName}",
        durationSec=durationSec,
        fileSizeKb=sizeKb,
        isDefault=1 if shouldBeDefault else 0,
    )
    db.add(track)
    db.commit()
    db.refresh(track)
    return track


def setDefaultBgmTrack(db: Session, trackId: str) -> BgmTrack | None:
    """设置默认真实 BGM 曲目"""
    target = db.get(BgmTrack, trackId)
    if not target:
        return None
    for row in db.scalars(select(BgmTrack).where(BgmTrack.isDefault == 1)).all():
        row.isDefault = 0
    target.isDefault = 1
    db.commit()
    db.refresh(target)
    return target


def deleteBgmTrack(db: Session, trackId: str) -> bool:
    """删除 BGM 曲目与磁盘文件"""
    target = db.get(BgmTrack, trackId)
    if not target:
        return False
    p = Path(target.filePath)
    if p.exists():
        p.unlink(missing_ok=True)
    db.delete(target)
    db.commit()
    return True


def resolveBgmTrackPath(db: Session, bgmTrackId: str | None = None) -> tuple[Path | None, str]:
    """解析渲染应使用的真实 BGM 磁盘路径与显示名称

    - 显式传 'synth'：强制使用内置合成节奏轨
    - 显式传具体 bgmTrackId：优先使用该曲目
    - 未传或传 'auto'：若曲库存在默认真实 BGM 则自动启用，否则优雅回退内置合成音轨
    """
    if bgmTrackId == "synth":
        return None, "内置合成节拍"
    if bgmTrackId and bgmTrackId != "auto":
        row = db.get(BgmTrack, bgmTrackId)
        if row and Path(row.filePath).exists():
            return Path(row.filePath), row.name
    defaultRow = db.scalars(
        select(BgmTrack).where(BgmTrack.isDefault == 1).limit(1)
    ).first()
    if defaultRow and Path(defaultRow.filePath).exists():
        return Path(defaultRow.filePath), defaultRow.name
    return None, "内置合成节拍"
