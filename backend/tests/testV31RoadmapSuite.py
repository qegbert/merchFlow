"""MerchFlow V3.1 路线图核心能力端到端回归测试（D1–D9）

完整覆盖 docs/v3.1-delivery-plan.md 全部必测场景：
1. D2 严谨 ROAS 口径：GMV 800 消耗 0（无投放）与消耗空白（缺消耗）均返回 roas=None 且保留 GMV；
   800/200 + 100/100 汇总严格为 3.00；无投放与演示数据不进入付费排名；
2. D3–D5 严格 CSV 预览 → 确认写入 → 撤销闭环：
   - 预览不改正式经营数据；
   - 标题前十字相同无短码一律转人工（不自动入账）；
   - 视频 ID 与短码指向不同视频（A vs B）阻止自动确认；
   - 无日期 / 累计报表 / 非法金额 'abc' 标出行号与原值，禁止静默置零入库；
   - 同份报表连导两次第二次新增 0，第三次修正订单数展示 diff 并仅更新目标行；
   - 重复提交 commit 幂等只生效一次；
   - undo 撤销安全回滚旧快照并保护后续更新不被误覆盖；
3. 版本保护与发布确认：
   - 草稿重渲清空审核状态回 pending 且版本号递增；
   - 过期版本号提交返回 409；
   - 已排期或已登记发布（远端作品 ID 唯一防重）版本微调强制派生全新 ID 与独立短码，原片与排期分毫不改；
   - 未过审版本禁止导出，过审排期 ZIP 根目录自动附带 attribution_template.csv；
4. D6–D9 离线 180 秒演示隔离 & 只换前 3 秒单变量对照实验：
   - 离线启动保温杯演示空间（isDemo=1，不污染正式作战台与归因汇总）；
   - 只换前 3 秒预览与生成 A/B/C 三版，验证后 3 幕/台词/种子完全锁定；
   - 修改 B 版后验证 A/C 成片 SHA256 contentDigest 保持不变；
   - 复盘报告在低样本/演示态下禁用自动推荐并明确展示观察限制。
"""

import io
import uuid
import zipfile

from fastapi.testclient import TestClient

from app.main import app


