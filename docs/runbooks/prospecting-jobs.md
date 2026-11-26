# Prospecting jobs (Cloud Run Job + Cloud Scheduler)

Background work for broker prospecting (BO17–BO22) runs as **one Cloud Run Job** started by **Cloud Scheduler**. Nothing runs between triggers: there is no always-on worker and no Redis in production.

| Schedule (São Paulo) | Command | What it does |
|---|---|---|
| 03h daily | `python -m app.jobs.prospecting nightly` | Links sign-ups to prospects (e-mail matches), enriches new prospects and refreshes the rest every 30 days, then runs scoring. |
| 12h daily | same command | Retry. Does nothing new if the 03h run succeeded (enrichment is up to date and today's score run exists). |
| by hand | `python -m app.jobs.prospecting rescore-all` | Backfill: a full score run now. |
| by hand | `python -m app.jobs.prospecting rescore <prospect_id>` | One prospect, against the current run's base (Admin also has this in the 360). |
| monthly, by hand | `python -m app.jobs.receita_cnpj --estabelecimentos … --empresas …` | Loads Receita CNPJ open data (real-estate companies in São Paulo city). |

## Guarantees

- **No overlap:** a Postgres advisory lock; a second `nightly` exits with "already running".
- **Resumable:** enrichment commits every 100 prospects and saves a cursor in `job_runs`; a failed run continues from it the next time the same day.
- **Idempotent scoring:** one succeeded score run per day unless `--force`. A failed run is marked `failed` and the queue keeps serving the last succeeded run; BO17 shows "Pontuação desatualizada" with the last update and the 12h retry.
- **Sandbox by default:** Google Places is only called with `PROSPECT_PLACES_ENABLED=true` and `GOOGLE_PLACES_API_KEY`, and only for the top two quadrants. Portal listing counts are manual entries; there are no scrapers.

## Setup (once, after approval)

```sh
# Same image as the API (built by make deploy-api).
gcloud run jobs create casvitta-prospecting --region us-east5 \
  --image <api image> --command python --args=-m,app.jobs.prospecting,nightly \
  --set-secrets <same secrets as casvitta-api, incl. PROSPECT_DATA_KEY, PROSPECT_INDEX_KEY> \
  --task-timeout 3600 --max-retries 0

gcloud scheduler jobs create http prospecting-nightly --location us-east5 \
  --schedule "0 3 * * *" --time-zone America/Sao_Paulo \
  --uri "https://run.googleapis.com/v2/projects/<project>/locations/us-east5/jobs/casvitta-prospecting:run" \
  --http-method POST --oauth-service-account-email <scheduler SA>
# …and prospecting-retry with --schedule "0 12 * * *".
```

Cost: Cloud Run Jobs bill only while running (minutes per day); Cloud Scheduler includes 3 free jobs per billing account, US$ 0,10/month each after that.
