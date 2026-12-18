# 多阶段单容器构建：Vite React 19 前端 + Python 3.12 FastAPI + 纯 FFmpeg 渲染内核
FROM node:22-alpine AS frontend-builder
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json* ./
RUN npm install --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim AS runtime
WORKDIR /app

# 安装 FFmpeg 与开源中文字体（保证 Pillow 渲染字幕与价格卡片无乱码）
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    fonts-wqy-zenhei \
    && rm -rf /var/lib/apt/lists/*

COPY backend/pyproject.toml /app/backend/
COPY backend/app /app/backend/app
RUN pip install --no-cache-dir -e /app/backend

# 拷贝构建好的 Vite 静态控制台产物，由 FastAPI 单容器直接托管
COPY --from=frontend-builder /build/frontend/dist /app/frontend/dist

WORKDIR /app/backend
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
