# Reproduce the Caixa data evaluation. Raw downloads and the HTTP cache stay out of git.
#   make -C research/caixa all     # fetch today's lists (cached per day), parse, match, analyze
#   make -C research/caixa daily   # only the SP list + parse: run once a day for churn (Q6)
# Needs the local Postgres with the São Paulo ITBI pipeline loaded (apps/api .env).
UV      = uv run -q --project ../../apps/api --with polars --with pyarrow --with matplotlib
UV_API  = cd ../../apps/api && uv run -q --with polars --with pyarrow --with matplotlib

.PHONY: all fetch details parse match analyze daily clean-out

all: fetch parse details match analyze

fetch:            ## "geral" + 27 UFs + broker list; one request every 2 s; cached per day
	$(UV) python fetch.py --all --brokers

parse:            ## raw/<day>/*.csv -> out/listings_<day>.parquet + profile
	$(UV) python parse.py

details:          ## at most 200 detail pages, cached forever, then field extraction
	$(UV) python fetch.py --details 200
	$(UV) python details.py

match:            ## São Paulo city -> market_data places + "Quanto vale" valuation
	$(UV_API) python ../../research/caixa/match.py

analyze:          ## out/numbers.json + docs/research/img/*.png
	$(UV) python analyze.py

daily:            ## schedule once a day (e.g. 08h00 America/Sao_Paulo) to measure churn
	$(UV) python fetch.py --uf SP
	$(UV) python parse.py

clean-out:        ## derived files only (never raw/ or cache/)
	rm -rf out
