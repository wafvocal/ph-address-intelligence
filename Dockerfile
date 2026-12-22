# The resolver and value checking as a small JSON API (ph_address.api).
#   docker build -t ph-address .
#   docker run --rm -p 8000:8000 ph-address
#   curl -s localhost:8000/resolve -d '{"address": "BRGY SAN CARLOS, LIPA CITY, BATANGAS"}'
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
RUN pip install --no-cache-dir "uv==0.13.*"

WORKDIR /app
# dependencies first, so a code change doesn't reinstall them
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --frozen --no-dev --no-install-project
COPY src ./src
COPY config ./config
COPY benchmarks/verdict_audit.json ./benchmarks/verdict_audit.json
RUN uv sync --frozen --no-dev

RUN useradd --create-home --uid 10001 app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["/app/.venv/bin/ph-address", "serve", "--host", "0.0.0.0", "--port", "8000"]
