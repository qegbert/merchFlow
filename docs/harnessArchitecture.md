# MerchFlow V3.0 Agent Harness 架构与工程设计文档

> **定位**：将 MerchFlow 从“可视化电商运营后台”全面升级为 **Commerce Video Agent Harness（电商短视频 Agent 驾驭、确定性质检与评测运行基座）**。  
> **核心理念**：不把 AI 输出直接扔给运营兜底，而是用**确定性工程护栏 + 失败自愈闭环 + 标准 Agent 工具协议（CLI / MCP）+ 可复现多模型评测基线**，让大模型与音视频流水线稳定交付可上线成片。

---

## 一、总体架构图

```mermaid
flowchart TB
    subgraph Drivers["外部调用方与控制面"]
        Web["Web 运营与 Harness 控制台<br/>可折叠分组侧边栏（React 19 + Tailwind v4）"]
        CLI["merchflow CLI<br/>（支持 --json 机器输出）"]
        Agent["外部 AI Agent<br/>（Claude Code / Cursor / Antigravity）"]
    end

    subgraph Harness["V3.0 Agent Harness 核心基座 (app/harness/)"]
        MCP["MCP Server<br/>标准 JSON-RPC 2.0（stdio + HTTP）<br/>18 个工具 · 3 个资源"]
        Loop["Generate → Verify → Repair<br/>自动诊断与失败自愈闭环"]
        Verifier["7 维确定性与多模态 Verifier<br/>ffprobe / blackdetect / freezedetect /<br/>volumedetect / 广告法 / Hash防重 / VLM+CV"]
        Eval["多模型 Eval Harness<br/>横向对比 Pass@1 / 耗时 / 成本 / 样片<br/>自动输出 Markdown 报告"]
    end

    subgraph Engines["底层业务与多厂商 AI 引擎"]
        AIHub["三合一 AI 能力中枢<br/>10 文本 + 6 语音 + 7 视频大模型"]
        Studio["5 桶镜头库 + 矩阵防重混剪 + V2 无遮挡 FFmpeg 渲染引擎"]
        Ops["高速审片 + 错峰排期导出 + 单视频归因追裂"]
        DB[("SQLite / SQLAlchemy 2.0<br/>VideoVariant / HarnessRun / EvalBenchmarkRun")]
    end

    Agent <-->|stdio / HTTP JSON-RPC 2.0| MCP
    CLI --> MCP
    Web <-->|REST API /api/harness/*| Loop
    Web <--> Eval
    Web <--> MCP

    MCP --> Studio
    MCP --> Loop
    MCP --> Eval
    MCP --> Ops
    Loop --> Verifier
    Loop --> Studio
    Eval --> Loop
    Studio --> AIHub
    Loop --> DB
    Eval --> DB
```

---

## 二、模块 A：Generate → Verify → Repair 自动质检与自愈闭环

### 2.1 7 维确定性与多模态工程 Verifier（`backend/app/harness/verifier.py` + `visualVerifier.py`）
全部基于真机 `ffprobe` / `ffmpeg` 滤镜、多模态关键帧视觉分析与确定性规则执行，满分 100 分，区分**阻断项（blocking）**与**告警项（warning）**：

| 检查维度 | 权重 | 底层实现手段 | 阻断条件 |
| :--- | :---: | :--- | :--- |
| `mediaIntegrity` 成片媒体完整性 | 16 | `ffprobe -show_format -show_streams` | 缺失视频/音频流、体积 < 10KB、非 9:16 竖屏、时长越界 `[3s, 95s]` |
| `audioVideoSync` 音画时长同步精度 | 14 | 对比视频流 `duration` 与音频流 `duration` | 音画时长绝对差 > `0.90s`（理想 ≤ `0.45s`） |
| `blackAndFreezeFrames` 黑帧与死帧视觉检测 | 16 | FFmpeg `blackdetect=d=0.4:pix_th=0.08,freezedetect=n=0.002:d=2.2` | 黑帧累计超阈值（`> max(0.8s, 12%)`）或死帧超阈值（`> max(4.5s, 55%)`） |
| `loudnessCompliance` 口播响度与防静音校验 | 14 | FFmpeg `volumedetect` | 平均响度 ≤ `-45 dB`（静音轨）或无法读取有效响度 |
| `scriptCompliance` 文案合规与字幕防溢出 | 14 | 扫描全部 `scenesDsl` 与 `publishCaption` | 命中广告法极限高危词、存在空口播、标题/字幕严重超长 |
| `matrixDeduplication` 矩阵防重与扰动安全 | 12 | 同商品 `combinationHash` 查重 + `perturbConfig` 区间检查 | 组合指纹撞车，或变速/缩放/亮度扰动越过安全阈值 |
| `visualQualityVlm` 多模态视觉与防遮挡 | 14 | 均匀抽 3 关键帧，融合外部视觉大模型（GPT-4o / Gemini / 通义 VL / 智谱 VL / Claude）与 Pillow 像素锐度/熵/曝光确定性 CV 分析 | 综合视觉得分严重不足（`< 35/100`） |