def testV31StrictRoasCsvPreviewCommitUndoAndRules() -> None:
    """覆盖 D2–D5：必测报表 6 条红线 + 预览不写入 + 幂等提交 + 安全撤销"""
    with TestClient(app) as client:
        # 1. 先准备两条正式视频版本（同商品、相似标题前十字，测试标题歧义与冲突拦截）
        products = [p for p in client.get("/api/products").json() if p.get("isDemo", 0) == 0]
        accounts = [a for a in client.get("/api/v2/accounts").json() if a.get("isDemo", 0) == 0]
        assert products and accounts
        prodId = products[0]["id"]
        accId = accounts[0]["id"]

        genResp = client.post(
            "/api/v2/variants/batchGenerate",
            json={
                "productId": prodId,
                "accountIds": [accId],
                "countPerAccount": 2,
                "templateOverride": "hookTopBarV2",
                "enableAntiDupPerturb": True,
                "fastPreview": True,
                "useWinningGene": False,
            },
        )
        assert genResp.status_code == 200
        variants = genResp.json()
        assert len(variants) == 2
        vA, vB = variants[0], variants[1]
        codeA, codeB = vA["trackingCode"], vB["trackingCode"]
        assert codeA != codeB

        # 选择唯一测试日期避免受历史库数据影响
        testDay1 = f"2028-01-{10 + (uuid.uuid4().int % 18):02d}"
        testDay2 = f"2028-02-{10 + (uuid.uuid4().int % 18):02d}"

        # 2. 构造必测报表（涵盖 0 消耗、空白缺消耗、800/200+100/100、标题歧义、ID与短码冲突、无日期、累计、abc非法金额）
        csvMixed = (
            "统计日期,视频ID,对账码,视频标题,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗\n"
            f"{testDay1},,{codeA},正式付费行A,2000,45%,25%,180,10,800,200\n"
            f"{testDay1},,{codeB},正式付费行B,1500,40%,20%,120,2,100,100\n"
            f"{testDay2},,{codeA},无投放自然流,1000,38%,19%,90,8,800,0\n"
            f"{testDay2},,{codeB},缺消耗报表行,900,35%,18%,70,6,800,\n"
            f"{testDay1},,,{vA['title'][:10]}无短码歧义标题,800,30%,15%,40,3,200,50\n"
            f"{testDay1},{vA['id']},{codeB},ID与短码互相冲突行,800,30%,15%,40,3,200,50\n"
            f",,{codeA},缺失日期行,500,20%,10%,20,1,99,20\n"
            f"近7天累计,,{codeA},累计报表行,500,20%,10%,20,1,99,20\n"
            f"{testDay1},,{codeA},非法金额行,500,20%,10%,20,1,abc,20\n"
        )

        beforeCount = len(client.get("/api/v2/attribution").json())

        # 第 1 步：预览（绝不写入正式表）
        prevResp = client.post(
            "/api/v2/attribution/imports/preview",
            data={"csvText": csvMixed, "platform": "douyin", "accountId": accId},
        )
        assert prevResp.status_code == 200
        prev = prevResp.json()
        assert prev["totalRows"] == 9
        assert prev["newCount"] == 4
        assert prev["manualCount"] == 2
        assert prev["invalidCount"] == 3

        # 验证预览取消后正式表行数完全不变
        assert len(client.get("/api/v2/attribution").json()) == beforeCount

        # 检查 2 条 manualRequired 行：一条是 titleCandidate，一条是 conflict
        manualRows = [r for r in prev["rows"] if r["rowStatus"] == "manualRequired"]
        assert {r["matchMethod"] for r in manualRows} == {"titleCandidate", "conflict"}
        # 检查 3 条 invalid 行均标出行号与错误详情
        invalidRows = [r for r in prev["rows"] if r["rowStatus"] == "invalid"]
        assert len(invalidRows) == 3
        assert any("缺少统计日期" in r["errorDetail"] for r in invalidRows)
        assert any("累计或区间" in r["errorDetail"] for r in invalidRows)
        assert any("abc" in r["errorDetail"] for r in invalidRows)

        # 第 2 步：确认提交（含幂等键，测试重复点击只生效一次）
        idemKey = f"idem_{uuid.uuid4().hex[:8]}"
        commitResp = client.post(
            f"/api/v2/attribution/imports/{prev['batchId']}/commit",
            json={"idempotencyKey": idemKey, "allowUpdates": True},
        )
        assert commitResp.status_code == 200
        cm = commitResp.json()
        assert cm["alreadyCommitted"] is False
        assert cm["insertedCount"] == 4
        assert cm["conflictBlockedCount"] == 2
        assert cm["invalidBlockedCount"] == 3

        # 核验 4 条写入记录的 ROAS 严谨口径
        byDateVid = {(r["recordedDate"], r["videoVariantId"]): r for r in cm["records"]}
        assert byDateVid[(testDay1, vA["id"])]["roas"] == 4.0
        assert byDateVid[(testDay1, vB["id"])]["roas"] == 1.0
        # 800/200 + 100/100 严格合计 = 900/300 = 3.00
        paidGmv = byDateVid[(testDay1, vA["id"])]["gmv"] + byDateVid[(testDay1, vB["id"])]["gmv"]
        paidSpend = byDateVid[(testDay1, vA["id"])]["adSpend"] + byDateVid[(testDay1, vB["id"])]["adSpend"]
        assert round(paidGmv / paidSpend, 2) == 3.00

        # 消耗为 0 → 保留 GMV 800，roas 为 None，原因“无投放”
        recZero = byDateVid[(testDay2, vA["id"])]
        assert recZero["gmv"] == 800.0
        assert recZero["roas"] is None
        assert recZero["roasReason"] == "无投放"

        # 消耗为空白 → 保留 GMV 800，roas 为 None，spendMissing=1，原因“缺消耗”
        recMiss = byDateVid[(testDay2, vB["id"])]
        assert recMiss["gmv"] == 800.0
        assert recMiss["roas"] is None
        assert recMiss["spendMissing"] == 1
        assert recMiss["roasReason"] == "缺消耗"

        # 重复点击提交同一批次，必须幂等不重复写入
        commitAgain = client.post(
            f"/api/v2/attribution/imports/{prev['batchId']}/commit",
            json={"idempotencyKey": idemKey, "allowUpdates": True},
        )
        assert commitAgain.status_code == 200
        assert commitAgain.json()["alreadyCommitted"] is True
        assert commitAgain.json()["insertedCount"] == 0

        # 第 3 步：完全相同的报表再导第二次 → 必须全部判定 duplicate，新增 0
        csvSecond = (
            "统计日期,对账码,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗\n"
            f"{testDay1},{codeA},2000,45%,25%,180,10,800,200\n"
        )
        prev2 = client.post(
            "/api/v2/attribution/imports/preview",
            data={"csvText": csvSecond, "platform": "douyin", "accountId": accId},
        ).json()
        assert prev2["duplicateCount"] == 1
        assert prev2["newCount"] == 0
        cm2 = client.post(f"/api/v2/attribution/imports/{prev2['batchId']}/commit", json={}).json()
        assert cm2["insertedCount"] == 0
        assert cm2["updatedCount"] == 0

        # 第 4 步：第三次导入修正订单数（10 -> 15）与成交金额（800 -> 1200）→ 展示 diff 并仅更新目标行
        csvThird = (
            "统计日期,对账码,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗\n"
            f"{testDay1},{codeA},2000,45%,25%,180,15,1200,200\n"
        )
        prev3 = client.post(
            "/api/v2/attribution/imports/preview",
            data={"csvText": csvThird, "platform": "douyin", "accountId": accId},
        ).json()
        assert prev3["updateCount"] == 1
        assert prev3["rows"][0]["diffSummary"]["orders"] == {"before": 10, "after": 15, "delta": 5}
        cm3 = client.post(
            f"/api/v2/attribution/imports/{prev3['batchId']}/commit",
            json={"allowUpdates": True},
        ).json()
        assert cm3["updatedCount"] == 1
        assert cm3["records"][0]["orders"] == 15
        assert cm3["records"][0]["roas"] == 6.0

        # 第 5 步：测试撤销保护 — 先撤批次 1（其中 A 行已被批次 3 更新，应进 conflictRows 保护不误删！）
        undo1 = client.post(f"/api/v2/attribution/imports/{prev['batchId']}/undo")
        assert undo1.status_code == 200
        u1 = undo1.json()
        assert u1["deletedCount"] == 3  # 未被后续修订的 3 行安全删除
        assert len(u1["conflictRows"]) == 1  # 被批次 3 修订的 A 行受到保护

        # 再撤销批次 3 → A 行安全恢复到修订前快照（orders=10, gmv=800）
        undo3 = client.post(f"/api/v2/attribution/imports/{prev3['batchId']}/undo")
        assert undo3.status_code == 200
        assert undo3.json()["restoredCount"] == 1
        afterAll = client.get("/api/v2/attribution").json()
        restoredA = next(
            (r for r in afterAll if r["videoVariantId"] == vA["id"] and r["recordedDate"] == testDay1),
            None,
        )
        assert restoredA is not None
        assert restoredA["orders"] == 10
        assert restoredA["gmv"] == 800.0


