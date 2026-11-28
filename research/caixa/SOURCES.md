# Caixa sources: map, formats, access rules

Checked 27/11/2026. Findings for `docs/research/CAIXA_DATA_EVALUATION.md`.

## Access rules

| Host | robots.txt | Effect |
|---|---|---|
| `venda-imoveis.caixa.gov.br` | HTTP 404 (IIS error page) | No robots file: no restrictions (RFC 9309 §2.3.1.3). |
| `www.caixa.gov.br` | 200, see below | Only SharePoint internals are disallowed. |
| `web.archive.org` | allows the CDX API and `id_` captures | Used once, for the only archived SP list. |

`www.caixa.gov.br/robots.txt`, verbatim:

```
User-agent: *

Disallow: /_layouts/
Disallow: /_vti_bin/
Disallow: /_catalogs/
Disallow: /*/DispForm.aspx
Disallow: /*/EditForm.aspx
Disallow: /*/NewForm.aspx

Sitemap: http://www.caixa.gov.br:80/sitemap.xml
```

The blank line after `User-agent: *` makes Python's `robotparser` drop the whole group. `polite.py` drops blank lines before parsing, which is the stricter reading and the one Google's parser uses.

Terms of use, `https://www.caixa.gov.br/termos-de-uso/` ("Última atualização: 13/09/2016"), relevant lines:

> "Todas as informações constantes do site e serviços por ele relacionados, como textos, imagens, marcas, entre outros, pertencem à CAIXA e são protegidas por lei, a menos que esteja indicado expressamente o contrário. O uso não autorizado poderá gerar penalidades previstas em lei."

> "Caso você não concorde com os termos atuais, deve descontinuar o uso do site."

The terms say nothing about automated access, crawling or rate limits, and they don't license reuse. Downloading the lists Caixa publishes for download is ordinary use. **Republishing them (texts, photos) on Casvitta needs a legal reading or Caixa's authorization**; see the report's open questions.

Cookie check: `www.caixa.gov.br` answers a first request with `302` to the same URL and `Set-Cookie: security=true`. A client that keeps cookies gets the content on the second request. This is the normal behavior of any browser, not a captcha. `venda-imoveis.caixa.gov.br/sistema/detalhe-imovel.asp` does the same. No captcha, 403 or 429 was seen in any request.

## How we fetch (`polite.py`)

- User-Agent `CasvittaResearchBot/0.1 (+https://casvitta.com.br; research on public Caixa sale lists; contact: dados@casvitta.com.br [placeholder])`.
- One request at a time. An exclusive file lock is held for the whole request, so this holds even across processes. At least 2 s pass between requests.
- robots.txt is checked per host and per redirect hop; redirects are followed by hand.
- Every response is cached in `cache/` by URL. The lists are cached per São Paulo day (`cache_key=list:<day>`); detail pages are cached forever.
- A 403, a 429 or a bot-manager/captcha page raises `Blocked`, and the CLI stops (exit 2).

One deviation: the cache directory was wiped once while the client was being written (it still followed redirects automatically), so robots.txt and the portal home page were fetched twice in total.

## Source map

| What | URL | Notes |
|---|---|---|
| Portal home | `https://venda-imoveis.caixa.gov.br/` | 302 to `www.caixa.gov.br/voce/habitacao/imoveis-venda/` |
| Download page | `/sistema/download-lista.asp` | A select with `geral` + 27 UFs; JS builds the file URL |
| Sale list per UF | `/listaweb/Lista_imoveis_{UF}.csv` | `{UF}` ∈ `geral`, `AC`…`TO`. The page appends a fixed cache-buster `?149049200`; it is not needed |
| Broker list | `/listaweb/lista_corretores.zip` | One HTML table, `lista_corretores.html` |
| Property detail | `/sistema/detalhe-imovel.asp?hdnimovel={id}` | The link is in the list's last column. UTF-8 |
| Registry PDF (matrícula) | `/editais/matricula/{UF}/{id}.pdf` (path seen in pages) | Not downloaded |
| Edital + annexes (auctions, licitações) | `/editais/{code}.PDF` (e.g. `EL00600226CPARE.PDF`, path seen in pages) | Not downloaded; publication time shown on the page |
| Photos | `/fotos/F{id}{n}.jpg` (path seen in pages) | Counted only, never downloaded |
| Search, results | `/sistema/busca-imovel.asp`, `/sistema/resultado-licitacoes.asp` | Not used: the lists cover every property |
| PDFs on www | `/Downloads/habitacao-documentos-gerais/` (calendário de leilões, Relação de leiloeiros, regras da venda online, cartilhas) | Linked from the home page; not parsed |

Update timing: every list carries `Last-Modified` around 01:00 UTC (22h00 in São Paulo) and a "Data de geração" one day before the download. The lists are regenerated once a day.

## File format: `Lista_imoveis_{UF}.csv`

- Encoding ISO-8859-1. No byte in 0x80–0x9F appeared, so it decodes the same as Windows-1252. CRLF line ends.
- Layout: an empty line, then a preamble ` Lista de Imóveis da Caixa;;Data de geração:;26/11/2026;;;;;;;`, then the header, an empty line, and the data.
- `;` separator, no quoting, every value padded with spaces (`strip()` each cell).
- Header: `N° do imóvel;UF;Cidade;Bairro;Endereço;Preço;Valor de avaliação;Desconto;Financiamento;Descrição;Modalidade de venda;Link de acesso`.
- Money in Brazilian format (`136.584,86`). The discount uses a dot decimal (`37.06`) and is floored at 0 when the price exceeds the appraisal.
- `Descrição` is free text: `Apartamento, 55.18 de área total, 48.79 de área privativa, 0.00 de área do terreno,  2 qto(s), a.serv, WC, 1 sala(s), cozinha, 1 vaga(s) de garagem.` Here `0.00` means "not informed".
- `geral` is exactly the union of the 27 UF files (same 21.106 IDs on 27/11/2026).

## File format: `lista_corretores.zip`

One file, `lista_corretores.html`, an HTML table in ISO-8859-1 with 1.975 rows. Columns: `UF CRECI; Nome; Nota da imobiliária; CPF/CNPJ; CRECI; Serviço(s); E-Mail; Telefone 1; Telefone 2; Tipo Pessoa; UF Endereço; Cidade; Bairro; Endereço`. Every row on 27/11/2026 is `Tipo Pessoa = Jurídica`: accredited agencies, not individual brokers. Even so, e-mails and phones often name a person, and a CNPJ can belong to a one-person company. `parse.py` drops **Nome, CPF/CNPJ, E-Mail, Telefone 1/2, Bairro and Endereço**, and reduces the CRECI number to format checks.

## History

The portal exposes no past lists. The Internet Archive has one SP capture (`20260427220318`, generated 24/04/2026), used for the 7-month diff in the report. Daily churn needs `make daily` on consecutive days.
