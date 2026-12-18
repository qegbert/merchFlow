# MerchFlow V3.0 (Commerce Video Agent Harness)

> **Open-Source Multi-Account Commerce Operations Suite & Agent Harness · Generate→Verify→Repair Self-Healing Loop · Standard CLI & MCP Server · Multi-Model Eval Benchmark**

[中文文档](./README_ZH.md) | [V3.0 Agent Harness Architecture](./docs/harnessArchitecture.md) | [V2.0 Operations Redesign Spec](./docs/operationsRedesignPrototype.md)

**MerchFlow V3.0** combines production short-form commerce matrix operations with **Agent Harness Engineering**:

`01 Ops Cockpit` → `02 Account Matrix` → `03 5-Bucket Anti-Dup Studio` → `04 Keyboard Screening & Staggered Calendar` → `05 Video Attribution & Fork Winner` → `06 Harness Verify/Repair, Eval & MCP Hub`

---

## Key Engineering Highlights

- **Unified Multi-Provider AI Hub (LLM + TTS + Video Generation)**:
  - **10 Built-in LLM Providers (API Key Only)**: DeepSeek, Qwen, Doubao, Zhipu GLM, Kimi, SiliconFlow, OpenAI, Google Gemini, Anthropic Claude, and Custom/Ollama.
  - **6 Pluggable TTS Providers (Per-Account Bindable)**: Xiaomi MiMo-TTS (preset / `voicedesign` / `voiceclone`), OpenAI TTS, SiliconFlow CosyVoice, MiniMax Speech, free Edge-TTS, and Custom OpenAI `/v1/audio/speech` (local GPT-SoVITS / Fish Speech) with live audio preview.
  - **7 Video Generation Providers (T2V / I2V Direct to 5-Bucket Clips)**: Doubao Seedance (Ark), Qwen Wanx (DashScope), Zhipu CogVideoX, MiniMax Hailuo, Kling AI, SiliconFlow Wan2.1, and Custom / local ComfyUI.
- **5-Bucket Scene Library + FFmpeg Auto Scene Splitter + Anti-Duplicate Matrix**:
  - Manage footage across `hook / painPoint / demo / detail / cta` buckets, or upload raw long videos for automatic FFmpeg scene-cut splitting.
  - Generates globally deduplicated clip combinations (`combinationHash` + micro speed/zoom/color perturbation) rendered in full-screen unobstructed commerce layouts (`hookTopBarV2` / `cleanFullScreenV2` / `beforeAfterSplitV2`) with stroked phrase-level dynamic captions.
- **High-Speed Keyboard Screening Room & Staggered Matrix Calendar**:
  - Screen generated videos rapidly (`↑/↓` navigate, `A` approve, `R` reject with tags, `D` discard), auto-fill approved assets into staggered golden time slots with 24h same-product cooldown, and export structured `Date / Account / Slot` release bundles.
- **Per-Video Attribution Reconciliation & One-Click Fork Winner**:
  - Drag and drop raw platform CSV reports to reconcile views, 3s hook retention, completion rate, GMV, and ROI back to exact Video IDs via embedded `MF-XXXX` tracking codes, then fork high-ROI winners locking their proven hook clip and structure.
- **V3.0 Agent Harness Suite (Self-Healing + CLI/MCP + Multi-Model Eval)**:
  - **Deterministic 6-Dim Verifier & Self-Repair Loop**: Runs real `ffprobe`, `blackdetect`, `freezedetect`, `volumedetect`, ad-law compliance checks, and dedup hash validation on every video; automatically diagnoses failures, rewrites/swaps clips/tunes perturbations, and re-renders with full replayable trace logs.
  - **Standard `merchflow` CLI & MCP Server (stdio + HTTP JSON-RPC 2.0)**: Exposes 12 commerce pipeline tools and 3 resources so Claude Code, Cursor, or any external AI agent can operate MerchFlow end-to-end.
  - **Multi-Model Eval Harness**: Benchmarks combinations of LLM, TTS, and V2 layout templates on the same product and footage, outputting Pass@1, post-repair pass rate, latency, transparent CNY cost estimates, playable sample MP4s, and copy-ready Markdown benchmark tables.

---

## Render Benchmark (Measured on Apple Silicon · FFmpeg 8.1.2)

Reproduce locally via `cd backend && .venv/bin/python benchmarks/renderBenchmark.py`:

| Preset | Resolution | FPS | DSL Compile | FFmpeg Render | Output Duration | File Size |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Fast Preview (`540p`) | `540x960` | 24fps | `0.49s` | `0.81s` | `10.67s` | `477.5 KB` |
| Full HD (`1080p`) | `1080x1920` | 30fps | `0.58s` | `2.31s` | `10.65s` | `890.4 KB` |

---

## Quick Start (3 Minutes)

### Option 1: Docker Compose (Recommended)

```bash
docker compose up --build
```

Open `http://localhost:8000` to launch the MerchFlow Web Console.

### Option 2: One-Command Local Launch

```bash
./scripts/startLocal.sh
```

Open `http://127.0.0.1:8000`.

### Option 3: Local Development (Hot Reload)

**Prerequisites**: Python 3.11+ (`uv` recommended), Node.js 20+, and `ffmpeg` / `ffprobe` on `PATH`.

```bash
# 1. Start Backend (FastAPI + FFmpeg Engine)
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000

# 2. Start Frontend Console (Vite + React 19 + Tailwind v4)
cd ../frontend
npm install
npm run dev
```

Visit `http://localhost:5173`.

### Connect Mainstream LLMs (API Key Only)

Click **"接入大模型 API Key"** in the top bar of the Web Console, pick a built-in provider (**DeepSeek, Qwen, Doubao, Zhipu GLM, Kimi, SiliconFlow, OpenAI, Google Gemini, Anthropic Claude, or Custom/Ollama**), and paste your API key—official base URLs and default models are preconfigured automatically with one-click connection testing.

Or via environment variables:

```bash
export MERCHFLOW_LLM_PROVIDER="deepseek"   # qwen / doubao / zhipu / moonshot / openai / gemini / claude
export MERCHFLOW_LLM_API_KEY="sk-your-key"
```

### Run Automated Tests (Including Real FFmpeg MP4 Render & `ffprobe` QC)

```bash
cd backend
.venv/bin/pytest -v
```

---

## Architecture Overview

```text
merchFlow/
├── backend/
│   ├── app/
│   │   ├── api/            # FastAPI REST & SSE routes
│   │   ├── core/           # Settings & SQLAlchemy 2.0 session
│   │   ├── models/         # ORM entities & Storyboard DSL Pydantic schemas
│   │   ├── providers/      # LLM router & concurrent Edge-TTS / offline voice synthesis
│   │   ├── adapters/       # BaseChannelAdapter SDK (LocalBundle, Webhook)
│   │   └── services/       # productPool, assetLibrary, viralLab, renderEngine, taskRunner, strategyEngine
│   ├── benchmarks/         # Pure FFmpeg FilterGraph render throughput benchmark
│   └── tests/              # Scoring, real media mixing, MAB backtest & end-to-end tests
├── .github/workflows/      # GitHub Actions CI (Backend FFmpeg pytest + Frontend build)
├── scripts/                # Local one-command launcher
├── frontend/               # Vite + React 19 + TypeScript + Tailwind v4 + TanStack Query
├── docker/                 # Multi-stage single-container Dockerfile
└── docs/                   # Product prototype & architecture specifications
```

---

## License

[MIT](./LICENSE)
