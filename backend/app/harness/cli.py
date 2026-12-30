"""模块 B2：MerchFlow 命令行工具（CLI）

提供面向开发者与 AI Agent 的完整命令行操控入口（支持 --json 机器可读输出）：
- merchflow status
- merchflow products list | create
- merchflow accounts list
- merchflow clips list | split
- merchflow generate [--product ID] [--accounts ID1,ID2] [--count 1] [--fast|--hd]
- merchflow verify <variantId> [--threshold 80]
- merchflow repair <variantId> [--max-repairs 2] [--threshold 80]
- merchflow schedule auto-fill | export
- merchflow eval run | list
- merchflow mcp   （启动标准 stdio MCP Server）
"""

import argparse
import asyncio
import json
import sys
from typing import Any

from app.core.database import SessionLocal
from app.harness.evalHarness import listEvalBenchmarkRuns
from app.harness.mcpServer import _ensureBootstrapDb, executeMcpTool, serveStdioMcp


def _emit(data: Any, asJson: bool) -> None:
    """统一终端输出格式化（支持 --json 与人类可读简表）"""
    if asJson:
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return
    if isinstance(data, dict) and "markdownReport" in data and data["markdownReport"]:
        print(data["markdownReport"])
        return
    print(json.dumps(data, ensure_ascii=False, indent=2))


