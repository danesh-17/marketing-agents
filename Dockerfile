# Stage 1: build the TypeScript web app
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
# vite.config.ts writes to ../src/market_agents/static/app
RUN mkdir -p /src/market_agents/static && npm run build

# Stage 2: Python API that also serves the built app
FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY --from=web /src/market_agents/static/app ./src/market_agents/static/app
RUN pip install --no-cache-dir .
ENV DATA_DIR=/data/workspaces
VOLUME /data
EXPOSE 8000
RUN useradd -m app && mkdir -p /data && chown app /data
USER app
CMD ["uvicorn", "market_agents.api:app", "--host", "0.0.0.0", "--port", "8000"]
