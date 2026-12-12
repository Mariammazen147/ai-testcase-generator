FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    TCGEN_DATABASE_URL=sqlite:////data/tcgen.db

WORKDIR /app

# Install dependencies first so this layer is cached when only source code changes.
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install .

# Run as a non-root user; /data holds the SQLite database (mounted as a volume).
RUN useradd --create-home --uid 1000 app && mkdir /data && chown app:app /data
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"

CMD ["tcgen", "serve", "--host", "0.0.0.0", "--port", "8000"]
