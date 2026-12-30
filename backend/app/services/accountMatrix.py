"""V2 核心服务：带货账号矩阵与专属人设/语音/黄金时段管理"""

from pathlib import Path
import uuid
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.entities import AccountProfile
from app.models.v2Schemas import AccountCreateRequest
from app.services.assetLibrary import ALLOWED_IMAGE_EXTS


# 首次启动默认预置 3 个真实电商带货矩阵账号（差异化人设、语音与错峰时段）
SEED_ACCOUNTS: list[dict] = [
    {
        "name": "居家省钱妈咪号",
        "niche": "居家百货 / 厨房好物",
        "personaPrompt": "接地气宝妈自用分享口吻，开头直击做家务痛点，强调省钱省事、性价比拉满、绝不踩智商税。",
        "ttsProviderId": "mimo",
        "ttsModel": "mimo-v2.5-tts",
        "ttsVoice": "冰糖",
        "ttsDesignPrompt": "热情亲切的年轻宝妈分享口吻，语速轻快、生活感强",
        "defaultTemplate": "hookTopBarV2",
        "dailyTarget": 3,
        "timeSlots": ["11:30", "18:00", "21:00"],
        "cooldownHours": 24,
    },
    {
        "name": "百元硬核避坑号",
        "niche": "厨房小电 / 数码实用",
        "personaPrompt": "硬核直男实测口吻，偏好低价与高价对比实测，用具体数字和实操细节说话，节奏干脆不废话。",
        "ttsProviderId": "mimo",
        "ttsModel": "mimo-v2.5-tts",
        "ttsVoice": "白桦",
        "ttsDesignPrompt": "沉稳干脆的男性测评主播，咬字有力、节奏紧凑",
        "defaultTemplate": "beforeAfterSplitV2",
        "dailyTarget": 2,
        "timeSlots": ["12:30", "20:30"],
        "cooldownHours": 24,
    },
    {
        "name": "极简生活种草号",
        "niche": "收纳整理 / 提升幸福感",
        "personaPrompt": "温柔高质感生活方式安利口吻，强调桌面/居家颜值提升和日常小确幸，语气温和有信任感。",
        "ttsProviderId": "mimo",
        "ttsModel": "mimo-v2.5-tts",
        "ttsVoice": "茉莉",
        "ttsDesignPrompt": "温婉知性的生活方式博主，温柔自然、治愈有亲和力",
        "defaultTemplate": "cleanFullScreenV2",
        "dailyTarget": 2,
        "timeSlots": ["09:00", "19:30"],
        "cooldownHours": 24,
    },
]


def seedInitialAccounts(db: Session) -> None:
    """首次启动时写入 3 个默认矩阵带货账号"""
    exists = db.execute(select(AccountProfile.id).limit(1)).first()
    if exists:
        return
    for item in SEED_ACCOUNTS:
        db.add(AccountProfile(**item))
    db.commit()


def listAccounts(db: Session) -> list[AccountProfile]:
    """查询全部账号矩阵配置"""
    return list(db.scalars(select(AccountProfile).order_by(desc(AccountProfile.createdAt))).all())


def createAccount(db: Session, req: AccountCreateRequest) -> AccountProfile:
    """新建带货账号"""
    acc = AccountProfile(
        name=req.name.strip(),
        niche=req.niche.strip(),
        personaPrompt=req.personaPrompt.strip(),
        ttsProviderId=req.ttsProviderId,
        ttsModel=req.ttsModel,
        ttsVoice=req.ttsVoice,
        ttsDesignPrompt=req.ttsDesignPrompt.strip(),
        defaultTemplate=req.defaultTemplate,
        dailyTarget=req.dailyTarget,
        timeSlots=req.timeSlots or ["11:30", "18:00", "21:00"],
        cooldownHours=req.cooldownHours,
        enabled=1,
    )
    db.add(acc)
    db.commit()
    db.refresh(acc)
    return acc


def updateAccount(db: Session, accountId: str, req: AccountCreateRequest) -> AccountProfile | None:
    """更新带货账号人设、绑定的语音厂商/音色及排期时段"""
    acc = db.get(AccountProfile, accountId)
    if not acc:
        return None
    acc.name = req.name.strip()
    acc.niche = req.niche.strip()
    acc.personaPrompt = req.personaPrompt.strip()
    acc.ttsProviderId = req.ttsProviderId
    acc.ttsModel = req.ttsModel
    acc.ttsVoice = req.ttsVoice
    acc.ttsDesignPrompt = req.ttsDesignPrompt.strip()
    acc.defaultTemplate = req.defaultTemplate
    acc.dailyTarget = req.dailyTarget
    acc.timeSlots = req.timeSlots or ["11:30", "18:00", "21:00"]
    acc.cooldownHours = req.cooldownHours
    db.commit()
    db.refresh(acc)
    return acc


def toggleAccount(db: Session, accountId: str) -> AccountProfile | None:
    """启停账号"""
    acc = db.get(AccountProfile, accountId)
    if not acc:
        return None
    acc.enabled = 0 if acc.enabled == 1 else 1
    db.commit()
    db.refresh(acc)
    return acc


def deleteAccount(db: Session, accountId: str) -> bool:
    """删除账号"""
    acc = db.get(AccountProfile, accountId)
    if not acc:
        return False
    db.delete(acc)
    db.commit()
    return True


def uploadAccountAvatar(
    db: Session,
    accountId: str,
    originalFilename: str,
    contentBytes: bytes,
) -> AccountProfile:
    """P2：上传并绑定账号专属主播参考形象图（JPG/PNG/WEBP）"""
    acc = db.get(AccountProfile, accountId)
    if not acc:
        raise ValueError(f"账号不存在: {accountId}")
    ext = Path(originalFilename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise ValueError("主播形象图仅支持 JPG / PNG / WEBP 格式")

    settings.ensureDirectories()
    avatarDir = settings.mediaDir / "avatars"
    avatarDir.mkdir(parents=True, exist_ok=True)
    storedName = f"{accountId}_{uuid.uuid4().hex[:8]}{ext}"
    targetPath = avatarDir / storedName
    targetPath.write_bytes(contentBytes)

    if acc.avatarPath and Path(acc.avatarPath).exists():
        Path(acc.avatarPath).unlink(missing_ok=True)
    acc.avatarPath = str(targetPath)
    acc.avatarUrl = f"/media/avatars/{storedName}"
    db.commit()
    db.refresh(acc)
    return acc
