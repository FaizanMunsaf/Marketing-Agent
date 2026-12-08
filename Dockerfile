FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Playwright's Chromium is large; without it the scraper falls back to plain HTTP.
ARG INSTALL_PLAYWRIGHT=false
RUN if [ "$INSTALL_PLAYWRIGHT" = "true" ]; then playwright install --with-deps chromium; fi

COPY . .

RUN mkdir -p /data
ENV DATABASE_URL=sqlite:////data/agent.db \
    CHECKPOINT_DB=/data/checkpoints.sqlite

EXPOSE 8000 8001

# Default: the FastAPI agent. docker-compose also runs the MCP server from this image.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
