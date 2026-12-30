# MerchFlow

Create short product videos from your own footage. Test different opening shots while keeping the rest of the video fixed, review each cut, then match performance reports to the videos you published.

[中文文档](./README_ZH.md) · [Quality checks, evaluation and MCP](./docs/harnessArchitecture.md) · [MIT license](./LICENSE)

## Quick start

Install Docker with Compose and run the following commands. The first build downloads dependencies.

```bash
git clone https://github.com/qegbert/merchFlow.git
cd merchFlow
docker compose up --build
```

Open the [console](http://127.0.0.1:8000), [health check](http://127.0.0.1:8000/health) or [API docs](http://127.0.0.1:8000/docs).

Compose stores the database and media in `backend/data/` and binds `127.0.0.1:8000:8000` by default. Back up this directory before upgrading. Copy `.env.example` to `.env` if you prefer environment-variable configuration.

## Make your first video

The **V3.1 development build** includes the demo, experiments and batch reconciliation below. If your checkout lacks the demo button, select a product, add an account and footage, then generate a batch in the studio and review the results.

1. Choose **试做一条** on the dashboard. This prepares a demo flask, an account and three opening clips. Demo records are excluded from the default attribution summary.
2. In the studio, choose **只换前 3 秒开头**, select the demo account and use **本地离线音轨** for local audio. After installation, this path requires no model API key.
3. Preview the plan and estimated cost. Check which shots change and which stay fixed, then generate up to three cuts.
4. Review with ↑ / ↓, A to approve, R to request changes or D to discard. Edit a line, shot, layout or music track and render again. Editing a scheduled or registered publication creates a new version.
5. Schedule approved cuts and download the ZIP. Check the video, cover and caption, publish on your chosen platform and register the platform post ID. **Downloading a ZIP does not publish the video.**

## Use your own footage

| Stage | What to do |
| --- | --- |
| Research | Add a product or explore candidate products. Offline research uses bundled material. Configure a search provider for live results. |
| Accounts | Set each account’s tone, voice, presenter image, layout and time slots. |
| Footage | Split long videos and review five groups of shots covering the opening, problem, demonstration, details and closing. Transcribe reference clips or add MP3, WAV or M4A music. |
| Presenter | Local mode animates a portrait with audio. Configure a provider or workflow for video character replacement. Use authorized images, voices and media. |
| Review | Inspect black frames, freezes, volume, copy, repeated shots and repair history. Check product claims, captions and visuals before publishing. |

## Import performance data

Fill in `attribution_template.csv` from the ZIP using daily figures. This example uses the Chinese headers accepted by the importer. Replace the two tracking codes with your own.

```csv
统计日期,视频ID,对账码,视频标题,播放量,3秒留存,完播率,点击量,订单数,成交金额,广告消耗
2026-01-10,,MF-A123,A,2000,45%,25%,180,10,800,200
2026-01-10,,MF-B456,B,1500,40%,20%,120,2,100,100
```

Select the platform and account, preview new rows, duplicates, revisions and errors, then confirm the import. Review title-only matches and conflicting IDs manually. Batch history supports undo. Check for conflicts with later edits.

The example yields a combined ROAS of `(800 + 100) / (200 + 100) = 3.00`. Zero means no ad spend. A blank means unknown spend. Both are excluded from paid ROAS.

## Unified configuration and custom tools

Open **配置与工具中心** in the sidebar to manage built-in and custom tools with live reload:

- **Diagnostics & safe backup**: Check `ffmpeg`, `ffprobe`, CJK fonts, local `whisper`, and free disk space; export/import sanitized JSON configs (API keys and secret headers are stripped).
- **Built-in tool hubs**: Configure text LLMs (10 providers), TTS speech (6 providers), video generation (7 providers), standalone ASR transcription (SiliconFlow / OpenAI / Groq / custom Faster-Whisper / local Whisper CLI), character swap engines, and web search APIs.
- **Custom external tools**: Register custom Webhooks, Feishu/DingTalk/WeCom bots, n8n workflows, or REST HTTP APIs with masked headers, `{{variable}}` payload templates, dry-run preview, live connectivity tests, event triggers (review approved / schedule exported), and optional MCP exposure for external agents.
- **Runtime parameters & toggles**: Customize binary paths, resolution/FPS, auto-repair thresholds, budget caps, module visibility flags, and an **offline-only privacy mode** that blocks outbound cloud calls.

Alternatively, configure environment variables via `.env` (see `.env.example`):

```bash
export MERCHFLOW_LLM_PROVIDER=deepseek
export MERCHFLOW_LLM_API_KEY="replace-with-your-key"
```

## Local development and tests

Install Python 3.11+, uv, Node.js 22, npm, FFmpeg, ffprobe and a CJK font. Run `./scripts/startLocal.sh` from the repository root for a single server. It builds the frontend only if `frontend/dist` is missing. Rebuild after changing the UI.

For hot reload, open two terminals at the repository root and run one block in each.

```bash
cd backend
uv venv .venv
uv pip install --python .venv/bin/python -e ".[dev]"
.venv/bin/uvicorn app.main:app --reload --port 8000
```

```bash
cd frontend
npm ci
npm run dev
```

Open the [development console](http://localhost:5173). The end-to-end test loads the built homepage. After installing dependencies, run these commands from the repository root in a disposable checkout. Tests write records and render media.

```bash
(cd frontend && npm run build)
(cd backend && .venv/bin/pytest -v)
(cd backend && .venv/bin/merchflow --help)
```

## CLI, MCP and evaluation

After installing the backend, run `backend/.venv/bin/merchflow status` from the repository root. For an MCP client, use the absolute path to that executable with the argument `mcp` for stdio. The HTTP endpoint is `POST /api/harness/mcp`.

Use the evaluation view to compare text models, voices and layouts on the same product and footage. Review first-pass and post-repair pass rates, latency, estimated costs and rendered samples together. See the [Harness architecture](./docs/harnessArchitecture.md).

## Render Benchmark (Measured on Apple Silicon · FFmpeg 8.1.2)

Reproduce locally via `cd backend && .venv/bin/python benchmarks/renderBenchmark.py`:

| Preset | Resolution | FPS | DSL Compile | FFmpeg Render | Output Duration | File Size |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| Fast Preview (`540p`) | `540x960` | 24fps | `0.49s` | `0.81s` | `10.67s` | `477.5 KB` |
| Full HD (`1080p`) | `1080x1920` | 30fps | `0.58s` | `2.31s` | `10.65s` | `890.4 KB` |

These figures cover rendering on one machine. They exclude model requests and batch queue time.