### 2.2 自动诊断与失败自愈闭环状态机（`backend/app/harness/repairLoop.py`）

```mermaid
stateDiagram-v2
    [*] --> RenderV2: 生成 / 编译 V2 无遮挡成片
    RenderV2 --> Verify7Dim: 执行 7 维确定性与多模态 Verifier
    Verify7Dim --> Passed: passed=true 且 score>=阈值 (Round 0)
    Verify7Dim --> Repaired: passed=true 且 score>=阈值 (Round >= 1)
    Verify7Dim --> Diagnose: 未通过且未达最大自愈轮数
    Verify7Dim --> NeedsAttention: 达到最大自愈轮数仍未达标
    Diagnose --> RepairPlan: 生成精准修复动作
    RepairPlan --> RenderV2: 写回 DSL/镜头/微扰动参数并重渲
    Passed --> [*]
    Repaired --> [*]
    NeedsAttention --> [*]
```

- **精准自愈策略映射**：
  - 违禁词 / 字幕超长 → 优先将失败诊断反馈发给已激活 LLM 重写，并叠加确定性词库替换与防溢出字数收紧；
  - 黑帧 / 死帧 → 自动提升 `brightness` / `saturation` / `zoomFactor` 动态运镜幅度，并自动从 5 桶镜头库轮换未使用的高动态实拍镜头；
  - 组合 Hash 撞车 / 扰动越界 → 重算全局唯一指纹并夹紧 `speedFactor` / `zoomFactor` / `brightness` 至安全区间；
  - 音画脱节 / 静音轨 → 规范分镜安全时长并自动切换可靠语音兜底轨重新混音；
  - 第 7 维视觉清晰度/防遮挡不足 → 提亮增锐、切换清爽全屏版式 `cleanFullScreenV2`；
  - **人工审片批注定向自愈（Human-in-the-Loop）**：接收审片室 `humanFeedback`（如「前3秒钩子弱 / 节奏偏慢 / 镜头不贴合 / 字幕微调」），定向改写开场钩子/加速微扰动/重配镜头/精简字幕后重渲并自动回队列待审。
- **全过程可回放持久化**：每条 `VideoVariant` 保存 `harnessStatus`、`harnessScore`、`repairAttempts`、`harnessTrace`，每次闭环同步落盘独立 `HarnessRun` 记录。

---

## 三、模块 B：标准 CLI + MCP Server（`backend/app/harness/mcpServer.py` & `cli.py`）

### 3.1 双传输标准 MCP Server
严格遵循 MCP JSON-RPC 2.0 规范（`initialize` / `notifications/initialized` / `ping` / `tools/list` / `tools/call` / `resources/list` / `resources/read`）：
- **stdio 模式**：`merchflow mcp` 或 `.venv/bin/python -m app.harness.cli mcp`，可直接填入 Claude Code / Cursor / Antigravity 的 `mcpServers` 配置；
- **HTTP JSON-RPC 模式**：`POST /api/harness/mcp`，配套 `GET /api/harness/mcp/tools` 自动生成客户端配置 JSON，并可在 Web 控制台「06 Harness 质检与评测」在线演练台直接调用。

