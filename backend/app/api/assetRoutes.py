"""商品实拍视频与图片素材库 API 路由"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import MediaAsset
from app.models.schemas import MediaAssetResponse
from app.services.assetLibrary import deleteMediaAsset, listMediaAssets, saveUploadedMediaAsset

router = APIRouter(prefix="/assets", tags=["实拍素材库"])


@router.get("", response_model=list[MediaAssetResponse])
def getMediaAssets(
    productId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[MediaAsset]:
    """按商品筛选查询实拍视频/图片素材列表"""
    return listMediaAssets(db, productId=productId)


@router.post("/upload", response_model=MediaAssetResponse)
async def uploadMediaAsset(
    productId: str = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> MediaAsset:
    """上传商品实拍视频（MP4/MOV/WEBM）或实拍高清图（JPG/PNG/WEBP）"""
    rawBytes = await file.read()
    if not rawBytes:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    try:
        return saveUploadedMediaAsset(
            db=db,
            productId=productId,
            originalFilename=file.filename or "asset.png",
            contentBytes=rawBytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{assetId}")
def removeMediaAsset(assetId: str, db: Session = Depends(getDb)) -> dict:
    """删除指定实拍素材"""
    ok = deleteMediaAsset(db, assetId)
    if not ok:
        raise HTTPException(status_code=404, detail="素材不存在")
    return {"deleted": True, "assetId": assetId}
