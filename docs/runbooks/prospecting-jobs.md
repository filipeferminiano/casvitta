# Prospecting jobs (Cloud Run Job + Cloud Scheduler)

Background work for broker prospecting (BO17–BO22) runs as **one Cloud Run Job** started by **Cloud Scheduler**. Nothing runs between triggers: there is no always-on worker and no Redis in production.

| Schedule (São Paulo) | Command | What it does |
|---|---|---|
| 03h daily | `python -m app.jobs.prospecting nightly` | Links sign-ups to prospects (e-mail matches), enriches new prospects and refreshes the rest every 30 days, then runs scoring. |
| 12h daily | same command | Retry. Does nothing new if the 03h run succeeded (enrichment is up to date and today's score run exists). |
| by hand | `python -m app.jobs.prospecting rescore-all` | Backfill: a full score run now. |
| by hand | `python -m app.jobs.prospecting rescore <prospect_id>` | One prospect, against the current run's base (Admin also has this in the 360). |
| monthly, by hand | `python -m app.jobs.receita_cnpj --estabelecimentos … --empresas …` | Loads Receita CNPJ open data (real-estate companies in São Paulo city) and creates a "CRECI pendente" prospect per active company not yet in the base. |
| after each Receita load | `python -m app.jobs.creci_websites` | Reads the CRECI each company publishes on its own website (domain of its Receita e-mail) into a candidate for staff review. |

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


## Receita CNPJ load and CRECI from websites

The Receita moved its open data to a Nextcloud share in January 2026 (the old
`/dados/cnpj/dados_abertos_cnpj/` folders answer 404). The share token works as the WebDAV user:

```sh
SHARE=YggdBLfdninEJX9
DAV=https://arquivos.receitafederal.gov.br/public.php/webdav
# Latest month
curl -s -u "$SHARE:" -X PROPFIND -H 'Depth: 1' "$DAV/" | grep -oE '[0-9]{4}-[0-9]{2}/' | sort | tail -1
MONTH=2026-11
mkdir -p ~/receita/$MONTH && cd ~/receita/$MONTH
for n in 0 1 2 3 4 5 6 7 8 9; do
  curl -C - -fL -u "$SHARE:" -O "$DAV/$MONTH/Estabelecimentos$n.zip"
  curl -C - -fL -u "$SHARE:" -O "$DAV/$MONTH/Empresas$n.zip"
done
```

About 6.9 GB in total (Estabelecimentos 5.5 GB, Empresas 1.4 GB, November 2026). Then, from
`apps/api`:

```sh
uv run python -m app.jobs.receita_cnpj \
  --estabelecimentos ~/receita/$MONTH/Estabelecimentos*.zip \
  --empresas ~/receita/$MONTH/Empresas*.zip
uv run python -m app.jobs.creci_websites            # sandbox fixture unless enabled below
PROSPECT_WEB_FETCH_ENABLED=true uv run python -m app.jobs.creci_websites --concurrency 8
uv run python -m app.jobs.prospecting rescore-all
```

What the load does:
- `cnpj_companies` gets every establishment in São Paulo city (municipality 7107) whose main
  CNAE is 6821801, 6821802 or 6822600, any registration status.
- Each active company not yet in the base (same CNPJ) becomes a PJ prospect with no CRECI number
  ("CRECI pendente"): trade name (or legal name, CPF digits removed), neighbourhood, the
  registered e-mail and phones as encrypted contact points, the legitimate-interest basis on
  e-mail. A company whose e-mail or phone was suppressed is skipped.
- The e-mail domain becomes a `website` record, except free mail and domains shared by more than
  three companies (accountants).

What the websites job does: for each pending prospect with a website, it reads the homepage and
up to three "contato"/"sobre" pages (robots.txt obeyed, `CasvittaBot/1.0`, one request per host
per second, pages up to 1 MB) and stores the CRECI-SP number it finds, with the page and the
sentence around it, as a `creci_candidate` waiting for review. It never reads the listing
portals or CRECI-SP's search. Nothing is read twice; re-running continues where it stopped.

Staff then open the prospect (filter "CRECI pendente" in the queue), check the number on
CRECI-SP's public search by hand, and press "Conferi no CRECI-SP: ativo". Only then does the
prospect get its CRECI and become contactable. Without a site, staff type the number after the
same check ("Número do CRECI" in "Adicionar dado").
