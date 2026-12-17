# One image that runs the whole app: the Next.js web app starts the Python modules
# on the same machine (web/local/runner.ts, KAIROS_LOCAL=1). CPU only.
# Build:  docker build -t kairos .
# Run:    docker run -p 3000:3000 -e OPENROUTER_API_KEY=... -v kairos-data:/app/data kairos

# 1. Build the web app.
FROM node:22-bookworm-slim AS web
WORKDIR /app/web
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/ ./
RUN npm run build && npm prune --omit=dev

# 2. Runtime: Ubuntu 24.04 ships Python 3.12 and FFmpeg. Node comes from the web stage.
FROM ubuntu:24.04
ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PLAYWRIGHT_BROWSERS_PATH=/opt/playwright \
    HF_HOME=/app/data/models/hf
RUN apt-get update \
 && apt-get install -y --no-install-recommends python3.12 python3.12-venv python3-pip ffmpeg ca-certificates libatomic1 \
 && pip3 install --no-cache-dir --break-system-packages uv \
 && rm -rf /var/lib/apt/lists/*
COPY --from=web /usr/local/bin/node /usr/local/bin/node

WORKDIR /app
# Python dependencies first, so code changes do not reinstall them.
COPY pyproject.toml uv.lock requirements.txt ./
COPY carousel/requirements.txt carousel/requirements.txt
RUN uv venv /app/.venv --python /usr/bin/python3.12 \
 && VIRTUAL_ENV=/app/.venv uv pip install --no-cache \
      -r requirements.txt -r carousel/requirements.txt \
      pydantic python-dotenv pyyaml httpx numpy pillow opencv-python-headless scikit-image rapidocr onnxruntime \
 && VIRTUAL_ENV=/app/.venv uv pip install --no-cache torch torchvision --index-url https://download.pytorch.org/whl/cpu \
 && VIRTUAL_ENV=/app/.venv uv pip install --no-cache transformers timm kornia einops
RUN /app/.venv/bin/python -m playwright install --with-deps chromium \
 && rm -rf /var/lib/apt/lists/*

COPY . .
COPY --from=web /app/web /app/web
RUN mkdir -p /app/data

ENV PATH=/app/.venv/bin:$PATH \
    KAIROS_LOCAL=1 \
    KAIROS_PYTHON=/app/.venv/bin/python \
    KAIROS_ASR_MODEL=base \
    NODE_ENV=production \
    PORT=3000 \
    HOSTNAME=0.0.0.0
VOLUME /app/data
EXPOSE 3000
# The runner finds the repo as the parent of the working directory.
WORKDIR /app/web
CMD ["node", "node_modules/next/dist/bin/next", "start"]
