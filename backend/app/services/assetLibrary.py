"""商品实拍素材资产库管理服务

支持上传真实商品实拍视频（MP4/MOV/WEBM）与高清图片（JPG/PNG/WEBP），
自动提取元数据与缩略图，供纯 FFmpeg 渲染引擎直接混剪。
"""

import json
from pathlib import Path
import shutil
import subprocess
import uuid

from PIL import Image
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import MediaAsset, Product


ALLOWED_VIDEO_EXTS = {".mp4", ".mov", ".webm", ".mkv"}
ALLOWED_IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _probeVideoMeta(filePath: Path) -> tuple[float, str]:
    """用 ffprobe 提取上传视频的时长和分辨率"""
    ffprobePath = shutil.which(settings.ffprobeBin)
    if not ffprobePath:
        return 0.0, ""
    try:
        res = subprocess.run(
            [
                ffprobePath,
                "-v",
                "quiet",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(filePath),
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if res.returncode == 0 and res.stdout:
            info = json.loads(res.stdout)
            duration = round(float(info.get("format", {}).get("duration", 0.0)), 2)
            vStream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), None)
            resolution = f"{vStream.get('width', 0)}x{vStream.get('height', 0)}" if vStream else ""
            return duration, resolution
    except Exception:
        pass
    return 0.0, ""


def _extractVideoThumb(videoPath: Path, thumbPath: Path) -> bool:
    """抽取上传实拍视频的首秒缩略图"""
    res = subprocess.run(
        [
            settings.ffmpegBin,
            "-y",
            "-ss",
            "0.2",
            "-i",
            str(videoPath),
            "-vframes",
            "1",
            "-q:v",
            "3",
            str(thumbPath),
        ],
        capture_output=True,
        text=True,
        timeout=15,
    )
    return res.returncode == 0 and thumbPath.exists()


def saveUploadedMediaAsset(
    db: Session,
    productId: str,
    originalFilename: str,
    contentBytes: bytes,
) -> MediaAsset:
    """校验、落盘并索引上传的商品实拍视频或图片素材"""
    product = db.get(Product, productId)
    if not product:
        raise ValueError(f"关联商品不存在: {productId}")

    ext = Path(originalFilename).suffix.lower()
    if ext in ALLOWED_VIDEO_EXTS:
        assetType = "video"
    elif ext in ALLOWED_IMAGE_EXTS:
        assetType = "image"
    else:
        raise ValueError("仅支持上传 MP4/MOV/WEBM 视频或 JPG/PNG/WEBP 图片素材")

    uploadDir = settings.mediaDir / "uploads"
    thumbDir = settings.mediaDir / "covers"
    uploadDir.mkdir(parents=True, exist_ok=True)
    thumbDir.mkdir(parents=True, exist_ok=True)

    storedName = f"{productId}_{uuid.uuid4().hex[:8]}{ext}"
    targetPath = uploadDir / storedName
    targetPath.write_bytes(contentBytes)
    fileSizeKb = round(len(contentBytes) / 1024.0, 1)

    durationSec = 0.0
    resolution = ""
    thumbUrl: str | None = None

    if assetType == "video":
        durationSec, resolution = _probeVideoMeta(targetPath)
        thumbName = f"thumb_{targetPath.stem}.jpg"
        thumbPath = thumbDir / thumbName
        if _extractVideoThumb(targetPath, thumbPath):
            thumbUrl = f"/media/covers/{thumbName}"
    else:
        try:
            with Image.open(targetPath) as img:
                resolution = f"{img.width}x{img.height}"
        except Exception:
            resolution = "unknown"
        thumbUrl = f"/media/uploads/{storedName}"

    asset = MediaAsset(
        productId=productId,
        fileName=originalFilename,
        assetType=assetType,
        filePath=str(targetPath),
        mediaUrl=f"/media/uploads/{storedName}",
        thumbUrl=thumbUrl,
        durationSec=durationSec,
        resolution=resolution,
        fileSizeKb=fileSizeKb,
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return asset


def listMediaAssets(db: Session, productId: str | None = None) -> list[MediaAsset]:
    """按商品筛选查询实拍素材资产"""
    stmt = select(MediaAsset)
    if productId:
        stmt = stmt.where(MediaAsset.productId == productId)
    stmt = stmt.order_by(desc(MediaAsset.createdAt))
    return list(db.scalars(stmt).all())


def deleteMediaAsset(db: Session, assetId: str) -> bool:
    """删除素材记录并清理磁盘文件"""
    asset = db.get(MediaAsset, assetId)
    if not asset:
        return False
    filePath = Path(asset.filePath)
    if filePath.exists():
        filePath.unlink(missing_ok=True)
    db.delete(asset)
    db.commit()
    return True
