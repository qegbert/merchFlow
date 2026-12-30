"""端到端全链路集成测试

覆盖：单服务静态前端托管、默认商品池初始化、一键流水线（拆解+裂变+真实FFmpeg渲染）、
成片视频下载接口以及标准渠道插件归档。
"""

import time
from fastapi.testclient import TestClient

from app.main import app


def testFullCommercePipelineEndToEnd() -> None:
    """验证从选品池到真实 MP4 渲染再到插件归档的完整 V1 闭环"""
    with TestClient(app) as client:
        # 1. 验证单容器 SPA 静态前端与健康检查
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["app"] == "MerchFlow"

        home = client.get("/")
        assert home.status_code == 200
        assert "MerchFlow" in home.text

        # 2. 验证商品池自动初始化了多因子评分商品
        productsResp = client.get("/api/products")
        assert productsResp.status_code == 200
        products = productsResp.json()
        assert len(products) >= 5
        topProductId = products[0]["id"]

        # 3. 触发一键流水线（拆解 + 裂变 1 条脚本 + 提交纯 FFmpeg 渲染）
        launchResp = client.post(
            "/api/renders/quickLaunch",
            json={
                "productId": topProductId,
                "referenceTranscript": "别再花几百块买笨重大机器了！看看这款无线便携榨汁杯，40秒现榨一键冲洗，今天只要一杯奶茶钱，点下方链接直接拍！",
                "scriptCount": 1,
                "templateId": "commerceHighlightV1",
                "autoRender": True,
            },
        )
        assert launchResp.status_code == 200
        launchData = launchResp.json()
        assert len(launchData["scripts"]) == 1
        assert len(launchData["renderTasks"]) == 1
        taskId = launchData["renderTasks"][0]["id"]

        # 4. 等待后台纯 FFmpeg 渲染完成（兼容外网 MiMo-TTS 响应波动）
        finishedTask = None
        for _ in range(120):
            listResp = client.get("/api/renders")
            assert listResp.status_code == 200
            matched = next((t for t in listResp.json() if t["id"] == taskId), None)
            assert matched is not None
            if matched["status"] in {"completed", "failed"}:
                finishedTask = matched
                break
            time.sleep(0.5)

        assert finishedTask is not None, "渲染任务超时未完成"
        assert finishedTask["status"] == "completed", f"渲染失败: {finishedTask.get('errorMessage')}"
        assert finishedTask["qcReport"]["passed"] is True
        assert finishedTask["videoUrl"].startswith("/media/renders/")

        # 5. 验证真实成片 MP4 可正常通过静态路由拉取播放
        videoResp = client.get(finishedTask["videoUrl"])
        assert videoResp.status_code == 200
        assert len(videoResp.content) > 10_000

        # 6. 调用标准渠道插件归档发布素材包
        distResp = client.post(
            "/api/distributions",
            json={
                "renderTaskId": taskId,
                "adapterName": "localBundleAdapter",
                "accountRef": "smoke-test-account",
                "caption": "端到端自动成片归档测试",
                "hashtags": ["好物推荐", "MerchFlow"],
                "scheduledAt": "立即执行",
            },
        )
        assert distResp.status_code == 200
        distData = distResp.json()
        assert distData["status"] == "published"
        assert distData["externalPostId"].startswith("bnd_")
