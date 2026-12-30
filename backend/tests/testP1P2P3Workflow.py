"""P1 + P2 + P3 端到端最优解全链路真机测试

覆盖：
- P1：真实 BGM 音频上传入库 + 审片室局部微调重渲（改台词/换版式/换真 BGM）+ 排期一键下载标准 ZIP 发布包
- P2：账号绑定专属主播形象图 + 多引擎角色替换（含 ComfyUI SAM2+Wan-VACE 锁商品工作流）+ 本地主播口播复刻入 5 桶
- P3：AI 联网搜索配置脱敏 + 公开语料爆品与痛点交叉统计 + 一键采纳入单品项目池
"""

import io
from pathlib import Path
import subprocess
import tempfile
import uuid
import zipfile

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw

from app.core.config import settings
from app.core.database import SessionLocal
from app.main import app
from app.models.entities import AccountProfile, Product, VideoVariant


def _makeWavBytes(durationSec: float = 3.5) -> bytes:
    """用本机 FFmpeg 生成标准带旋律感 WAV 音频字节作为真实 BGM 样本"""
    with tempfile.TemporaryDirectory(prefix="merchflow_bgm_test_") as tmp:
        outWav = Path(tmp) / "testBgm.wav"
        proc = subprocess.run(
            [
                settings.ffmpegBin,
                "-y",
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=523:sample_rate=44100:duration={durationSec}",
                str(outWav),
            ],
            capture_output=True,
            text=True,
            timeout=15,
        )
        assert proc.returncode == 0 and outWav.exists()
        return outWav.read_bytes()


def _makeAvatarPngBytes() -> bytes:
    """用 Pillow 生成一张主播肖像测试图"""
    im = Image.new("RGB", (540, 960), (242, 238, 232))
    draw = ImageDraw.Draw(im)
    draw.ellipse((150, 180, 390, 420), fill=(235, 195, 165), outline=(120, 80, 60), width=4)
    draw.rounded_rectangle((110, 430, 430, 860), radius=40, fill=(234, 88, 12))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def testP1BgmLibraryTweakRerenderAndScheduleZip() -> None:
    """真机验证 P1：真实 BGM 曲库 + 审片局部微调重渲 + 排期一键下载标准 ZIP 发布包"""
    with TestClient(app) as client:
        # 1. 上传真实 WAV BGM 入曲库
        bgmBytes = _makeWavBytes(3.5)
        bgmName = f"实测热卖节拍_{uuid.uuid4().hex[:4]}"
        upResp = client.post(
            "/api/v2/bgm/upload",
            data={"name": bgmName, "category": "upbeat", "setAsDefault": "true"},
            files={"file": ("hot_beat.wav", bgmBytes, "audio/wav")},
        )
        assert upResp.status_code == 200
        bgm = upResp.json()
        assert bgm["durationSec"] >= 3.0
        assert bgm["isDefault"] == 1

        # 2. 创建一条测试变体并执行审片局部微调重渲（指定刚上传的真实 BGM + 切版式 + 改台词）
        with SessionLocal() as db:
            prod = db.query(Product).first()
            acc = db.query(AccountProfile).first()
            assert prod is not None and acc is not None
            v = VideoVariant(
                trackingCode=f"TW-{uuid.uuid4().hex[:4].upper()}",
                productId=prod.id,
                accountId=acc.id,
                title="P1 局部微调验证视频",
                styleTag="P1测试",
                templateId="hookTopBarV2",
                combinationHash=f"tw_{uuid.uuid4().hex[:8]}",
                clipIds=[],
                perturbConfig={"speedFactor": 1.02, "zoomFactor": 1.04, "brightness": 0.01, "saturation": 1.04},
                scenesDsl={"scenes": [{"role": "hook", "headline": "原标题", "badgeText": "推荐", "narration": "旧口播内容测试", "durationSec": 3.0}]},
                publishCaption="原发布标题",
                publishHashtags=["居家好物"],
                renderStatus="queued",
                reviewStatus="pending",
            )
            db.add(v)
            db.commit()
            vid = v.id

        tweakResp = client.post(
            f"/api/v2/variants/{vid}/tweakAndRerender",
            json={
                "publishCaption": "局部微调后的高点击标题",
                "templateId": "cleanFullScreenV2",
                "bgmTrackId": bgm["id"],
                "scenes": [
                    {
                        "role": "hook",
                        "headline": "微调爆款钩子",
                        "badgeText": "实测",
                        "narration": "经过审片室局部微调后的新口播，节奏更利落更有代入感！",
                        "durationSec": 3.2,
                    },
                    {
                        "role": "cta",
                        "headline": "点击左下角入手",
                        "badgeText": "限时价",
                        "narration": "趁今天活动价还在，点击左下角同款链接直接带回家吧。",
                        "durationSec": 3.0,
                    },
                ],
                "fastPreview": True,
            },
        )
        assert tweakResp.status_code == 200
        twData = tweakResp.json()
        assert twData["templateId"] == "cleanFullScreenV2"
        assert bgmName in twData["ffmpegCommand"]
        assert twData["harnessScore"] >= 75.0
        assert twData["reviewStatus"] == "pending"

        # 3. 过审 -> 自动错峰排期 -> 一键下载 ZIP 发布包并解压验证内部文件结构
        rev = client.post(f"/api/v2/variants/{vid}/review", json={"reviewStatus": "approved", "reviewNote": "P1 过审"})
        assert rev.status_code == 200
        fill = client.post("/api/v2/schedule/autoFill", json={"days": 7})
        assert fill.status_code == 200

        zipResp = client.get("/api/v2/schedule/exportZip")
        assert zipResp.status_code == 200
        assert zipResp.headers["content-type"] == "application/zip"
        with zipfile.ZipFile(io.BytesIO(zipResp.content)) as zf:
            names = zf.namelist()
            assert any(n.endswith(".mp4") for n in names)
            assert any(n.endswith("发布文案与标签.txt") for n in names)
            assert any(n.endswith("manifest.json") for n in names)

        # 清理测试 BGM
        delResp = client.delete(f"/api/v2/bgm/{bgm['id']}")
        assert delResp.status_code == 200


