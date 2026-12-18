# MerchFlow V3.0（Commerce Video Agent Harness · 电商带货矩阵运营与评测基座）

> **开源多账号 AI 电商矩阵运营平台 + Agent Harness · Generate→Verify→Repair 自动自愈闭环 · 标准 CLI & MCP Server · 多模型 Eval 评测基座**

[English README](./README.md) | [V3.0 Agent Harness 架构文档](./docs/harnessArchitecture.md) | [V2.0 运营级重构原型文档](./docs/operationsRedesignPrototype.md)

**MerchFlow V3.0** 将真实多账号电商矩阵运营与 **Agent Harness Engineering** 深度融合，提供 6 航道完整工程闭环：

`01 今日作战台` → `02 账号矩阵` → `03 单品 5 桶混剪车间` → `04 键盘高速审片与错峰排期` → `05 爆款复盘与一键追裂` → `06 Harness 质检自愈、Eval 评测与 MCP 接入台`

---

## 核心工程与运营亮点

1. **多厂商 AI 模型与语音/视频中心（AI Hub）**
   - **文本大模型（10 厂商即填 Key 即用）**：DeepSeek、通义千问 Qwen、豆包 Doubao、智谱 GLM、Kimi、硅基流动、OpenAI、Google Gemini、Anthropic Claude 与自定义/Ollama。
   - **多厂商语音合成（TTS Hub，6 厂商平等可插拔）**：小米 MiMo-TTS（支持预置音色、`voicedesign` 音色设计、`voiceclone` 声音克隆）、OpenAI TTS、硅基流动 CosyVoice、MiniMax 海螺语音、免费 Edge-TTS、以及自定义 OpenAI `/v1/audio/speech` 兼容 / 本地 GPT-SoVITS，均支持一键试听。
   - **多厂商视频大模型（Video Gen Hub，7 厂商文生/图生视频直入分桶）**：火山引擎豆包 Seedance、阿里通义万相 Wan、智谱清言 CogVideoX、MiniMax 海螺视频、可灵 Kling AI、硅基流动 Wan2.1 与自定义兼容 / 本地 ComfyUI。
2. **账号矩阵与人设隔离底座**
   - 每个带货账号独立绑定专属口吻 Prompt、任意语音厂商与音色、默认 V2 全屏无遮挡版式、每日目标条数、错峰黄金时段与 24 小时同品防撞车冷却期。
3. **5 槽位分桶镜头库 + 长原片 FFmpeg 自动切镜 + 去重混剪矩阵**
   - 按 `01 黄金3秒开场 / 02 痛点场景 / 03 核心实测 / 04 细节特写 / 05 转化收尾` 5 桶管理实拍素材，支持上传长实拍视频由 FFmpeg 自动按场景切镜拆条入桶；
   - 矩阵出片时自动执行镜头 Hash 全局排重 + 微变速 + 微缩放裁切 + 微调色去重扰动，采用全屏无遮挡真带货版式（`hookTopBarV2` / `cleanFullScreenV2` / `beforeAfterSplitV2`）与粗描边逐句动态卡点字幕。
4. **键盘高速审片室 & 账号错峰排期导出**
   - 审片室支持 `↑/↓` 切换、`A` 过审、`R` 打回标因、`D` 淘汰；仅过审视频进入未来 7 天错峰排期日历，支持「一键智能错峰填槽」并按 `日期/账号名/时段_对账码` 分目录打包导出 MP4、封面与即拷发布文案。
5. **单视频真实归因对账与「一键追裂爆款」**
   - 原样拖拽导入百应/千川/创作者中心 CSV 报表，系统按对账短码 `MF-XXXX` 或标题自动精准匹配回具体 Video ID；跑出高 ROI 爆款视频后，点一下「一键追裂」即锁定原开场镜头与高停留钩子批量产出衍生去重版。
6. **V3.0 Agent Harness 全套工程护栏（A + B + C）**
   - **A. `Generate → Verify → Repair` 确定性质检与自动自愈闭环**：基于真机 `ffprobe`、`blackdetect`、`freezedetect`、`volumedetect`、广告法词库与矩阵 Hash 查重执行 6 维打分；未达标自动诊断并改写文案/轮换镜头/调整扰动后重渲，全程记录可回放轨迹；
   - **B. 标准 `merchflow` CLI + MCP Server（stdio & HTTP JSON-RPC 2.0）**：内置 12 个电商带货 Agent 工具与 3 个只读资源，Claude Code / Cursor / 任意外部 Agent 一行配置即可直接驱动全链路；
   - **C. 多模型自动化评测基座（Eval Harness）**：固定同款商品与 5 桶素材，真机横向评测不同「文本 × 语音 × 版式」组合的 `Pass@1`、自愈后通过率、耗时、透明成本估算与实测样片，一键导出 Markdown 评测报告。

---

## 渲染性能基准实测（Apple Silicon · FFmpeg 8.1.2）

可通过 `cd backend && .venv/bin/python benchmarks/renderBenchmark.py` 在本机一键复现：

| 档位 | 分辨率 | 帧率 | DSL 编译耗时 | FFmpeg 渲染耗时 | 成片时长 | 体积 |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| 极速预览（540p） | `540x960` | 24fps | `0.49s` | `0.81s` | `10.67s` | `477.5 KB` |
| 高清成片（1080p） | `1080x1920` | 30fps | `0.58s` | `2.31s` | `10.65s` | `890.4 KB` |

---

## 3 分钟快速启动

### 方式一：Docker Compose 一键运行（推荐）

```bash
docker compose up --build
```

启动后直接访问 `http://localhost:8000`。

### 方式二：本地单服务一键启动

```bash
./scripts/startLocal.sh
```

启动后访问 `http://127.0.0.1:8000`。

### 方式三：前后端热重载开发联调

前置依赖：`Python 3.11+`（推荐 `uv`）、`Node.js 20+`、`ffmpeg` 与 `ffprobe`。

```bash
# 1. 启动 Python FastAPI 后端
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000

# 2. 启动前端 Web 控制台
cd ../frontend
npm install
npm run dev
```

打开浏览器访问 `http://localhost:5173`。

### 接入主流大模型（只需填 API Key 即用）

- **方式 A（推荐，控制台可视化配置）**：启动后点击页面右上角 **「接入大模型 API Key」**，选择 **DeepSeek / 通义千问 Qwen / 豆包 Doubao / 智谱 GLM / Kimi / 硅基流动 / OpenAI / Google Gemini / Anthropic Claude / 自定义**，粘贴 API Key 即可一键测试连通性并实时生效（无需填写 Base URL，也无需重启服务）。
- **方式 B（环境变量配置）**：只需指定厂商代号与 API Key：

```bash
export MERCHFLOW_LLM_PROVIDER="deepseek"   # 或 qwen / doubao / zhipu / moonshot / openai / gemini / claude
export MERCHFLOW_LLM_API_KEY="sk-your-key"
```

### 运行后端测试（含真实 FFmpeg 渲染与 `ffprobe` 质检）

```bash
cd backend
.venv/bin/pytest -v
```

---

## 开源协议

本项目基于 [MIT](./LICENSE) 协议开源。
