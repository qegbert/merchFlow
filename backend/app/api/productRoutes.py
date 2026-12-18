"""选品池与多因子评分 API 路由"""

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy.orm import Session

from app.core.database import getDb
from app.models.entities import Product
from app.models.schemas import (
    CsvImportResponse,
    ProductCreateRequest,
    ProductResponse,
    ScoringWeights,
)
from app.services.productPool import (
    createProduct,
    importProductsFromCsv,
    listProducts,
    recalculateAllScores,
)

router = APIRouter(prefix="/products", tags=["选品中心"])


@router.get("", response_model=list[ProductResponse])
def getProducts(
    category: str | None = Query(default=None),
    minCommission: float | None = Query(default=None),
    maxReturnRate: float | None = Query(default=None),
    onlyWithViral: bool = Query(default=False),
    db: Session = Depends(getDb),
) -> list[Product]:
    """多维筛选并获取选品列表"""
    return listProducts(
        db=db,
        category=category,
        minCommission=minCommission,
        maxReturnRate=maxReturnRate,
        onlyWithViral=onlyWithViral,
    )


@router.post("", response_model=ProductResponse)
def addProduct(req: ProductCreateRequest, db: Session = Depends(getDb)) -> Product:
    """手动录入单个商品并自动评分"""
    return createProduct(db, req)


@router.post("/recalculate", response_model=list[ProductResponse])
def recalculateProductScores(weights: ScoringWeights, db: Session = Depends(getDb)) -> list[Product]:
    """按最新多因子权重重新计算全部商品综合推荐分"""
    return recalculateAllScores(db, weights)


@router.post("/importCsv", response_model=CsvImportResponse)
async def uploadProductsCsv(
    file: UploadFile = File(...),
    db: Session = Depends(getDb),
) -> CsvImportResponse:
    """上传 CSV 商品榜并批量入库打分"""
    rawBytes = await file.read()
    try:
        csvText = rawBytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        csvText = rawBytes.decode("gbk", errors="ignore")

    created = importProductsFromCsv(db, csvText)
    if not created:
        raise HTTPException(status_code=400, detail="CSV 中未解析到有效商品行，请确认包含 title 或 商品名称 列")
    return CsvImportResponse(
        importedCount=len(created),
        products=[ProductResponse.model_validate(item) for item in created],
    )


@router.delete("/{productId}")
def deleteProduct(productId: str, db: Session = Depends(getDb)) -> dict:
    """删除指定商品"""
    product = db.get(Product, productId)
    if not product:
        raise HTTPException(status_code=404, detail="商品不存在")
    db.delete(product)
    db.commit()
    return {"deleted": True, "productId": productId}
