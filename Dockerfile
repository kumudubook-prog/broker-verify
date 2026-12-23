FROM python:3.12-slim

# Native libs required by Docling / OCR and the PDF report fonts
RUN apt-get update && apt-get install -y --no-install-recommends \
        fonts-dejavu-core \
        libgomp1 \
        libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*

# uv for fast, reproducible dependency installation
COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /bin/

WORKDIR /app
ENV PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_HTTP_TIMEOUT=300 \
    UV_HTTP_RETRIES=10 \
    PATH="/app/.venv/bin:$PATH" \
    DEJAVU_FONT=/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf \
    DEJAVU_BOLD=/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf

COPY pyproject.toml uv.lock README.md ./
COPY config ./config
COPY src ./src

RUN uv sync --frozen --no-dev

EXPOSE 8000
CMD ["uvicorn", "bv.web.server:app", "--host", "0.0.0.0", "--port", "8000"]