def buildArgParser() -> argparse.ArgumentParser:
    jsonParent = argparse.ArgumentParser(add_help=False)
    jsonParent.add_argument(
        "--json",
        action="store_true",
        dest="asJson",
        default=argparse.SUPPRESS,
        help="以纯 JSON 格式输出结果（适配 Agent/CI 解析）",
    )

    parser = argparse.ArgumentParser(
        prog="merchflow",
        description="MerchFlow Commerce Video Agent Harness CLI（支持 --json 机器输出与标准 MCP stdio 服务）",
    )
    parser.add_argument("--json", action="store_true", dest="asJson", default=False, help="以纯 JSON 格式输出结果")
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. status
    sub.add_parser("status", parents=[jsonParent], help="查看作战台状态、AI 模型激活情况、FFmpeg 能力与 Harness 质检通过率")

    # 2. products
    pProd = sub.add_parser("products", parents=[jsonParent], help="选品池管理")
    pProdSub = pProd.add_subparsers(dest="action", required=True)
    pProdList = pProdSub.add_parser("list", parents=[jsonParent], help="列出选品池商品")
    pProdList.add_argument("--min-score", type=float, default=0.0)
    pProdList.add_argument("--limit", type=int, default=20)
    pProdCreate = pProdSub.add_parser("create", parents=[jsonParent], help="新增带货商品")
    pProdCreate.add_argument("--title", required=True, help="商品标题")
    pProdCreate.add_argument("--price", type=float, required=True, help="售价")
    pProdCreate.add_argument("--category", default="居家百货")
    pProdCreate.add_argument("--commission", type=float, default=20.0)
    pProdCreate.add_argument("--points", default="", help="卖点，逗号分隔")

    # 3. accounts
    pAcc = sub.add_parser("accounts", parents=[jsonParent], help="账号矩阵管理")
    pAccSub = pAcc.add_subparsers(dest="action", required=True)
    pAccSub.add_parser("list", parents=[jsonParent], help="列出账号矩阵与绑定语音配置")

    # 4. clips
    pClip = sub.add_parser("clips", parents=[jsonParent], help="5 槽位分桶镜头库管理")
    pClipSub = pClip.add_subparsers(dest="action", required=True)
    pClipList = pClipSub.add_parser("list", parents=[jsonParent], help="查看指定商品的分桶镜头")
    pClipList.add_argument("--product", required=True, help="商品 ID")
    pClipSplit = pClipSub.add_parser("split", parents=[jsonParent], help="对本地长实拍视频执行 FFmpeg 自动场景切镜入 5 桶")
    pClipSplit.add_argument("--product", required=True, help="商品 ID")
    pClipSplit.add_argument("--video", required=True, help="本地视频文件路径")
    pClipSplit.add_argument("--max-clips", type=int, default=6)
    pClipBrk = pClipSub.add_parser("breakdown", parents=[jsonParent], help="参考爆款原片一键 ASR 语音转文字拆解 + 可选切镜入桶")
    pClipBrk.add_argument("--product", required=True, help="商品 ID")
    pClipBrk.add_argument("--video", required=True, help="参考爆款视频文件路径")
    pClipBrk.add_argument("--transcript", default="", help="可选补充口播文案")
    pClipBrk.add_argument("--no-split", action="store_true", help="仅做 ASR 结构拆解，不自动切镜入 5 桶")

    # 5. generate
    pGen = sub.add_parser("generate", parents=[jsonParent], help="端到端执行矩阵混剪 + Harness 6 维质检与失败自愈闭环")
    pGen.add_argument("--product", default=None, help="商品 ID（省略则选最高分商品）")
    pGen.add_argument("--accounts", default=None, help="账号 ID 列表，逗号分隔（省略则选首个启用账号）")
    pGen.add_argument("--count", type=int, default=1, help="每个账号生成条数")
    pGen.add_argument(
        "--template",
        default="accountDefault",
        choices=["accountDefault", "hookTopBarV2", "cleanFullScreenV2", "beforeAfterSplitV2"],
    )
    pGen.add_argument("--hd", action="store_true", help="开启 1080p 高清渲染（默认 540p 快速出片）")

    # 6. verify
    pVer = sub.add_parser("verify", parents=[jsonParent], help="对单条成片执行 6 维确定性工程 Verifier 质检")
    pVer.add_argument("variantId", help="视频变体 ID")
    pVer.add_argument("--threshold", type=float, default=80.0)

    # 7. repair
    pRep = sub.add_parser("repair", parents=[jsonParent], help="对指定成片触发 Harness 自动诊断与失败自愈重渲闭环")
    pRep.add_argument("variantId", help="视频变体 ID")
    pRep.add_argument("--max-repairs", type=int, default=2)
    pRep.add_argument("--threshold", type=float, default=80.0)
    pRep.add_argument("--feedback", default="", help="可选：运营审片打回批注（如 '前3秒钩子弱，节奏偏慢'）")
    pRep.add_argument("--hd", action="store_true")

    # 8. schedule
    pSch = sub.add_parser("schedule", parents=[jsonParent], help="错峰排期与发布包导出")
    pSchSub = pSch.add_subparsers(dest="action", required=True)
    pSchFill = pSchSub.add_parser("auto-fill", parents=[jsonParent], help="自动将过审视频排入黄金时段并可选导出发布包")
    pSchFill.add_argument("--days", type=int, default=7)
    pSchFill.add_argument("--export", action="store_true", help="同时按日期/账号打包导出发布目录")
    pSchExp = pSchSub.add_parser("export", parents=[jsonParent], help="打包导出排期发布包")
    pSchExp.add_argument("--date", default=None, help="可选发布日期 YYYY-MM-DD")

    # 9. eval
    pEval = sub.add_parser("eval", parents=[jsonParent], help="多模型端到端自动化评测基座（Eval Harness）")
    pEvalSub = pEval.add_subparsers(dest="action", required=True)
    pEvalRun = pEvalSub.add_parser("run", parents=[jsonParent], help="运行单商品多模型对比评测并输出 Markdown 报告")
    pEvalRun.add_argument("--name", default="")
    pEvalRun.add_argument("--product", default=None)
    pEvalRun.add_argument("--no-repair", action="store_true", help="关闭自愈，仅测首轮 Pass@1")
    pEvalSuite = pEvalSub.add_parser("suite", parents=[jsonParent], help="运行多商品批量 Eval 基准集并聚合 P50/P95/标准差")
    pEvalSuite.add_argument("--name", default="")
    pEvalSuite.add_argument("--products", default="", help="逗号分隔的商品 ID 列表（空则按选品分自动挑多款）")
    pEvalSuite.add_argument("--max-products", type=int, default=3)
    pEvalSuite.add_argument("--no-repair", action="store_true")
    pEvalSub.add_parser("list", parents=[jsonParent], help="列出历史 Eval 评测记录")

    # 10. discover（P3 AI 联网搜索爆品与痛点统计）
    pDisc = sub.add_parser("discover", parents=[jsonParent], help="AI 联网搜索爆品趋势与消费者痛点交叉统计")
    pDisc.add_argument("--keyword", required=True, help="调研关键词")
    pDisc.add_argument("--category", default="居家百货")
    pDisc.add_argument("--price-min", type=float, default=15.0)
    pDisc.add_argument("--price-max", type=float, default=99.0)
    pDisc.add_argument("--corpus", default="", help="可选：粘贴公开评测/榜单文本做离线交叉统计")

    # 11. mcp
    sub.add_parser("mcp", help="启动标准 stdio MCP Server（供 Claude Code / Cursor / Antigravity 连接）")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = buildArgParser()
    args = parser.parse_args(argv)

    if args.command == "mcp":
        serveStdioMcp()
        return 0

    try:
        if args.command == "discover":
            res = asyncio.run(
                executeMcpTool(
                    "merchflow_discover_trends",
                    {
                        "category": args.category,
                        "keyword": args.keyword,
                        "priceMin": args.price_min,
                        "priceMax": args.price_max,
                        "manualCorpus": args.corpus,
                    },
                )
            )
            _emit(res, args.asJson)
            return 0

        if args.command == "status":
            res = asyncio.run(executeMcpTool("merchflow_overview", {}))
            _emit(res, args.asJson)
            return 0

        if args.command == "products":
            if args.action == "list":
                res = asyncio.run(
                    executeMcpTool("merchflow_list_products", {"minScore": args.min_score, "limit": args.limit})
                )
            else:
                pts = [p.strip() for p in args.points.split(",") if p.strip()]
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_create_product",
                        {
                            "title": args.title,
                            "price": args.price,
                            "category": args.category,
                            "commissionRate": args.commission,
                            "sellingPoints": pts,
                        },
                    )
                )
            _emit(res, args.asJson)
            return 0

        if args.command == "accounts":
            res = asyncio.run(executeMcpTool("merchflow_list_accounts", {}))
            _emit(res, args.asJson)
            return 0

        if args.command == "clips":
            if args.action == "list":
                res = asyncio.run(executeMcpTool("merchflow_list_clips", {"productId": args.product}))
            elif args.action == "breakdown":
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_breakdown_video",
                        {
                            "productId": args.product,
                            "videoPath": args.video,
                            "fallbackTranscript": args.transcript,
                            "alsoSplitToBuckets": not args.no_split,
                        },
                    )
                )
            else:
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_auto_split_video",
                        {"productId": args.product, "videoPath": args.video, "maxClips": args.max_clips},
                    )
                )
            _emit(res, args.asJson)
            return 0

        if args.command == "generate":
            accList = [a.strip() for a in args.accounts.split(",") if a.strip()] if args.accounts else None
            res = asyncio.run(
                executeMcpTool(
                    "merchflow_generate_matrix",
                    {
                        "productId": args.product,
                        "accountIds": accList,
                        "countPerAccount": args.count,
                        "templateOverride": args.template,
                        "fastPreview": not args.hd,
                    },
                )
            )
            _emit(res, args.asJson)
            return 0

        if args.command == "verify":
            res = asyncio.run(
                executeMcpTool(
                    "merchflow_verify_variant",
                    {"variantId": args.variantId, "passScoreThreshold": args.threshold},
                )
            )
            _emit(res, args.asJson)
            return 0 if res.get("passed") else 2

        if args.command == "repair":
            res = asyncio.run(
                executeMcpTool(
                    "merchflow_repair_variant",
                    {
                        "variantId": args.variantId,
                        "maxRepairRounds": args.max_repairs,
                        "passScoreThreshold": args.threshold,
                        "humanFeedback": args.feedback,
                        "fastPreview": not args.hd,
                    },
                )
            )
            _emit(res, args.asJson)
            return 0 if res.get("finalStatus") in {"passed", "repaired"} else 2

        if args.command == "schedule":
            if args.action == "auto-fill":
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_schedule_and_export",
                        {"days": args.days, "exportBundles": args.export},
                    )
                )
            else:
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_schedule_and_export",
                        {"days": 7, "exportBundles": True, "publishDate": args.date},
                    )
                )
            _emit(res, args.asJson)
            return 0

        if args.command == "eval":
            if args.action == "run":
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_run_eval",
                        {
                            "name": args.name,
                            "productId": args.product,
                            "includeRepairLoop": not args.no_repair,
                        },
                    )
                )
                _emit(res, args.asJson)
                return 0
            if args.action == "suite":
                pIds = [x.strip() for x in args.products.split(",") if x.strip()]
                res = asyncio.run(
                    executeMcpTool(
                        "merchflow_run_eval_suite",
                        {
                            "name": args.name,
                            "productIds": pIds,
                            "maxProducts": args.max_products,
                            "includeRepairLoop": not args.no_repair,
                        },
                    )
                )
                _emit(res, args.asJson)
                return 0
            _ensureBootstrapDb()
            with SessionLocal() as db:
                runs = listEvalBenchmarkRuns(db, limit=20)
                payload = {
                    "count": len(runs),
                    "runs": [
                        {
                            "id": r.id,
                            "name": r.name,
                            "productTitle": r.productTitle,
                            "candidateCount": r.candidateCount,
                            "winnerLabel": r.winnerLabel,
                            "totalDurationMs": r.totalDurationMs,
                        }
                        for r in runs
                    ],
                }
            _emit(payload, args.asJson)
            return 0

        return 1
    except Exception as exc:
        errObj = {"ok": False, "error": str(exc)}
        print(json.dumps(errObj, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
