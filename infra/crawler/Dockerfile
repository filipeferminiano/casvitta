# Casvitta crawl host image (CLAUDE.md §8.3). Build from the repo root:
#   docker build -f infra/crawler/Dockerfile -t casvitta-crawler .
# Holds only tools/scrapers: never apps/api, never API secrets.
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:0.12.15 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PYTHONUNBUFFERED=1 \
    CRAWL_INBOX_DIR=/data/crawl-inbox

RUN useradd --create-home --uid 10001 crawler && mkdir -p /data/crawl-inbox \
    && chown crawler /data/crawl-inbox
WORKDIR /srv/scrapers
COPY tools/scrapers/pyproject.toml tools/scrapers/uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project
COPY tools/scrapers/casvitta_crawl ./casvitta_crawl

USER crawler
ENV PATH="/srv/scrapers/.venv/bin:$PATH"
# Refuses to start when API secrets are present in the environment.
ENTRYPOINT ["python", "-m", "casvitta_crawl"]
CMD ["selfcheck"]
