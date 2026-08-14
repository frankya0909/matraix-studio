# MatrAIx Studio — 单镜像部署（前端静态资源由后端 FastAPI 托管）
#
#   docker build -t matraix-studio .
#   docker run -p 8765:8765 matraix-studio

# ---------------- Stage 1: 前端构建 ----------------
FROM node:20-alpine AS web
WORKDIR /build/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci || npm install
COPY frontend/ ./
RUN npm run build

# ---------------- Stage 2: Python 运行时 ----------------
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# 保持仓库布局：backend/matraix_studio 内的代码按相对路径定位 data/ 与 frontend/dist
COPY backend/pyproject.toml backend/uv.lock backend/
COPY backend/matraix_studio backend/matraix_studio
COPY data data/
COPY --from=web /build/frontend/dist frontend/dist

RUN pip install --no-cache-dir uv \
 && cd backend && uv sync --frozen --no-dev

EXPOSE 8765
WORKDIR /app/backend
CMD [".venv/bin/python", "-m", "matraix_studio.api.app"]
