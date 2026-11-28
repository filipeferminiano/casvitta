# Bank listings (Caixa) daily job (Cloud Run Job + Cloud Scheduler)

Properties Caixa sells itself, from its official list files. Research, sources and access rules: `docs/research/CAIXA_DATA_EVALUATION.md` and `research/caixa/SOURCES.md`.

| Schedule (São Paulo) | Command | What it does |
|---|---|---|
| 07h daily | `python -m app.jobs.caixa daily` | Downloads `Lista_imoveis_geral.csv` (one request, ~8 MB; Caixa regenerates it around 22h). Applies it, then locates, reads detail pages and values. |
| by hand | `python -m app.jobs.caixa daily --details 0` | Same, without detail pages. |

What one run does:
1. **Apply the list.** Upserts by `(source, external_id)` and writes `bank_listing_events`:
   - `listed`, `price_changed`, `modality_changed`, `delisted`, `relisted`;
   - one `bank_list_snapshots` row per download.

   If the list size moves more than `CAIXA_MAX_COUNT_CHANGE_PCT` (30 %) from the active count, nothing is applied and the run is marked `failed` with `count_jump`. A changed header (`CaixaFormatError`) also fails the run.
2. **Locate** new or moved listings in Casvitta's places, using building, then neighborhood + street, then unique street, then neighborhood. Cities without market data are `not_covered`.
3. **Read detail pages**, up to `CAIXA_DETAIL_BUDGET` (300 ≈ 10 min at 2 s each). Covered cities and Leilão SFI go first, because the 2nd-auction price is only on the page. A price or modality change queues a new read. The auctioneer's name is never read.
4. **Value** listings in covered cities with the "Quanto vale" method. They are valued again whenever an ITBI release moves the data window.

## Guarantees

- **Polite:** robots.txt checked per host, `CasvittaBot` User-Agent, one request at a time, at least `CAIXA_REQUEST_INTERVAL_SECONDS` (2, cannot be lowered) between requests.
- **Stops on a block:** a 403, a 429, a captcha page or a robots.txt disallow raises `CaixaBlocked`. The run is marked `failed`, everything read so far is kept, and nothing is retried. Don't work around a block; talk to Caixa.
- **No overlap:** a Postgres advisory lock.
- **Sandbox by default:** without `CAIXA_HTTP_ENABLED=true` the job reads a fictitious fixture, and every listing it creates is `is_demo=true`.
- **Public endpoints off:** `/v1/public/bank-listings/*` answers 404 until `BANK_LISTINGS_PUBLIC=true` (pending the reading of Caixa's terms of use). Staff can read `/v1/staff/bank-listings` and `/summary` at any time.

## Setup (once, after approval)

```sh
gcloud run jobs create casvitta-caixa --region us-east5 \
  --image <api image> --command python --args=-m,app.jobs.caixa,daily \
  --set-env-vars CAIXA_HTTP_ENABLED=true \
  --set-secrets <same database secrets as casvitta-api> \
  --task-timeout 1800 --max-retries 0

gcloud scheduler jobs create http caixa-daily --location us-east5 \
  --schedule "0 7 * * *" --time-zone America/Sao_Paulo \
  --uri "https://run.googleapis.com/v2/projects/<project>/locations/us-east5/jobs/casvitta-caixa:run" \
  --http-method POST --oauth-service-account-email <scheduler SA>
```

This is the 4th Cloud Scheduler job (3 are free per billing account): US$ 0,10/month. Database growth is ~21 thousand listing rows plus their events, a few MB.