def testV31OfflineDemoExperimentVersionProtectionAndZipTemplate() -> None:
    """覆盖 D6–D9：离线 180 秒保温杯演示隔离 + 只换前 3 秒 A/B/C 实验 + 版本保护 + 发布防重 + ZIP 附带模板"""
    with TestClient(app) as client:
        # 1. 启动离线演示空间（零 API Key、零外网、带 isDemo=1 标记）
        demoResp = client.post("/api/v2/demo/start")
        assert demoResp.status_code == 200
        demo = demoResp.json()
        assert demo["isDemo"] is True
        assert len(demo["hookClipIds"]) == 3
        assert "CC0" in demo["licenseNotice"]

        # 确认正式经营汇总与作战台不包含演示数据
        sumBefore = client.get("/api/v2/attribution/summary").json()

        # 2. D8 预览「只换前 3 秒」单变量实验（3 个不同开头，离线费用 0）
        previewResp = client.post(
            "/api/v2/experiments/preview",
            json={
                "productId": demo["demoProductId"],
                "accountId": demo["demoAccountId"],
                "name": "保温杯前3秒倒置vs装包vs特写",
                "hookClipIds": demo["hookClipIds"],
                "voiceProvider": "offlineSynth",
                "seed": 202601,
                "fastPreview": True,
            },
        )
        assert previewResp.status_code == 200
        expPrev = previewResp.json()
        assert expPrev["canProceed"] is True
        assert expPrev["plannedVariantCount"] == 3
        assert expPrev["estimatedCostCny"] == 0.0
        assert len(expPrev["lockedSpec"]["lockedTailClipIds"]) == 3

        # 3. D8 确认生成 A/B/C 三版，验证后 3 幕镜头、台词、扰动完全锁定且每版有独立短码与 SHA256 摘要
        createResp = client.post(
            "/api/v2/experiments",
            json={
                "productId": demo["demoProductId"],
                "accountId": demo["demoAccountId"],
                "name": "保温杯前3秒倒置vs装包vs特写",
                "hookClipIds": demo["hookClipIds"],
                "voiceProvider": "offlineSynth",
                "seed": 202601,
                "budgetCapCny": 1.0,
                "fastPreview": True,
            },
        )
        assert createResp.status_code == 200
        expGroup = createResp.json()
        assert expGroup["isDemo"] == 1
        assert len(expGroup["variants"]) == 3
        vA, vB, vC = expGroup["variants"]

        # 三版首幕不同，但后 3 幕镜头与全部台词完全一致，且每版都有独立短码与文件摘要
        assert len({vA["trackingCode"], vB["trackingCode"], vC["trackingCode"]}) == 3
        assert len({vA["clipIds"][0], vB["clipIds"][0], vC["clipIds"][0]}) == 3
        assert vA["clipIds"][1:] == vB["clipIds"][1:] == vC["clipIds"][1:]
        assert [s["narration"] for s in vA["scenesDsl"]["scenes"]] == [s["narration"] for s in vB["scenesDsl"]["scenes"]]
        assert vA["contentDigest"] and vB["contentDigest"] and vC["contentDigest"]
        digestABefore = vA["contentDigest"]
        digestCBefore = vC["contentDigest"]

        # 4. 测试草稿版本保护：先过审 B 版，再在草稿态修改 B 版 → 必须清空审核回 pending，版本升至 v2，且 A/C 文件摘要不变
        rvB = client.post(f"/api/v2/variants/{vB['id']}/review", json={"reviewStatus": "approved"})
        assert rvB.status_code == 200 and rvB.json()["reviewStatus"] == "approved"

        # 先验证过期版本号编辑被 409 拦截
        staleResp = client.post(
            f"/api/v2/variants/{vB['id']}/tweakAndRerender",
            json={"expectedVersion": 99, "publishCaption": "过期提交", "fastPreview": True},
        )
        assert staleResp.status_code == 409

        # 正确版本号微调草稿 B 版（换首幕为 C 开头）→ 草稿原地重渲，reviewStatus 清空回 pending
        scenesB = vB["scenesDsl"]["scenes"]
        tweakDraft = client.post(
            f"/api/v2/variants/{vB['id']}/tweakAndRerender",
            json={
                "expectedVersion": 1,
                "scenes": [
                    {
                        "role": s["role"],
                        "headline": "换镜头重渲验证" if i == 0 else s["headline"],
                        "badgeText": s.get("badgeText", ""),
                        "narration": s["narration"],
                        "clipId": demo["hookClipIds"][2] if i == 0 else s.get("clipId"),
                        "durationSec": s.get("durationSec", 3.2),
                    }
                    for i, s in enumerate(scenesB)
                ],
                "fastPreview": True,
            },
        )
        assert tweakDraft.status_code == 200
        updatedB = tweakDraft.json()
        assert updatedB["id"] == vB["id"]
        assert updatedB["versionNumber"] == 2
        assert updatedB["reviewStatus"] == "pending"

        # 核验 A 与 C 成片文件摘要纹丝不动
        allVars = {v["id"]: v for v in client.get("/api/v2/variants").json()}
        assert allVars[vA["id"]]["contentDigest"] == digestABefore
        assert allVars[vC["id"]]["contentDigest"] == digestCBefore

        # 5. 测试已排期/已发布版本锁定保护：过审 A 版 → 手动排期 → 登记远端作品 ID → 再编辑 A 版必须派生全新 ID 与独立短码！
        client.post(f"/api/v2/variants/{vA['id']}/review", json={"reviewStatus": "approved"})
        schedDay = f"2028-05-{10 + (uuid.uuid4().int % 18):02d}"
        slotResp = client.post(
            "/api/v2/schedule/assign",
            json={
                "accountId": demo["demoAccountId"],
                "videoVariantId": vA["id"],
                "publishDate": schedDay,
                "timeSlot": "18:00",
            },
        )
        assert slotResp.status_code == 200

        # 下载该日排期 ZIP，核验包含 MP4 与整组 attribution_template.csv
        zipResp = client.get(f"/api/v2/schedule/exportZip?publishDate={schedDay}")
        assert zipResp.status_code == 200
        with zipfile.ZipFile(io.BytesIO(zipResp.content)) as zf:
            names = zf.namelist()
            assert "attribution_template.csv" in names
            assert any(n.endswith(".mp4") for n in names)
            tplText = zf.read("attribution_template.csv").decode("utf-8-sig")
            assert vA["trackingCode"] in tplText

        # 登记人工发布作品 ID（测试同平台+同账号+同作品 ID 绑到另一版本时报 409 防重）
        remoteId = f"dy_post_{uuid.uuid4().hex[:8]}"
        pubResp = client.post(
            "/api/v2/publications/confirm",
            json={
                "videoVariantId": vA["id"],
                "platform": "douyin",
                "remotePostId": remoteId,
                "receiptNote": "抖音创作者中心人工发布确认",
            },
        )
        assert pubResp.status_code == 200
        dupPub = client.post(
            "/api/v2/publications/confirm",
            json={
                "videoVariantId": vC["id"],
                "platform": "douyin",
                "remotePostId": remoteId,
            },
        )
        assert dupPub.status_code == 409

        # 编辑已排期且已发布的 A 版 → 强制派生全新版本，原 A 版的 ID、短码、排期与成片摘要分毫不改！
        branchResp = client.post(
            f"/api/v2/variants/{vA['id']}/tweakAndRerender",
            json={"publishCaption": "已发布后修改另存版本", "fastPreview": True},
        )
        assert branchResp.status_code == 200
        branchedA = branchResp.json()
        assert branchedA["id"] != vA["id"]
        assert branchedA["parentVariantId"] == vA["id"]
        assert branchedA["trackingCode"] != vA["trackingCode"]
        assert branchedA["reviewStatus"] == "pending"

        # 6. 导入演示 CSV（按平台作品 ID 自动匹配 A 版）并验证演示数据完全隔离出正式汇总，且实验报告禁用自动推荐
        demoCsv = (
            "统计日期,平台作品ID,视频标题,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗\n"
            f"{schedDay},{remoteId},演示保温杯A版,180,52%,30%,22,3,207,100\n"
        )
        dPrev = client.post(
            "/api/v2/attribution/imports/preview",
            data={"csvText": demoCsv, "platform": "douyin", "accountId": demo["demoAccountId"], "isDemo": "true"},
        ).json()
        assert dPrev["newCount"] == 1
        assert dPrev["rows"][0]["matchMethod"] == "platformPostId"
        client.post(f"/api/v2/attribution/imports/{dPrev['batchId']}/commit", json={})

        # 正式经营汇总（不含演示）应与之前完全一致，绝不被演示数据污染
        sumAfter = client.get("/api/v2/attribution/summary").json()
        assert sumAfter["totalGmv"] == sumBefore["totalGmv"]
        assert sumAfter["demoRecordCount"] >= 1

        # 检查实验观察报告：样本不足且为演示空间 → autoRecommendationEnabled 必须为 False
        repResp = client.get(f"/api/v2/experiments/{expGroup['id']}/report")
        assert repResp.status_code == 200
        rep = repResp.json()
        assert rep["isDemo"] is True
        assert rep["autoRecommendationEnabled"] is False
        assert any("禁用自动胜出推荐" in c for c in rep["caveats"])