def testP2AccountAvatarAndCharacterSwapGeneration() -> None:
    """真机验证 P2：账号上传主播形象图 + 5 引擎列表与 ComfyUI 锁商品工作流 + 主播复刻镜头入桶"""
    with TestClient(app) as client:
        accs = client.get("/api/v2/accounts").json()
        prods = client.get("/api/products").json()
        assert len(accs) >= 1 and len(prods) >= 1
        accId = accs[0]["id"]
        prodId = prods[0]["id"]

        # 1. 上传账号专属主播形象图
        avResp = client.post(
            f"/api/v2/accounts/{accId}/avatar",
            files={"file": ("anchor.png", _makeAvatarPngBytes(), "image/png")},
        )
        assert avResp.status_code == 200
        assert avResp.json()["avatarUrl"].startswith("/media/avatars/")

        # 2. 检查角色替换 5 大引擎及 ComfyUI SAM2 锁商品 JSON
        provResp = client.get("/api/videoModels/characterSwap/providers")
        assert provResp.status_code == 200
        provData = provResp.json()
        assert len(provData["providers"]) == 5
        assert provData["comfyWorkflowTemplate"]["5"]["inputs"]["operation"] == "subtract"

        # 3. 真机生成专属主播开场复刻 MP4 镜头并自动入 hook 桶
        genResp = client.post(
            "/api/videoModels/characterSwap/generate",
            json={
                "productId": prodId,
                "accountId": accId,
                "bucketType": "hook",
                "mode": "lipSync",
                "narration": "姐妹们听我说！这款实测真香，今天限时福利别错过！",
                "providerId": "localAvatarAnchor",
            },
        )
        assert genResp.status_code == 200
        body = genResp.json()
        assert body["ok"] is True
        assert body["clip"]["bucketType"] == "hook"
        assert body["clip"]["assetType"] == "video"
        assert body["clip"]["durationSec"] >= 2.0


def testP3TrendDiscoveryAndAdoptToProductPool() -> None:
    """真机验证 P3：多厂商搜索预设 + 公开语料爆品与痛点交叉统计 + 一键采纳入单品项目池"""
    with TestClient(app) as client:
        sp = client.get("/api/v2/discovery/providers")
        assert sp.status_code == 200
        assert len(sp.json()["providers"]) == 4

        corpus = (
            "1. 夏季无线便携高速小风扇 39.9元 实测风力超大，彻底解决传统小风扇太吵、噪音大、续航短的问题，通勤必备。\n\n"
            "2. 迷你冰敷挂脖风扇 49元 网友吐槽老款容易夹头发、续航短，新款无叶防夹发设计超省心。\n\n"
            "3. 桌面静音折叠小风扇 29.9元 办公室实测不占地方，再也不怕传统款式噪音大和难清洗。"
        )
        runResp = client.post(
            "/api/v2/discovery/run",
            json={
                "category": "个护小家电",
                "keyword": "夏季便携降温小风扇",
                "priceMin": 19,
                "priceMax": 69,
                "manualCorpus": corpus,
            },
        )
        assert runResp.status_code == 200
        run = runResp.json()
        assert run["sourceCount"] >= 3
        assert len(run["candidates"]) >= 2
        assert len(run["painPointStats"]) >= 1
        assert any(p["painPoint"] in {"噪音大", "续航短", "太吵", "夹头发", "难清洗"} for p in run["painPointStats"])

        # 一键采纳首条候选爆品进单品项目池
        first = run["candidates"][0]
        adoptResp = client.post(
            "/api/v2/discovery/adopt",
            json={
                "title": f"{first['title']}_{uuid.uuid4().hex[:3]}",
                "category": "个护小家电",
                "price": first["estimatedPrice"],
                "commissionRate": 28.0,
                "sellingPoints": first["sellingPoints"],
                "corePainPoint": first["corePainPoint"],
                "hookSample": first["hookSample"],
            },
        )
        assert adoptResp.status_code == 200
        ad = adoptResp.json()
        assert ad["adopted"] is True
        assert ad["productId"].startswith("prd_")
        assert ad["breakdownId"] is not None
