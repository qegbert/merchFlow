"""爆款素材拆解与 AI 脚本批量裂变 API 路由"""

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import ReferenceBreakdown, ScriptVariant
from app.models.schemas import (
    BreakdownRequest,
    BreakdownResponse,
    ScriptGenerateRequest,
    ScriptUpdateRequest,
    ScriptVariantResponse,
)
from app.services.viralLab import (
    analyzeReferenceMaterial,
    analyzeReferenceVideo,
    generateScriptVariants,
    listBreakdowns,
    listScripts,
    sanitizeComplianceText,
)

router = APIRouter(prefix="/viral", tags=["爆款实验室"])


@router.get("/breakdowns", response_model=list[BreakdownResponse])
def getBreakdowns(
    productId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[ReferenceBreakdown]:
    """查询历史爆款拆解记录"""
    return listBreakdowns(db, productId)


@router.post("/breakdown", response_model=BreakdownResponse)
async def createBreakdown(
    req: BreakdownRequest,
    db: Session = Depends(getDb),
) -> ReferenceBreakdown:
    """对参考爆款口播文本执行四段式结构拆解"""
    try:
        return await analyzeReferenceMaterial(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/breakdownVideo", response_model=BreakdownResponse)
async def uploadReferenceVideoBreakdown(
    productId: str = Form(...),
    hintTranscript: str = Form(default=""),
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> ReferenceBreakdown:
    """上传对标爆款视频/音频，自动抽取音轨、探测 FFmpeg 镜头切点、尝试 ASR 转写并完成四段式拆解"""
    rawBytes = await file.read()
    if not rawBytes:
        raise HTTPException(status_code=400, detail="上传的参考视频不能为空")
    try:
        return await analyzeReferenceVideo(
            db=db,
            productId=productId,
            fileName=file.filename or "reference.mp4",
            fileBytes=rawBytes,
            hintTranscript=hintTranscript,
        )
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/scripts", response_model=list[ScriptVariantResponse])
def getScripts(
    productId: str | None = Query(default=None),
    db: Session = Depends(getDb),
) -> list[ScriptVariant]:
    """查询已裂变生成的带货脚本列表"""
    return listScripts(db, productId)


@router.post("/scripts/generate", response_model=list[ScriptVariantResponse])
async def createScriptVariants(
    req: ScriptGenerateRequest,
    db: Session = Depends(getDb),
) -> list[ScriptVariant]:
    """一键批量裂变多风格带货脚本与声明式分镜 DSL"""
    try:
        return await generateScriptVariants(db, req)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.put("/scripts/{scriptId}", response_model=ScriptVariantResponse)
def updateScriptVariant(
    scriptId: str,
    req: ScriptUpdateRequest,
    db: Session = Depends(getDb),
) -> ScriptVariant:
    """人工微调脚本标题或分镜 DSL，并重新执行违禁词扫描"""
    variant = db.get(ScriptVariant, scriptId)
    if not variant:
        raise HTTPException(status_code=404, detail="脚本不存在")

    dslData = req.scenesDsl.model_dump()
    allFixes: list[dict] = []
    totalSec = 0.0
    for scene in dslData.get("scenes", []):
        sanitized, fixes = sanitizeComplianceText(scene.get("narration", ""))
        scene["narration"] = sanitized
        allFixes.extend(fixes)
        totalSec += float(scene.get("durationSec", 3.5))

    if req.title:
        variant.title = req.title
    variant.scenesDsl = dslData
    variant.estimatedDurationSec = round(totalSec, 1)
    variant.complianceStatus = "fixed" if allFixes else "passed"
    variant.complianceFixes = allFixes
    db.commit()
    db.refresh(variant)
    return variant
