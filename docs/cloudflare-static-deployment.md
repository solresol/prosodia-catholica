# Cloudflare Static Assets migration

The generated Herodian site is 550 public files, including 544 passage pages, from
the approved Git content. It builds without DB/network or model credentials. At
preparation there were 544 translations, 544 summaries, and 272 gadgets; 19.1 MB total,
largest file 7.1 MB. This fits the Workers Static Assets free-plan thresholds; no R2,
paid plan, KV or runtime database is required. The Worker only rewrites `/` internally to
`/index.html`, leaving exact existing `.html` URLs untouched and missing routes 404.

`cloudflare-static-canary` branch push checks standard unit tests, a blocked-external-network
browser smoke test (index filter and a representative gadget), offline build, and Wrangler
4.177.0 dry runs. `cloudflare-canary.yml` manual dispatch on **main** supports `canary` (all
files verified at the one temporary workers.dev endpoint, noindex) and `production` (all
files verified at the original domain, indexable, workers.dev/preview disabled). Both
require the main SHA still equal the exact tested checkout immediately before deployment.
No PR or branch push can use deployment secrets. No route is defined in Wrangler configs.

The only Worker name is `herodian-static-canary`; the only production route is
`prosodia-catholica.symmachus.org/*` (add dashboard route over original proxied DNS
only after canary verification). Keep original DNS untouched and a route snapshot.
Use a scoped account token with Workers Editor access to precisely this existing Worker,
store permanently in GitHub repository secret `HERODIAN_CLOUDFLARE_API_TOKEN`, and set
repository variable `CLOUDFLARE_ACCOUNT_ID`; do not store credentials in Git or artifacts.

Existing hourly/push/manual lifecycle stays hosted, with exact checked main SHA gates,
no local DB or model API calls, content reconciliation and receipt-before-enqueue unchanged.
Set `HERODIAN_CLOUDFLARE_PRODUCTION_ACTIVE=true` only after the initial verified production
switch, keeping `HERODIAN_HOSTED_LIFECYCLE_ENABLED=true`. Automatic publication verifies
representative actual public paths and both JSON endpoints every successful deployment.
Preserve existing SSH secret and old origin for rollback. If rollback needed, disable the
new flag, wait for active lifecycle, remove only Herodian's exact Worker route, and run
legacy SSH publication after Merah is reachable. Keep all Git content receipts intact.
Do not resume the old DB importer or install a second writer.
