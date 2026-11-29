# Crawl host (CLAUDE.md §8.3)

Production crawls run here: Casvitta's own crawlers (`tools/scrapers`) and the pinned
google-maps-scraper-kit, on a machine and outbound IP that Casvitta's API, worker and Google
accounts don't use. If a site or Google blocks this IP, nothing else is affected.

## Isolation

- **Machine:** a separate VM, ideally in a separate cloud project or with another provider, with no IAM access to the API project or its secret store.
- **Secrets on this host:** only `infra/crawler/.env` (see `.env.example`), meaning proxies, portal kill switches and caps. No `DATABASE_URL`, and no Places, Street View, Search Console, Google Ads or Meta credentials. `python -m casvitta_crawl selfcheck` refuses to run when it finds any of them. For a local test run on a developer machine, set `CRAWL_ALLOW_SHARED_HOST=1`.
- **The kit's Chrome:** uses a throwaway profile and is never signed into a Google account.

## Handoff to the API

```
crawl host                                   API (worker)
casvitta_crawl ──writes──▶ crawl-inbox/{run_id}/   ──supply_inbox_import (every 30 min)──▶ scrape_runs + importer
                           records-0001.jsonl
                           images/…
                           manifest.json (last)
```

- **Run folder:** JSONL records, images, and `manifest.json` written last. The folder is complete only once the manifest exists (`casvitta_crawl/manifest.py`, version 1; the API model is `apps/api/app/domains/supply/manifest.py`).
- **Import** (`apps/api/app/domains/supply/inbox.py`):
  - checks every file against its manifest hash;
  - imports each manifest once;
  - runs the degradation check;
  - deletes ok runs right away. Degraded and failed runs are deleted after `SCRAPE_RETENTION_DAYS` (7).
- **Transport:** today the API reads a local folder (`CRAWL_INBOX_BACKEND=filesystem`, `CRAWL_INBOX_DIR`). When this host is deployed, the folder becomes a bucket. The crawl host can only write to it, and the API can only read and delete. Only the inbox adapter changes.
- **Work list (SUP-3):** the API will publish a frontier file (`crawl-outbox/frontier/{date}.jsonl`) that the crawl host reads. The crawler never queries the API's database.

## Commands

```bash
docker compose -f infra/crawler/compose.yml --env-file infra/crawler/.env run --rm crawler selfcheck
# local, without Docker
cd tools/scrapers && uv run python -m casvitta_crawl selfcheck
```

Each source crawler adds its own subcommand as its milestone lands: portals in SUP-2, agency sites in SUP-3. Every live run needs the owner's go, and CI never crawls.
