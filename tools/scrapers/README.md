# tools/scrapers — Casvitta's own crawlers (CLAUDE.md §8)

Python 3.12, httpx + selectolax (Playwright only when a page needs JavaScript). Runs on the crawl
host (`infra/crawler/`), never imports `apps/api`, and hands runs to the API through the crawl
inbox (`casvitta_crawl/manifest.py`).

- `casvitta_crawl/politeness.py`: the only way crawlers fetch pages.
  - Identifies itself as `CasvittaBot/1.0 (+https://casvitta.com.br/robo)`.
  - One request at a time per host, ≥ 1 s apart (per-host rules for slower sites, e.g. CRECI 2 s).
  - Robots.txt is honored unless a source opts out (portals, by the owner's decision).
  - Daily caps per host and in total, Retry-After on 429/503.
  - `RunStopped` on a block or CAPTCHA page.
  - Private addresses are never fetched.
- `casvitta_crawl/manifest.py`: `RunWriter`, the run folder plus a manifest written last.
- `casvitta_crawl/isolation.py`: `selfcheck`, which refuses to run next to API secrets.

One parser per source or platform, each tested against saved fixture HTML. Tests use
`httpx.MockTransport`, and CI never crawls live.

```bash
uv sync && uv run pytest && uv run ruff check . && uv run mypy
```