### 3.2 已暴露的 18 个标准 Agent 工具
| 工具名 | 能力说明 |
| :--- | :--- |
| `merchflow_overview` | 查询作战台缺口、AI 模型激活状态、FFmpeg 能力与 Harness 质检总览 |
| `merchflow_list_products` | 查询选品池及 AI 综合选品分 |
| `merchflow_create_product` | 新增带货商品并自动计算多因子选品评分 |
| `merchflow_list_accounts` | 查询账号矩阵、人设提示词与绑定语音配置 |
| `merchflow_list_clips` | 查询指定商品的 5 槽位分桶镜头库存 |
| `merchflow_auto_split_video` | 对本地长实拍视频执行 FFmpeg 自动场景切镜并归入 5 桶 |
| `merchflow_breakdown_video` | 对参考爆款原片执行 FFmpeg 抽音轨 + ASR 语音转写 + 4 段结构拆解（可选同步入桶） |
| `merchflow_generate_matrix` | 同步执行“矩阵混剪（自动注入爆款基因）→ 渲染 → 7 维质检 → 自动自愈”完整闭环 |
| `merchflow_verify_variant` | 对指定成片执行 7 维确定性与多模态 Verifier 质检 |
| `merchflow_repair_variant` | 对未达标或被打回成片执行 Harness 自动/人工批注定向自愈重渲闭环 |
| `merchflow_review_variant` | 提交审片决策（过审 / 打回 / 淘汰） |
| `merchflow_schedule_and_export` | 一键智能错峰排期填槽并按日期/账号目录导出发布包 |
| `merchflow_run_eval` | 运行单商品多模型自动化对比评测并返回结构化排名与 Markdown 报告 |
| `merchflow_run_eval_suite` | 运行多商品批量 Eval Suite，聚合跨商品 Pass@1、P50/P95 耗时、评分标准差与总成本 |
| `merchflow_character_swap` | 执行视频角色替换与主播形象复刻（支持百炼 Wan-Animate / 可灵 / Fal.ai / 本地 ComfyUI 锁商品工作流 / 免 Key 本地主播复刻）并自动归入 5 桶 |
| `merchflow_discover_trends` | 执行 AI 联网搜索爆品与消费者痛点交叉统计（支持博查 Bocha / Tavily / Serper / SearXNG 及公开语料离线统计） |
| `merchflow_list_custom_tools` | 列出用户在「配置与工具中心」自由注册并允许 MCP 暴露的自定义外部工具 |
| `merchflow_invoke_custom_tool` | 按 `toolKey` 注入变量调用用户自由配置的自定义 Webhook / HTTP API 工具（支持 `dryRun` 演练） |

---

## 四、模块 C：多模型与多商品批量 Eval Harness（`backend/app/harness/evalHarness.py`）

- **单商品横向对比（`POST /api/harness/eval/run`）与多商品批量基准集（`POST /api/harness/eval/suite`）**：支持勾选多款不同类目商品批量跑测多组「文本模型 × 语音引擎 × V2 版式」组合，真实执行脚本、配音、FFmpeg 编码与 7 维 Verifier。
- **跨商品聚合统计指标**：
  - 稳定性与通过率：`passAt1Rate`、`finalPassRate`、`avgFinalScore ± scoreStdDev`（标准差）
  - 性能百分位：`p50LatencyMs`、`p95LatencyMs`、`avgLatencyMs`
  - 透明成本估算：基于公开单价表核算单条均值与基准集总人民币成本（附 `costBasis` 计算依据）
  - 可验证资产：保留全部真实 MP4 样片可供回放，自动生成跨商品 Markdown 汇总对比表。

---

## 五、真实运营闭环深化（ASR 原片拆解 + 爆款基因胜率反哺）

- **爆款参考视频一键 ASR 拆解（`backend/app/providers/asrProvider.py`）**：自动复用 AI 中心已配密钥（硅基流动 `SenseVoiceSmall` / OpenAI `whisper-1` / 自定义兼容端点 / 本机 Whisper CLI），一键完成 FFmpeg 抽 16kHz 音轨 → 语音转文字 → 4 段带货结构拆解 + 同步 FFmpeg 切镜归入 5 桶镜头库。
- **单视频归因 → 爆款基因自动反哺（`reviewAndSchedule.py` & `bucketStudio.py`）**：联表聚合 `VideoPerformance` × `VideoVariant` × `AccountProfile`，实时计算最优版式、最优音色、账号转化与高停留 Hook TOP 榜，在下一批矩阵出片（`useWinningGene=true`）时自动注入优势版式与高停留开场钩子。
- **真实运营三大进阶闭环（P1 ~ P3）**：
  - **P1 真实 BGM 曲库 + 局部微调重渲 + 排期一键下载 ZIP**：支持上传 MP3/WAV/M4A 真实带货 BGM 并由 FFmpeg `sidechaincompress` 闪避混音；审片室支持直接修改单分镜标题/口播、替换单个镜头、切换版式与 BGM 后局部重渲；排期日历支持浏览器一键打包下载 ZIP 发布包及单条一键复制文案标签。
  - **P2 账号专属主播形象图 + 视频角色替换复刻**：每个账号可上传独立主播形象图；支持阿里云百炼 Wan-Animate、可灵、Fal.ai、本地 ComfyUI（`SAM 2 PersonMask - ProductMask + Wan2.1-VACE` 锁商品模板）与免 Key 本地主播复刻引擎，成片自动入桶。
  - **P3 AI 联网搜索爆品与消费者痛点交叉统计 Agent**：接入博查 Bocha / Tavily / Serper / SearXNG 联网搜索与公开语料离线统计，聚合高频痛点与带货钩子，并支持一键采纳写入选品池及参考拆解。
