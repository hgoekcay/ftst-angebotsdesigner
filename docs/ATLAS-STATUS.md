# ATLAS and FTST project state

## Trusted local source-to-draft adapter — 2026-11-18

Previous format CI44286015885 passed fully. Added `bank_source_adapter.py` to
refresh draft invoice baselines from owner-scoped `Bookkeeping.get` records using
only invoice ID and expected prior revision. Balances, direction, currency and
revision fingerprints come from the source, not caller form fields. A shared
fingerprint helper keeps preview and baseline source identity consistent.

Unreviewed, paid/canceled, malformed, foreign-currency or missing/unreadable source
records block an existing baseline instead of silently retaining draft capacity.
Owner scope is checked before reading the source. Active-draft source changes
still require review/reversal; outdated refresh revisions fail. A source read
failure conservatively blocks even a concurrently refreshed baseline, never
confirms a payment. An unchanged blocked snapshot cannot auto-unblock; explicit
reviewed recovery is still a future integration requirement.

The source database is read-only for this adapter. Tests use synthetic source
records and the actual Bookkeeping SQLite class; its dump remains unchanged.
No production endpoint, account authentication service, atomic cross-store source
freshness, PDF import or payment confirmation. No HA or financial actions.
Final complete suite: 1,612 tests and 136 subtests passed (85.98s). Critical
Ruff, compile and diff checks passed. Independent source-adapter review found
no additional blocker within the documented isolated scope. New CI separate.

## Bank-format verification and stronger controls — 2026-11-18

Prior allocation CI44279791274 passed fully. Verified that PR98 supports only
canonical single-account EUR CSV, not Revolut PDF or the derived German-locale
semicolon list. No PDF importer or native bank CSV support is claimed. The lossy
list cannot recover multiline references. See [format safety gates](ATLAS-BANK-FORMATS.md).

Added optional gross credit/debit totals and transaction-count validation to the
canonical parser and staging call; existing net-balance control remains mandatory.
All three additional controls are required together, checked even on exact-source
retries, and mismatches reject before writes. Controls are not yet stored as
independent source evidence. Tests preserve quoted CRLF references, reject
localized/PDF/summary inputs, catch net-zero omission/duplication, and isolate
Giro/Pro/Pocket-like account scopes using synthetic data only.
No original statement or financial contents accessed or uploaded by this task.
No production/HA changes. Final full regression: 1,595 tests and 136 subtests
passed (80.31s); focused bank/bookkeeping: 156 tests and 21 subtests. Critical
Ruff, compile and diff checks passed. New head CI tracked separately.

## Atomic draft allocation lifecycle — 2026-11-18

Prior bridge CI44273865746 passed completely. `bank_allocations.py` adds isolated
SQLite draft reservations, not payment confirmations. Explicit account enrollment
and actor/owner equality guard mutation scope; authenticated actor identity must
still be supplied by a future service. Invoice baselines require trusted reviewed
source provisioning and exact revisions. They are not automatically refreshed
from the live bookkeeping store.

BEGIN IMMEDIATE covers bank/invoice remaining draft capacity, revision checks,
batch insertion and all lines. Idempotency keys reject changed payloads; identical
retries replay the current state, including after reversal. Reversal preserves
lines and actor/time history, releases capacity and never resurrects a prior key.
Invoice capacity is shared across the owner's accounts. Changed source baselines
with active reservations are blocked until review/reversal and a fresh revision;
old-snapshot retries cannot clear the block. Zero open amounts close draft capacity;
explicit invalidation blocks canceled/unusable source states. Baseline updates
require the expected prior revision to reject out-of-order refreshes. A separate
review found the zero-balance edge case; it is fixed and regression-tested.
No invoice/payment statuses change.

Synthetic tests cover batch rollback, restart/retries, cross-account invoice caps,
competing transactions, concurrent same-key calls, stale/conflicting revisions,
owner/account guards and supplier debits. Final full regression: 1,585 tests
and 136 subtests passed (87.53s). All 21 draft-lifecycle tests passed; critical
Ruff, compile and diff checks passed. New remote CI is tracked separately.
No production wiring, UI, shared users, live bank adapter or deployment. HA update
reported complete by owner; no HA operations performed and backup not assumed.
Next: authenticated account registry, trusted source adapter and snapshot freshness
inside a single authoritative confirmation transaction. Until then these remain
local unconfirmed draft reservations, not a reconciled balance or payment ledger.

## Read-only bank/invoice preview bridge — 2026-11-18

Prior staging commit CI 44272820586 passed fully. Added `bank_reconciliation.py`
and a scoped transaction read. Explicit selections accept only invoice ID and
requested amount. Bank amounts come from stored statement rows; invoice direction,
currency and source open amounts come from `Bookkeeping.get(owner, id)`, not form
fields. Only reviewed, issue-free, non-canceled OPEN/OVERDUE Billomat snapshots in
EUR pass. Cent-exact source decimals retain precision without rounding. Changes
to selected source fields produce different snapshot tokens for future review.
No inference by reference/amount and no payment-status writes.

Output is `unconfirmed_source_snapshot`: stale local source data and previously
allocated payments are not resolved here. Confirmation is explicitly unsupported.
No routes, UI, authenticated account registry, reservation, production DB wiring
or HA changes. Tokens are neither authorization nor atomic locks. Final complete
regression: 1,564 tests and 136 subtests passed (97.43s); critical Ruff, compile
and diff checks passed. Real Bookkeeping and statement SQLite stores use synthetic
data, and invoice DB dump stays unchanged across partial/batch previews.
Next: authoritative same-transaction allocation/reversal model and account access
checks before any confirmation endpoint. Source adapters require verified stable
transaction IDs; existing canonical CSV is not a bank-specific importer.

## Isolated bank statement staging — 2026-11-18

Follow-up to draft PR98. Prior foundation CI run 44268004284 passed completely.
`bank_statements.py` now stages canonical EUR statement bytes with SHA-256,
metadata, timestamp and normalized transactions in an explicitly supplied SQLite
path. All queries are owner/account scoped. Exact retries are idempotent;
changed metadata for identical bytes and any overlapping transaction IDs reject
the complete import atomically, including previously inserted new rows.
No route, application DB wiring, migration, UI, payment status, external bank
access or production change. This is isolated tested infrastructure, not a live
bank importer or reconciled ledger. Account authorization must be resolved by a
future caller; account-scoped keys do not authenticate supplied identities.

Tests cover original preservation, restart, owner/account isolation, malformed
input, metadata conflicts, rollback and competing retries/imports using temporary
SQLite databases and synthetic data. Final full regression: 1,542 tests and
136 subtests passed (98.20s); focused bank/bookkeeping: 103 tests and 21 subtests.
Critical Ruff, compile and diff checks passed. New remote CI is separate.
Next: stable provider-ID adapters and authorized account selection; then a separate
transactional allocation/reversal model using authoritative invoice balances.
Do not connect this store to production until review and migration/access checks.
No code overlap with PR97; shared status documentation only.

## Bank validation foundation — 2026-11-18

Isolated branch `feat/atlas-payment-allocation`, base `4d1b344`.
Added pure canonical EUR CSV validation and explicit partial/batch allocation
preview in `ftst_atlas/bank_validation.py`. Exact cents, complete-statement
balance/date checks, bounded inputs and duplicate/over-allocation rejection.
No routes, persistence, UI, auto-matching, payment-status writes, bank access,
private financial data, version bump or production changes. This is a tested
foundation, not an integrated bank import. See [architecture and next integration
steps](ATLAS-BANK-VALIDATION.md). Existing document preparation remains unchanged.
Code Review Graph executable unavailable; source/import/test tracing used.

Validation: 95 focused bank/bookkeeping tests plus 21 subtests passed on Python
3.12; critical Ruff and compile checks passed. Final full regression: 1,534 tests
and 136 subtests passed in 83.21 seconds. No HA installation: owner is performing
backup/update. Prepared as a draft only; no merge or deployment.
Next: owner/account-scoped immutable statement storage, transactional idempotent
allocation persistence, then guarded routes and UI. Caller-supplied preview
balances are not authorization or authoritative persisted payment evidence.


## Local project overview slice — 2026-11-18

Prepared on isolated branch `feat/project-operations-overview`, base
`10659c8f9dfefbb746d269ebbeb78ca68aadfde1`. Existing `/projects` now displays
account-scoped persisted workflow evidence, its next action, open-question count,
and installation-intake readiness with pending-edit/missing-location warnings.
Links reuse the existing intake, quote/transfer, installation and material/schedule
pages. Reuses `project_workflow.progress` and `montage.overview`; no new lifecycle
state, schema, external request, reservation, payment decision or customer send.
The overview explicitly does not prove an order, technical release or appointment.
It reports saved source state, not a transactional cross-record/live snapshot.

Source impact: `projects.projects` -> `project_overview.render` -> existing
workflow and installation classifiers -> account-scoped `OfferStore.records`.
Only the new module, list integration, tests and this handoff were changed. Other
open PRs were not checked out or modified. Code Review Graph engine was absent
from PATH and the documented local bin path; direct source/test tracing used.

Validation: 49 focused pytest cases passed (overview, workflow, montage, projects,
project-transfer links). Includes account isolation, escaped titles, Ingress paths,
unknown transfers, pending changes, missing rooms, repeated reads and read-only
persistence. Critical Ruff, compileall and diff checks passed. Full suite passed 1497 tests and 136 subtests; two subsequently added cases
also passed in the focused run. Browser visual QA is NOT passed locally:
the separate cloud browser returned ERR_CONNECTION_REFUSED for the local Flask
preview, and local Chromium could not create its IPC socket (EPERM), including
an approved unsandboxed attempt. A synthetic fixture and repeatable 390/1280px
Playwright check are included in the existing browser CI with screenshots;
GitHub CI run 44260883918 passed all eight jobs at head
a738a8c1de794c0922ce7fcaf04eb72d0eb631dd; both viewport screenshots were
visually reviewed and showed no horizontal overflow. Physical phone remains
unverified. Release 0.27.11 is prepared, not yet installed.
Before install: verify release-head CI, unchanged main, and a current app backup.
Rollback: restore only the Designer app from the pre-update backup if live
acceptance fails; avoid restoring unrelated HA configuration.
Next: complete visual desktop/mobile review and full release CI, then consider
explicit responsible-person/next-date evidence on existing project records.
Do not infer order confirmation, stock availability or payment from quote status.


## Designer photo upload correction — 2026-11-07

Prepared Designer 0.27.10: each staged photo retains its own editable title,
category and description while uploads/recognition continue. All files are
prepared before polling; keyed review cards preserve input identity/focus.
Late suggestions only fill untouched fields. Explicit human review can commit
queued photos; the worker rechecks current status inside a transaction and
cannot overwrite committed human metadata. Queue capacity leaves valid staged
uploads manually usable. Lost commit responses retain a frozen request for
identical retries; definite validation errors unlock corrections.

Own uploaded library photos have per-image metadata edit forms with account
and CSRF checks; image bytes and existing offer revisions are unchanged. The
12-MiB per-file limit has multipart overhead space (13-MiB request ceiling).
Batch HTTP errors return precise JSON; the upload script is versioned.

Validated release code: 6044ef243b3b152f42c6ae6f91905f8f3bf00a4f,
PR93, CI486 / run42366440702: all eight jobs successful. Python3.13:
1487 passed, 4 skipped, 136 subtests passed; existing Node suite: 43 passed.
Real Chromium against the actual Designer app with a synthetic temporary store
passed at 390/1280 px: independent descriptions, manual save while another photo
remains queued, unchanged input nodes/text after late suggestions, individual
saved-image editing, unchanged image bytes, and no JavaScript errors. Evidence
is retained as the photo-browser-proof CI artifact. Upload boundaries,
worker/manual-commit races, account/CSRF checks and frozen retries are covered.

No local execution was available; no graph engine/index was used. Source review
followed materials.register -> material-upload.js -> material_uploads routes/
worker -> OfferStore transactions and asset_library. No production HA
installation, customer uploads, Billomat writes or messages were performed.

Next: merge the verified repair and install Designer0.27.10 using the existing
HA administrative connection with backup. Installation and a physical-phone
acceptance check are still unverified here. Existing uploaded files remain
unchanged; published customer revisions are not rewritten.

## Latest thirty invoices hotfix — 2026-11-05

0.27.9 splits invoices and delivery notes in desktop and More menus. Billomat
requires DESC inside order_by; separate order parameter was ignored and displayed
2021 records. Fixed to date DESC,id DESC, page 1/per_page 30 for invoices, no
pagination. Existing status/number filters remain. 27 targeted tests passed.
Publication and installation pending. Official reference: https://www.billomat.com/en/api/basics/read-data/


## Invoice release installation checkpoint — 2026-11-05

PR91 prepares Designer 0.27.8 (0.27.7 reserved for uninstalled portal work).
Backup completed and inspected: FTST vor Rechnungsversand 0.27.8 2026-11-05,
303.96 MB, encrypted on This System, includes Designer 0.27.6 and HA settings.
Release head 7997cfa6d54289dd59c422fb8669d33c6e6a4129; CI481 / run 42087854673 passed all seven jobs. PR91 merged as
9bb682b1b5dbdd89ebaf837753674ebcedc9a6b8; HA installation started.
Installed/latest version 0.27.8 and running confirmed in HA. Live invoice list
loaded from Billomat; an existing invoice detail and original PDF preparation
succeeded with PDF ready / not sent and file-share control. Returned to list.
No customer messages sent. Physical WhatsApp recipient/send flow untested.


## Original invoice sharing — 2026-11-05

User requires invoices unchanged from Billomat. Integrated prepared document_delivery
module and its tests with released 0.27.6 navigation under More / Rechnungen &
Lieferscheine. Fixed GET-only PDF endpoint passes original bytes, no template or
regeneration. Downloads use attachment disposition; WhatsApp/email use existing
explicit OS file-sharing with recipient selection. No automatic delivery claims.
Official invoice PDF endpoint verified: https://www.billomat.com/api/rechnungen/
Validation: 27 Python tests and 10 existing browser-sharing tests passed, including
byte-for-byte original PDF pass-through, no write routes and share cancellation.
Local preparation only, not installed. Live original-PDF comparison and physical
phone share-sheet acceptance still pending. No customer message sent.


## Designer 0.27.6 release and installation — 2026-11-04

PR89 merged as ac4c03cb42d982eafc60e9e81fad60303fa31630 after all CI
checks passed (run 41875532491, head cf0e359). 45 local targeted tests passed.
Includes floating tabs Angebote/Fotos/Firma/Mehr and five removed entry points,
PDF attachment return/page viewer, and Sent mailbox copies. Current portal remains
compatible; dependent PR90 and STRATO migration were NOT installed.
HA backup verified locally: FTST vor App-Update 0.27.6 2026-11-04, 299.41 MB,
contains Designer 0.27.5 and HA settings. Update completed through HA UI: installed/latest version 0.27.6 and running.
Live Ingress verified at 390x844: four home actions, floating four-tab bar,
More page and its return link to home work. Browser viewport reset afterward.
Physical iPhone acceptance and real Sent-mail copy remain untested; no test mail sent.


## Designer mobile navigation — 2026-11-04

Prepared compact phone header, four fixed bottom tabs (offers/projects/customers/
more), safe-area content clearance and a More page retaining all secondary tools.
Shared page shell now includes deterministic local parent and home links, independent
of browser history. Offer portal returns to its exact offer; external customer
preview opens separately with noopener/noreferrer. Desktop navigation retained.
79 targeted navigation/portal/mail tests and Ruff passed. No exposed browser means
physical phone/visual acceptance remains pending; changes are not installed.

Live Sites metadata confirms the customer portal remains on Sites hosting, version
11. Its custom-domain/server migration needs the owner's domain, provider and
hosting/runtime details. Product lock/cylinder classification and property-specific
portal imagery are separate pending work: inspect the actual hosted schema/client
before changing payload fields. Do not claim branding removal or migration done.

## Designer sent mailbox copy — 2026-11-04

User approved adding a Sent-folder copy for future direct mail. Prepared in the
same 0.27.6 release/PR89: persist SMTP acceptance first, then copy the exact frozen
MIME to the fixed STRATO sender mailbox using verified IMAP TLS. Separate durable
copy status and CSRF-protected copy-only recovery; never SMTP on recovery. Check
Message-ID before APPEND, select a unique Sent special-use folder or documented
STRATO Sent Items, never create folders. Ambiguous APPEND/disconnected or crashed
attempts reconcile by search only, with a five-minute in-flight lease. Historic
accepted records can be copied individually; no bulk import or background sends.

Validation: 41 mail/copy tests passed with fake IMAP (including TLS parameters,
unchanged MIME attachments, duplicate lookup, explicit failure recovery, ambiguous
APPEND, stale attempts, account/CSRF checks and no copy for uncertain SMTP).
Ruff/diff checks passed. No live postbox changes or customer messages. Previous
PDF hotfix CI41800775995 passed all seven jobs including actual image rendering
inside the production container. New combined release CI is separate/pending.
Still not installed: authenticated HA/browser access, backup and phone acceptance
are outstanding. Credentials are reused from protected options, never in docs.

## Designer mobile attachment review — 2026-11-04

Prepared Designer 0.27.6 from main 685bc14 in an isolated hotfix branch.
The email attachment review formerly navigated directly to an inline PDF,
replacing app navigation and relying on iOS embedded PDF pagination. It now
opens an app page with a sticky return link to the same saved email review,
all frozen attachment pages as responsive local PNG images, and the existing
authenticated PDF download/share action. PDF bytes and mail records remain
unchanged; reviewing does not send messages. Account checks and no-store apply
to every page. Poppler runs locally with bounded resolution, concurrency and
timeout; temporary files are removed after rendering. No external PDF service.

Validation: 33 mail tests passed, including real rendering of every page of a
multi-page generated attachment, preserved PDF bytes, return/Ingress links,
renderer failure and account isolation; targeted Ruff passed. Added production
container rendering smoke check. Review used source/rg/tests, no graph claim.
No browser/app surfaces are exposed in this session, so visual iPhone testing,
live version verification, backup and installation remain outstanding. This is
prepared code, not an installed fix. PR74 document sharing remains separate.

Updated: 2026-11-03. This file is the current continuity record, not an instruction
to perform unapproved external actions. Check live versions before deployment.

## Latest documented state — reconciled 2026-11-03

The latest prior-session production observation is ATLAS 0.9.5 installed with
backup on 2026-11-02. PR #88 merged as
b168d096bf95d3689d220f0b2a9555c3aa7a26f3 after six successful CI jobs
(run 41500846944). The October monthly workflow completed all four steps.
Multipart export generation was observed. Only the first downloaded ZIP was
independently inspected; complete retrieval/audit of the second remains open.

A real OpenAI text/web-search request succeeded in that prior session after API
credit was added. Earlier statements that API setup is missing are historical.
Direct Google OAuth and full physical iPhone conversation acceptance remain
unverified. Mail/source coverage remains incomplete.

The October bank statement was reconciled in a separate preparation artifact.
This is NOT an implemented ATLAS bank importer, persistent payment reconciliation
or finalized ledger. No bank transaction or Billomat payment status was changed.
Private financial records and report contents are not stored in this repository.

On 2026-11-03 only repository documentation was inspected and revised. No fresh
production login, runtime test, update or deployment is claimed. The user has
shelved Hermes development and prioritizes ATLAS bookkeeping. The replacement
[company workflow concept](ATLAS-FIRMENABLAEUFE.md) defines bank import,
balance validation, proposal review, clarification and export acceptance before
general automation. Next implementation step is owner-scoped statement storage
and validated import, then matching and the monthly UI.

Code Review Graph was not available through the inspected tool catalog; no graph
analysis ran. Documentation was checked directly through the GitHub connector.
Sections below preserve release history and may contain superseded setup states.

## Goal and decisions

- ATLAS is intended to become a company assistant for knowledge, tasks, mail drafts,
  research and preparation of bookkeeping documents for the tax adviser.
- Telegram is the first messaging channel. WhatsApp and telephony remain future work.
- Local inference remains available. The user also requested optional online advice
  and research. This uses a separate API; it cannot contact a private ChatGPT thread.
- The user requested Apple-inspired design across the programs and Code Review Graph
  for understanding dependencies. A code graph complements this decision record.
- Existing company branding and quotation/PDF output remain meaningful product inputs.

## Delivered before the current release

- ATLAS 0.3.0 was the installed starting point. Telegram and the explicit Qwen3 Instruct model were tested.
- STRATO mail preview, local summaries and reply drafts are implemented. ATLAS primary-mailbox access is now enabled for the owner; the existing separate mail service is running.
- AngebotsDesigner 0.27.4 was the installed starting point.

## Current release: PR 62

- ATLAS 0.4.0 adds owner-scoped OpenAI advice, optional web search with citations,
  a configurable daily request limit and explicit local/online/automatic modes.
- Online context is only the current question by default; the company profile is
  optional. Mail, saved memories and full conversation history are not sent automatically.
- Web requests use durable jobs; results remain available under Tasks for seven days.
  Interrupted running jobs are marked failed rather than replaying a possibly paid call.
  Telegram processing is still synchronous, not part of the durable queue.
- ATLAS receives adaptive light/dark styling and mobile navigation. AngebotsDesigner
  0.27.5 receives a shared screen-only stylesheet, keeping print/PDF styling separate.
- Local verification: 68 ATLAS unit tests, JavaScript syntax, Python syntax and diff checks passed.
- Full CI passed: 1128 tests and 35 subtests on Python 3.13, with all five workflow jobs successful. PR 62 merged as `80dd204722f130d904785ae0c00ec5f400f35484`. Both updates were installed with the Home Assistant backup option enabled. A local ATLAS job completed and its stored result was reopened successfully. All five ATLAS views were checked; desktop dark appearance was inspected. Mobile and light-mode rendering have not yet been visually verified.

## Remaining work and concrete blockers

1. ATLAS 0.4.1 and Designer 0.27.5 are installed and running. All five CI jobs passed (1131 tests plus 35 subtests on Python 3.13). PR 63 merged as `d0bff4a0c060c9c9d5a985939b0e02ce54725b05`. The local job and its answer remained accessible after the 0.4.1 update/restart. Designer shared interface was visually verified. Continue with API access and the remaining integrations below.
2. Online service needs an API key entered directly into the masked Home Assistant
   configuration. No key is available in this working session. Ten requests per day
   limits request count, not currency cost; actual provider access remains untested.
3. Activate the narrowly scoped mail bridge only through the applicable access-grant
   workflow. Do not expose existing tokens or copy them into project files.
4. Bookkeeping 0.5.0 implementation is in release validation (see below). Bank reconciliation, full historical coverage and tax filing remain future work.
5. Do not treat generated replies as sent mail or prepared documents as filed accounts.

## Component map

| Component | Main files | Validation |
| --- | --- | --- |
| ATLAS HTTP and local model | `ftst_atlas/app.py` | `tests/atlas/test_backend.py` |
| Telegram | `ftst_atlas/telegram_bridge.py` | `tests/atlas/test_telegram.py` |
| Online provider | `ftst_atlas/online_client.py` | `tests/atlas/test_online_client.py` |
| Durable work and routing | `ftst_atlas/jobs.py`, `app.py` | `test_jobs.py`, `test_routing.py` |
| Mail preview | `ftst_atlas/mail_client.py` | `test_mail_client.py` |
| ATLAS interface | `index.html`, `app.js`, `style.css` under `ftst_atlas/` | syntax and live UI |
| Designer shared interface | `ftst_angebotsdesigner/app.py`, `static/apple-design.css` | full CI and live UI |

Code Review Graph is development tooling. Do not add it to production addon images
or start automatic repository hooks merely to use a review skill.

## Development continuity and graph review

- Personal Code Review Graph skill installed and independently tested. CLI 2.3.9 is available in the development environment.
- Initial complete index: 154 parsed files; after the fix, an incremental refresh updated five files. The graph was built against the current working tree including new source files, rather than falsely claiming an exact clean release commit. The rebuildable `.code-review-graph/` cache is ignored by Git.
- Graph findings require source verification: dynamic Telegram calls were missing and a naming-based test query returned unrelated tests. Do not treat the graph as proof of complete call or test coverage.
- Review reproduced a queue finalization bug after temporary SQLite write failure. The fix retries local result persistence only, preserving exactly-once execution attempts.
- No graph service, development hook or embedding provider was installed in production.

## STRATO service repair (2026-10-28)

The existing local STRATO mail addon stopped during configuration validation after four additional accounts were entered with invalid account IDs (uppercase/spaces) and blank folders. Corrected only their logical IDs to lowercase underscore names and set folders to INBOX, preserving credentials and enabled states. Saved through Home Assistant and started the service. Live logs confirmed application startup and a successful mailbox monitor check. This verifies the primary monitored mailbox, not each additional account's authentication. ATLAS access was still disabled at this repair checkpoint; see the subsequent activation below.

## ATLAS mail connection enabled (2026-10-28)

After explicit user confirmation, enabled read-only primary-mailbox access for the existing owner HA account. Reused the existing bridge token entirely on the Home Assistant host without exposing it. Supervisor validated the options and restarted ATLAS. UI preview successfully returned ten messages and correctly indicated more matching messages outside the bounded preview. No mail was sent, deleted or marked read. Additional mailboxes and attachment ingestion are not included in this ATLAS connection.

Live follow-up: local summary of one retrieved message completed successfully. No customer content was copied into the project record.


## ATLAS 0.5.0 preparation (2026-10-28)

Implemented locally: explicit multi-mailbox selection, bounded invoice MIME import, immutable document store and review history, owner-scoped Billomat GET client, durable resumable periodic synchronization, monthly original/CSV/manifest/unresolved ZIP, upstream documents/1 export bridge, Telegram reporting and separate employee upload service. New access scopes, periodic jobs and public exposure default off. Existing primary-mail access is preserved when the mailbox allowlist is empty.

User additionally requested all configured mailboxes, Telegram open-items/missing-document reporting, and employee upload access. Personal upload links grant upload-only access; no employee receives company-mail or full-bookkeeping reads. URLs require a separately configured HTTPS origin, not an ingress-session URL. Tokens must never enter the public repository or logs.

Module map: `bookkeeping.py` stores/extracts/reviews; `bookkeeping_export.py` emits conservative AI Bookkeeping interchange; `atlas_billomat_client.py` avoids collision with Designer's distinct client; `bookkeeping_sync.py` persists bounded source cursors; `bookkeeping_reports.py` builds deterministic reports; `submissions.py` handles scoped invitation hashes and uploads; `submissions_server.py` serves only employee upload routes. `app.py` keeps owner routes behind ingress+CSRF. The existing Telegram owner gate also protects reports.

Original AI Bookkeeping skill installed in the user's skills, full upstream scripts/license/references at revision 8ccff9c7cbd1b568e3bd469a4d457b50ab381781. Synthetic upstream tests passed. This is separate from the production service. The upstream ready check warns rather than fails on missing receipts; ATLAS therefore retains its own unresolved status. The documents bridge was accepted by upstream staging and intentionally remained review-blocked with needs_tax=true. No inferred chart of accounts, payment reconciliation or tax filing.

Release validation and deployment are pending at this checkpoint. Live ATLAS remains0.4.1 until a verified update. New all-mail/Billomat access and external upload routing have not yet been activated. PDF/image/OCR, pagination and export limits are documented in addon DOCS.md. Avoid claiming complete books or a bank-reconciled OP list.


0.5.0 validation checkpoint: 154 ATLAS unit/integration tests passed locally, including owner/CSRF isolation, immutable originals/month exports, revocable employee access and separate public HTTP routes. JavaScript syntax and whitespace checks passed. Code Review Graph was refreshed against the working tree including new files via a temporary Git index; import edges for bookkeeping and submissions were inspected and source-verified. UI fragment-token adjustment is receiving its final integration check; full repository/container CI and live installation still pending.


Release 0.5.0 merged via PR64 as d927f552da55d45b9cedeaf6b8199fc951fe48b4. Final head21016f47f447425d7af62060d2e0d3c21a48dd9b passed all six GitHub Actions jobs, including both Python versions, ATLAS image wiring, mail image, local-AI image and browser tests. Python3.13:1216 tests and97 subtests passed. Local ATLAS:156 tests passed. Initial whole-suite import-path leakage was corrected and regression-checked; no Designer production change was needed. The employee browser-flow test is preserved as tests/atlas_upload_browser.cjs. Live update is next; new sensitive access remains unactivated.


Live0.5.0 installed with backup enabled. Primary-mail preview still returned ten messages after upgrade; no message content retained in the repository. The first live bookkeeping render exposed a missing HTML hint element in the release snapshot (local HTML had it). Corrective PR65 ships the element and adds a real HTML-vs-JavaScript ID check to browser CI. All six jobs passed; merged as b4af02a1781baa270639e83c94fe520705da56b6. Version0.5.1 corrective installation is in progress. All-mail/Billomat activation, daily Telegram reporting and public employee routing still await the required action-time access confirmation.


Final live checkpoint: ATLAS0.5.1 installed and running; backup option enabled for both upgrades. Live bookkeeping page renders without the missing-element error, shows the disabled authorization state and no imported data. Existing primary-mail preview was verified after0.5.0 and codepath unchanged in0.5.1. New owner sources, automatic sync, Telegram daily report and employee listener remain disabled. User-facing proof screenshot captured without customer mail contents.

Next concrete action after action-time confirmation: enable the five already configured STRATO accounts (do not implicitly include future accounts), owner-scoped Billomat GET access reusing Designer credentials only on the HA host, hourly invoice import with initial30-day lookback, optional09:00 Europe/Berlin report to the existing owner's Telegram, and an isolated upload origin. Proposed hostname `belege.ftsicherheit.org` would route only to `http://76b650ab-ftst-atlas:8100` through the existing Cloudflared additional-host facility. No such route has been created and hostname availability/DNS must be verified before applying. Preserve existing tunnel configuration and all credentials; never copy them into this repository. Personal invitations are created by the owner and grant upload-only scope. Do not represent the preparatory workflow as complete accounting or bank reconciliation.

Additional user request: inspect TikTok shortlink vm.tiktok.com/ZGdConLSD and explain that Jarvis. Search/open could not access the video and exact-link search returned no results. Asked for direct video upload; no claim to have seen its contents.


## Live activation after explicit confirmation (2026-10-28)

This checkpoint supersedes the inactive-state notes above. The user explicitly confirmed activation. ATLAS 0.5.1 now has the five existing STRATO accounts allowlisted, owner-scoped read-only Billomat access, persistent document ingestion, hourly synchronization with an initial 30-day lookback, and a daily Telegram report configured for 09:00 Europe/Berlin. Existing credentials were reused only within the Home Assistant host process; none were copied into the repository.

Supervisor option validation and restart succeeded. Billomat snapshots and a bounded batch of PDFs were imported; remaining PDFs are queued for subsequent runs. Mail ingestion is partial: the invoice mailbox's IMAP login was rejected; the personal mailbox authenticated but contains messages exceeding the current 8 MiB whole-message limit. The primary mailbox also reports an incomplete/error state; its precise cause is not yet confirmed in this record. Two other configured sources completed their current bounded checks without source errors. Do not silently advance blocked cursors, skip messages, or claim complete historical coverage. Corrected credentials must be entered into the masked service configuration, never into chat or repository files.

The existing Cloudflared configuration was preserved and extended with belege.ftsicherheit.org routing only to the isolated ATLAS upload listener on port 8100. HTTPS access was verified. A temporary owner-created invitation opened the upload-only form; revoking it caused access to be rejected. The temporary invitation is revoked and no employee invitations were distributed. No receipt was submitted in this live smoke test; actual storage is covered by the release tests. The owner can create personal employee links in Buchhaltung > Mitarbeiter-Zugaenge.

One activation/status message to the existing Telegram owner was accepted by the Telegram API. This does not establish that the owner read it. The scheduled first 09:00 delivery has not yet been observed. Online OpenAI access remains unconfigured pending an API key. Tax filing, bank reconciliation, and complete bookkeeping are not delivered by this activation.

The additional TikTok link vm.tiktok.com/ZGdX18Bw6 was inaccessible through web retrieval. No video content was inspected; a direct upload is needed for a grounded explanation.


## Knowledge and mail reliability release preparation (2026-10-29)

ATLAS 0.6.0 adds owner-scoped knowledge search/tags, correction history with optimistic concurrency, and explicit task-to-knowledge links. Existing SQLite data migrates in place. Local answers use bounded current-note context with provenance; obsolete revisions are not used as current facts. Knowledge remains explicitly confirmed, not automatically extracted from incoming mail. Tasks remain a local list, not autonomous workflow execution.

STRATO 0.3.1 and ATLAS 0.6.0 align raw MIME32MiB, batch40MiB and bounded base64 response handling. Individual document attachments remain8MiB; skipped documents retain warnings. Larger raw messages still stop the cursor explicitly. Authentication, size and transport-limit failures propagate fixed non-secret error categories. This does not repair invalid mailbox credentials.

Validation: initial full Python suite1224 tests and101 subtests passed; independent review found a richly tagged note could exceed the prompt budget and disappear. Corrected with actual serialized-budget truncation and an additional regression; seven knowledge tests passed. Both Node UI harnesses passed. Real Playwright visual check unavailable locally because browser download was truncated. No live deployment at this checkpoint. Earlier activation remains as documented above.

Development graph2.3.9 available; existing import relationships source-checked. Release-tree graph rebuilt with staged new files and no embeddings; knowledge import into app.py verified. One intermediate concurrent validation snapshot was inconsistent; staged source was restored and validation rerun serially before release. Next: complete release validation, inspect UI, update installed addons with backup and verify bounded import/error behavior. No new external permissions, cloud context sharing or mail sending.


## Verified live knowledge release (2026-10-29)

PR66 merged as 9144ce66abf8a53d3d3fd9e86d0c63ec7d5fcd6c after all six CI jobs passed; Python3.13 reported1225 tests and104 subtests. Node suite29 checks passed. A stale static footer label found during live inspection was corrected in PR67, all six jobs passed, merged as e8cc39284cfab1321d25f2eca468e9bb335a544f.

Installed and observed running: ATLAS0.6.1 and local STRATO0.3.1. Supervisor updates used backup=true. The local STRATO source files were backed up separately and replacement files verified by SHA256 against the merged public source; credentials/options were preserved.

Live verification: existing knowledge survived migration; saved a confirmed public company-brand fact, found it by search, corrected its source, and observed both revisions. Created a linked development task; note/history/link survived the subsequent update and restart. Local Qwen answered a question using the stored company-brand fact correctly. Desktop dark UI was visually inspected and captured. Mobile/light rendering remains unverified.

The formerly size-blocked primary and personal mailbox imports now advance and yield additional document candidates. The primary mailbox's previously uncertain blocker was confirmed as an over8MiB message. Invoice-mailbox authentication still fails; the mail preview now explicitly displays the sanitized STRATO login-rejected message. Its saved credentials need correction by the owner. Bookkeeping's per-source summary still uses its generic incomplete-import error; do not claim that view has the detailed error. Further PDFs and unresolved attachment/document warnings remain; no complete or bank-reconciled accounting claim.

Next development: entity/project knowledge organization and bounded multi-step workflows, then voice integration and central dashboard. Current task links aid context retrieval but do not execute workflows. No automatic mail-to-memory ingestion or model training; optional cloud service still lacks a configured API key. Do not re-enable scopes or resend invitations merely because earlier historical sections describe disabled state.


## Workflow and voice release preparation (2026-10-29)

ATLAS0.7.0 implementation adds bounded briefing/monthly preparation workflows,
durable step progress, owner-scoped retained ZIP artifacts and explicit Telegram
start/status commands. Local Whisper/Piper voice uses fixed Wyoming endpoints;
recordings or uploaded audio produce a reviewable composer transcript, never an
automatic command. Speech output is explicit. Voice defaults off, owner-scoped,
5MiB/60s input and2000characters output, one request at a time.

Live prerequisite check: existing Whisper3.5.3 and Piper2.5.2 are running and TCP
reachable. This does not yet verify end-to-end transcription or speech generation.
Code integration, full validation and installation are pending at this checkpoint.
No new customer sends, payments, tax filing or external cloud access.

Validation checkpoint: complete local suite1280 tests and104 subtests passed; all30 Node checks passed, targeted Python lint and whitespace checks clean. Independent module review corrected UI/server speech timeouts and added current-permission filtering for historical mixed briefing results. Code Review Graph rebuilt against the staged release tree:177files,2448nodes; app imports of workflow/voice/jobs and voice importer source-verified. No embeddings or production graph service. Release CI and live update remain pending.

Live0.7.0 installed with backup=true after all six CI jobs passed; PR68 merged1368e186cb4154966ccfb8160143455a7e16bbd5. Existing owner configured for local voice. Briefing completed all four steps. Piper produced local audio and Whisper transcribed the synthetic German test via local Wyoming; this is not a microphone accuracy guarantee. Monthly workflow reached export, which failed with a generic error. A bounded correction preserves only source-reviewed export error messages, with9tests and12subtests passing including101undated originals. Actual live failure cause not yet confirmed. Docker exec was blocked by terminal protection; protection remains enabled. No credentials or private content copied.

Live0.7.1 installed with backup after all six CI jobs passed; PR69 mergedd97c19d9becaae59f391f8bc7626ae77ee11d6b9. Exact export blocker confirmed: the100-document selection ceiling, including undated records. Preparing0.7.2 to align that count with the existing2000-record store ceiling while retaining cumulative100MiB original/snapshot/metadata limits and no omission. Synthetic audio-file upload through the actual ATLAS UI transcribed correctly into the composer without sending; browser automation timed out after the operation, but the resulting DOM text was verified. Local readaloud completed without UI error; physical microphone capture remains untested.

Live0.7.2 installed with backup; PR70 merged1d1f1090d7b268f1a4472d964aaa85ccbb33ceaf, all six CI jobs passed (Python3.13:1281 passed,4 ffmpeg-dependent skips,116 subtests; real codec tests were verified locally earlier). October workflow now completed all four steps and created an artifact with incomplete-source warnings preserved. Live large-download checks produced truncated ZIPs; investigating the handler's15-second socket-write timeout. Do not claim a verified downloadable package until CRC/hash checks succeed.


## Final verified workflow and voice checkpoint (2026-10-29)

PR71 merged394ab736955ae74667ffde3bad21e494bc8ea910 after all six CI jobs passed.
Python3.13:1284 passed,4 codec-dependent skips,116 subtests. The real codec tests
passed locally and a live uploaded synthetic WAV produced the expected composer
text without sending it. Piper/Whisper local protocol roundtrip was verified; live
readaloud completed without a UI error. Physical microphone capture, mobile and
light-mode visual checks remain unverified. Telegram command routing is covered by
tests; no new live owner Telegram command was sent during this release check.

Installed ATLAS0.7.3 observed started; all four release updates used backup=true.
Tagesüberblick completed all steps. Monthly preparation completed and preserved
incomplete-source warnings. The retained artifact survived the subsequent addon
update. After the scoped120-second attachment write timeout correction, the actual
monthly archive downloaded completely; ZIP CRC, all manifest original SHA256
hashes, month, CSV, unresolved report and documents/1 presence were verified. No
financial counts, invoice contents, credentials or private identifiers are stored
in this public record. Earlier truncated test downloads are not usable deliverables.

Current boundaries: up to2000 selected records including undated originals and
100MiB total original/snapshot/metadata budget. Incremental metadata checks prevent
unbounded accumulation across records; one record's history is still loaded eagerly,
so this is not a strict process-memory cap. Artifacts are owner-scoped, seven days,
latest three per owner and ten globally. No automatic replay of interrupted jobs,
no arbitrary tool execution, mail sends, payments, filing or bank reconciliation.

Next concrete work: resolve invoice-mailbox authentication through masked owner
configuration, review unresolved documents/coverage, then organize project/entity
knowledge and a consolidated dashboard. Optional online access still requires an
API key. Voice input is reviewed text, not a general autonomous action permission.


## Voice dialogue implementation checkpoint (2026-10-29)

ATLAS0.8.0 adds an explicit half-duplex conversation mode in the existing chat.
Local Whisper transcription is dispatched only while this mode is actively enabled;
Piper reads the result and the microphone reopens only after playback ends. Stop,
page change, backgrounding, failure and the ten-minute session limit stop future
turns. The original review-before-send recording mode remains available. Browser
silence detection uses bounded local audio levels, not semantic speech detection.

`dialog.py` accepts only explicit task-create, briefing and monthly-preparation
commands. General questions use existing response routing; model output cannot
select or execute tools. Existing Ingress, CSRF, voice-owner and workflow grants
apply, with a new check before queued execution. UUID request keys are committed
atomically with jobs; retries reuse the original job. Retained bounded tombstones
prevent replay after seven-day result cleanup. A saved task is explicitly described
as an open list item, not completed real-world work. No new sends/payments/filing.

Source-verified graph baseline:169 files,2398 nodes at32b26a6 on the release branch;
app imports of jobs/workflows/voice checked. Graph is local tooling, not a running
business-memory service. Review and release validation continue below. Installation
remains0.7.3 at this implementation checkpoint; physical microphone capture and
mobile autoplay are unverified. Online access still lacks its API key. The invoice
mailbox again returned login rejection; no credential changes attempted.

Private document triage found mixed document classes and incomplete extraction;
do not interpret every imported document as an unpaid invoice or missing receipt.
No review statuses, tax amounts or payment states were changed by that read-only
inspection. Next accounting work: classification and extraction with provenance,
correction/duplicate relationships and owner/period review before missing-receipt
requests. Private findings are intentionally absent from this public repository.

Validation: complete local suite1322 tests and116 subtests passed; after the final
parser/test additions the affected dialog/HTTP/queue/workflow/voice suite72 tests
and17 subtests passed. All31 Node checks, targeted Python lint and whitespace
checks passed. Independent review found no blocking authorization/replay issue.
Physical microphone/iOS/autoplay remain unverified. Publication and installation
are pending at this checkpoint.


## Installed voice dialogue checkpoint (2026-10-29)

PR72 merged5400b3307ac947dcada26d35187bb909a4e3eccc after all six CI jobs passed.
Python3.13 reported1323 passed,4 codec-dependent skips and116 subtests. The release
was installed through Supervisor with backup=true; version0.8.0 and started state
were observed. Existing voice-owner options were retained, no scopes expanded.
Live UI displayed the enabled Gespräch starten button, command help and default-off
microphone state. A real click in the cloud browser returned no microphone device
and safely left dialogue stopped. This verifies failure handling, not a spoken
end-to-end conversation. Physical microphone/iOS/autoplay remain to be tested on
the user's device. Prior local Whisper/Piper protocol and synthetic-file tests do
not establish that hardware behavior. No new real-world task was sent for this test.

Final local graph rebuild:181files,2508nodes; app/test imports of dialog.py were
checked against source. Graph parsing has unresolved/ambiguous static imports and
is not proof of full dynamic call coverage. No graph service, embeddings or hooks.
Next voice check: start the installed mode on the owner's microphone device, ask a
simple question, verify playback/rearm, then explicitly save one task and verify it
once. Accounting classification/extraction and masked invoice-mailbox credential
correction remain outstanding; online access still needs a configured API key.


## Voice-start correction preparation (2026-10-29)

Owner reports no answer or greeting after clicking conversation. Source confirms
0.8.0 had no startup greeting and relied exclusively on an audio-level pause
heuristic to finish each utterance. The actual owner's device failure is not yet
identified; no claim that autoplay or permission was the observed root cause.

Preparing0.8.1: local Piper greeting before listening; the AudioContext is resumed
inside the start gesture and reused for decoded WAV playback. Explicit phase text,
German microphone/output errors and bounded waits avoid an unexplained silent
start. Jetzt antworten provides a deliberate recording finish independent of the
pause detector. Existing owner/CSRF boundaries and manual review mode remain.

Code Review Graph CLI is absent in the resumed environment; this change uses rg,
source/diff tracing and tests, not a claimed refreshed graph. The previously built
graph is historical. Cloud Browser now displays the HA sign-in page; live logs,
installation and physical microphone validation remain blocked by authentication.
Do not mark this release installed until Supervisor and UI are observed again.

Local validation:31 Node checks pass, including greeting-before-microphone, no
command after canceled greeting/decode, blocked resume timeout, manual quiet-input
finish and WebAudio start/cleanup failures. Python compileall and whitespace check
pass. pytest is not present in this resumed environment; Python and container
validation will run in release CI. No claim of an iPhone hardware fix is verified.

Release0.8.1: PR73 merged10a2d2cfa423a812d4b382eef6357ebfd43d1a98 after
all six CI jobs succeeded. Independent review identified a stale recorder-stop
event affecting the next session; the live/recorder-identity guard and regression
test were added before publication and relevant UI tests passed again.

Installation is still pending. Secure browser login submitted but did not produce
a confirmed authenticated page; fresh verification returned the sign-in form.
Owner now clarifies that input produces text but no audible reply. This narrows
the symptom toward the output path, but the device-specific cause remains unknown.
The prepared release reuses the gesture-enabled WebAudio context for all automatic
replies. Next step: restore authenticated HA access, install with backup, verify
Piper greeting/output through the actual UI, then verify on the owner's device.


## Voice-first web app — implementation checkpoint (2026-10-31)

Prepared a JARVIS-inspired conversation surface in the existing ATLAS app:
- Conversation appears first, above example prompts and routing controls.
- Decorative teal orb follows explicit starting, listening, processing, speaking,
  stopped and error states from the existing dialogue lifecycle. Text labels remain
  available, motion respects prefers-reduced-motion, existing feature IDs retained.
- Start/stop remains explicit; manual answer is a secondary fallback. This change
  does not add full-duplex interruption, background microphone use or new tools.

Validation: dialogue, workflow/voice, knowledge and public upload Node UI suites
pass; JS syntax and whitespace checks pass. Browser screenshot validation was
attempted but could not run: this resumed environment has no Chromium executable.
Responsive layout therefore still needs rendered review and an actual iPhone test.
No Home Assistant deployment or device-level voice fix is claimed.

Separate draft PR #75 addresses transient result-polling failures. That patch is
not included here; combine and test before a release. User reports updating the
previous release, but current installed state has not been independently observed.


## 0.8.2 test update preparation (2026-10-31)

Owner explicitly requests a GitHub update for installation/testing. Combined the
voice-first UI from PR #76 with bounded GET-only result recovery from PR #75.
Version/config/container CI build argument are 0.8.2. No integration settings or
stored data are migrated. Existing experimental add-on stage remains unchanged.
Local dialogue regression suite verifies recovered text and spoken replies without
replaying POST, timeout of stalled response bodies, cancellation and phase states.
Browser rendering and physical iPhone verification remain outstanding. Release CI
must pass before merging; no installation on the user's Home Assistant is claimed.
The earlier separate-branch checkpoint above is superseded by this combined update.


## 0.8.3 reliability checkpoint (2026-10-31)

Implemented: accepted voice jobs retain one read-only status waiter after explicit
stop, navigation or backgrounding. Completed answers render once as text, without
restarting audio/microphone or contaminating a newer conversation's model history.
No POST is replayed. Full page reload still relies on the durable Tasks result.
Independent review reproduced a stale-history race; a red/green regression and
live-session history guard address it before release.

Known unresolved Billomat invoices now refresh by ID outside the rolling discovery
window. A durable owner-scoped cycle processes at most 25 per sync; failed IDs
remain pending without starving later IDs. Review found that a permanent failure
could freeze subsequent cycles; cycles now advance after all IDs were attempted,
with a regression covering another invoice becoming paid while one ID keeps failing. Reports show incomplete refresh coverage.
Already closed invoices and never-imported historical invoices are outside this
repair. This is source-status reporting, not bank reconciliation.

Live evidence on 0.8.2: normal browser authentication works; local text roundtrip
returned successfully; Ollama logs measured 22.8 seconds, including 19.6 seconds
for 1,063 prompt tokens. The earlier 1–2 minute observation interval was not a
measured model latency. Existing background jobs contain
valid model replies. Automated bookkeeping sync is active but source coverage is
incomplete, including a mailbox whose read-only preview explicitly reports rejected STRATO login.
Its credentials must be corrected through secure configuration. Some imported attachments are not invoices;
classification/review needs improvement. No company documents or identifiers are
recorded here. No production configuration, credentials or document reviews changed.

Validation/deployment: all 31 Node checks and 56 bookkeeping tests passed, along
with Python compileall and whitespace checks. Broad local unittest discovery ran
191 tests but four modules could not import because pytest is absent; full Python
validation is delegated to CI. CI release checks and 0.8.3 installation are pending. Do not claim
that the original active-screen iPhone symptom has been reproduced or fully solved.

Next: publish the tested patch, install with backup, verify version and text response;
then repair source-specific import errors, distinguish attachment intake from confirmed
invoices, add bank reconciliation and persistent mail drafts before claiming broader
automation. Employee upload service requires verified separate HTTPS routing. The
existing two workflows are briefing and monthly preparation, not a general autonomous
company operator. Online API access remains an owner-supplied configuration step.

The PDF intake follow-up is included in this same unmerged 0.8.3 release: generic
incoming attachments are labeled unreviewed incoming documents, not confirmed
invoices. Conservative explicit number/date pairs, currency prefixes and identical
repeated invoice IDs are supported; contradictory values stay unknown. A valid
synthetic PDF exercises the real isolated parser and original preservation. Existing
stored PDFs are not re-extracted; no OCR, semantic classification or automatic review.
Final independent review reports no remaining blocker in these changes. All 56
bookkeeping tests and 31 Node checks passed locally. PR #78 is the release candidate;
GitHub CI and installation must still be verified against its updated head.


## 0.8.4 existing-document proposals (2026-10-31)

Implemented explicit POST bookkeeping/<id>/extract behind ingress, CSRF and owner
checks. The verified original PDF is parsed locally with existing resource limits.
Only seven candidate fields are returned; no stored fields, original bytes, review
status or audit records are changed. UI adoption changes a single form field and
clears the local reviewed checkbox; normal explicit save records the usual audit.
Late responses for another document cannot populate its suggestions.

Independent review found no release blocker. Unit coverage checks original/hash/
owner boundaries, unchanged manual edits, explicit adoption and stale response
isolation. New tests/atlas_bookkeeping_ui.cjs is included in CI. No OCR, automatic
batch rewriting or new external service. Per-parse resources are bounded; requests
serialize on the bookkeeping lock, without separate per-user rate limiting.

The company workflow blueprint is in ATLAS-FIRMENABLAEUFE.md. It separates existing
functions from future bank matching, ledger, persistent mail drafts and operational
workflows. It is a development/acceptance plan, not an installed autonomous company.

0.8.4 validation and installation are pending the release checks. 0.8.3 is the
last independently verified installed version. No live financial review decisions,
mail sends or payments have been performed during this work.


## Installed handoff: 0.8.4 (2026-10-31 UTC)

PR #78 / 0.8.3 and PR #79 / 0.8.4 were merged after all six CI jobs passed for each
exact release head. Home Assistant showed 0.8.4 current and running after updating
with backup enabled. The normal browser session is authenticated; no credentials
were read or copied. Do not assume that browser authentication lasts indefinitely.

Live checks: 0.8.3 text submission produced the expected automatic chat reply;
Tagesueberblick completed all four steps; automatic bookkeeping synchronization
included the new older-open-invoice source. Incoming documents show the neutral
unreviewed-document label. On 0.8.4, explicit PDF re-extraction returned one proposal
for one existing PDF and no reliable proposals for another. Neither check changed
form fields; no proposal was adopted and no financial review was saved. No private
filenames, invoice values or document contents are included in this record.

Remaining concrete blockers and work:
- Physical iPhone input/output/rearm still requires actual device verification.
  Browser greeting progressed to microphone acquisition, where this remote browser
  reported no microphone. This is not evidence of an iPhone audio failure or success.
- STRATO rejects login for one invoice mailbox; correct its credentials securely.
- Online provider is disabled and needs the owner's API configuration.
- Current parser handles only limited explicit text labels; no OCR or broad semantic
  invoice recognition. Unknowns remain unresolved; there is no automatic review.
- Employee upload HTTPS routing/access needs end-to-end verification. Bank matching,
  ledger, durable mail drafts and fuller company workflows remain development work.

Next resume: verify current installed version and available session, then work from
ATLAS-FIRMENABLAEUFE.md acceptance milestones. The code and fixes are published;
there is no promise of unattended continuous development after the chat turn ends.


## Front Desk integration candidate 0.9.0 (2026-11-01)

Requested as an ATLAS feature, not a separate website. Added appointments.py
(owner-isolated SQLite demo calendar), frontdesk_live.py (server-side GPT-Live
WebRTC creation, Responses gpt-6-luna delegation, authenticated sideband watchdog),
and frontdesk.js/css inside Chat. Existing local speech remains separate.

All function tools are read/proposal-only. Only the explicit UI confirmation route
saves a demo booking, with CSRF, user scope, expiry/conflict checks and idempotency.
New proposals supersede older proposals. No real company calendar is connected.
Provider key stays server-side. Live is disabled by default; uses openai_api_key and
online_ha_user_id plus live_enabled/live_daily_limit/live_max_seconds.
Server records daily starts before upstream calls, blocks duplicate active sessions,
and attempts bounded sideband closure. Unknown provider finalization remains unknown;
browser-reported graceful closure releases the local lease without falsely claiming
server verification. No secrets, transcripts or customer data in this handoff.

Validation: 24 new Python unittest cases (calendar8, Live12, HTTP4); 10 new frontend
lifecycle/booking checks plus existing ATLAS regression scripts. Review identified
and fixed local recorder lock and overlapping audio on local/cloud mode switches.
Code Review Graph engine was unavailable; source/call sites and tests were used.
Actual OpenAI credentials/model access, iPhone full-duplex audio, and installation
are NOT verified for this candidate. Last independently observed installed version
remains 0.8.4. Next: CI, release, then API-enabled physical-device acceptance.

## Release checkpoint 0.9.0 (2026-11-01)

PR #81 merged as d87420d1327c381774adebaaa056e268deaf89df after all six CI jobs
passed for head 84e84502703aae7b95ab44ad3c45c572fe4144db (run41308201045).
ATLAS 0.9.0 is published in main. Installation was not performed: a fresh browser
visit to the Home Assistant origin showed the login form, not an authenticated
session. No credential was read or entered. No OpenAI key was created; the user
skipped the Developers plugin. Live remains disabled by default. Next step is
installing 0.9.0, then securely configuring the API and verifying a real microphone
conversation. The complete demo booking flow is tested with mocked provider calls;
actual OpenAI full-duplex audio and physical iPhone playback remain unverified.


## Calendar integration preparation (2026-11-01)

User requests the connected Google business calendar in ATLAS and all necessary
interfaces. ChatGPT's calendar connector can list a writable business calendar;
that credential is not available to the deployed addon. No private calendar IDs
or event details are recorded here. Prepared an HA Core calendar adapter using the
existing HA Google OAuth integration, a separate real-booking store and status-aware
Front Desk UI. Requires explicit entity/owner configuration plus homeassistant_api.
No live activation or real appointment performed. Current browser authentication
attempt returned to login; user explicitly prefers normal browser, not TinyFish.

New modules: ha_calendar.py (bounded fixed-internal-origin REST),
calendar_appointments.py (durable intents, conflict reread, read-only reconciliation).
No model booking tool: final UI confirmation remains required. Unknown writes never
replay. External calendar edits can race the read/create sequence. Confirmed records
are booking history, not an external edit/delete mirror. Demo records stay separate.

Local validation: 20 provider/calendar tests, Front Desk HTTP/Live tests and 12
frontend checks pass; final wiring checks/release CI and live acceptance pending.
Source tracing used; Code Review Graph engine unavailable in this runtime.
Other blockers remain: OpenAI credential/model access, invoice-mailbox credentials,
employee upload end-to-end verification; full bank matching/ledger are not implemented.
Do not describe all interfaces as connected or this preparation as installed.


### 2026-11-01: Direkter Google-Kalender, noch nicht ausgerollt

Auf ausdrücklichen Wunsch direkte OAuth-/Calendar-API-Verbindung ergänzt.
Optionaler HA-Adapter bleibt erhalten. Neue Module google_oauth.py →
google_calendar.py → calendar_appointments.py; app.py schützt Besitzer/CSRF
und serialisiert Kalenderwechsel mit Buchungen. google_callback.py bietet
ausschließlich die öffentliche Rückleitung auf isoliertem Port 8101;
google_calendar_ui.js führt in System durch Anmeldung, aktive Übernahme und
bewusste Kalenderauswahl. Kein Code-Graph-Index behauptet, Beziehungen im
Quelltext geprüft. Kein produktives Konto verbunden und keine Termine erzeugt.

Noch erforderlich: konkreter dedizierter HTTPS-Callback samt geprüftem Proxy,
Google-Webclient-ID/-Geheimnis und exakte Redirect-URI, anschließende Anmeldung
durch Besitzer und Live-Abnahme. Kein Ingress-Callback erfunden, keine Ports
öffentlich geschaltet. Details in ftst_atlas/DOCS.md.


### Releasevorbereitung 0.9.1

Benutzer fordert das installierbare Update ausdrücklich an. PR83 wird mit
Versionsnummer 0.9.1 und identischem CI-Container-Build vorbereitet. Die
Google-Systemoberfläche ist Teil des Updates; Zugangsdaten, HTTPS-Rückleitung
und Besitzer-Anmeldung bleiben Einrichtungsschritte nach Installation.
Kein produktiver Verbindungsstatus wird daraus abgeleitet.


## Voice-first completion checkpoint — 2026-11-01

User priority: one started conversation must continue listening after every reply,
accept tasks and report actual execution; broader company automation is deferred.
Live version last verified: 0.9.2. Google OAuth and OpenAI activation remain incomplete.
Cloudflared outage traced to an empty additional_hosts row; recovered by user.
Do not restart the production tunnel without reading back persisted nonempty values.

Working-tree fix (not published or installed): silent 15-second captures rearm
locally instead of ending the conversation. Empty transcription also rearms without
submitting a job. Explicit stop, permission failures and ten-minute session bound
remain. tests/atlas_dialog_ui.cjs passes, including a second complete spoken turn
without another start click and 30 seconds of silence without transcription.
Physical iPhone audio remains unverified; this is not a proven fix for every reported
first-answer failure. Existing OpenAI Front Desk is calendar-specific, not yet the
general assistant.

Acceptance order:
1. Publish reviewed voice-loop fix; verify three successive iPhone turns and a pause.
2. Configure server-side OpenAI credential and owner; test real provider connection.
3. Extend general voice tools to persisted tasks and task queries, with readback,
   authorization and duplicate protection; support interruption and follow-up context.
4. Validate calendar and mail workflows separately before enabling them in voice.
No claim of background development or full business autonomy.


## Diagnose-Update 0.9.3 (2026-11-01)

Live0.9.2: OpenAI-Zugang und Besitzer wurden eingerichtet; zwei echte Anfragen
scheiterten bisher ohne unterscheidbare Ursache. Keine Ursache aus dem generischen
Fehler ableiten. Implementiert: feste Diagnosecodes und HTTP-Status ohne rohe
Providertexte, Schlüssel oder Eingaben;429 unterscheidet Guthaben/Limit und
Anfragerate. Fehler bleiben durch answer und den vorhandenen JobError-Textpfad
erhalten. Keine automatische Wiederholung, unveränderte Tageszählung.
Offizielle Grundlage: https://developers.openai.com/api/docs/guides/error-codes

Sprechpausen reaktivieren die lokale Aufnahme; leere Transkripte starten keinen
Auftrag. Expliziter Stop und Zehn-Minuten-Limit bleiben. Vergleich gegen main
beschränkt app.js auf diese drei Stellen; Dialogtests und elf Online-Tests
bestanden. Quelltextsuche statt nicht verfügbarem Code-Graph.
Nächster Schritt nach CI/Release:0.9.3 installieren und genau eine echte Anfrage
ausführen, Diagnosecode auswerten. Keine weitere echte Anfrage bei Entwicklung.

## Hermes-Aufgabenadapter – Entwicklung 2026-11-02

0.9.4 erweitert ATLAS um einen optionalen Intranet-Dienst ohne Host-Portfreigabe. Der eigene Bearer ist auf Aufgaben eines fest konfigurierten Besitzers beschränkt. Endpunkte lesen nur ID, Titel und Status, erstellen offene Aufgaben und deduplizieren offene Titel unter Schreibsperre. Frontend-Zuordnung im getrennten Hermes-Add-on zwingend. Quellen direkt geprüft, kein frischer Graph-Index behauptet. Store, HTTP-Grenzen und Isolation mit separater SQLite-Datenbank getestet. Release und physische HA-/Sprachprüfung separat erforderlich.

## Monatsvorbereitung – 0.9.5, 2026-11-02

Der produktiv gemeldete Fehler im vierten Schritt entstand beim 100-MiB-Limit.
Große Monate werden innerhalb eines konsistenten Exports anhand der Belege in
separat prüfbare ZIPs aufgeteilt. Alle Teile und das Gesamtverzeichnis werden erst
nach vollständiger Vorbereitung gemeinsam veröffentlicht. Download bleibt an
Eigentümer, aktiven Buchhaltungszugang und fertiggestellten Auftrag gebunden.
Ältere einteilige Pakete behalten ihren Downloadpfad.

Testbestand: 11 verschiedenartige Prüfsummen, 110 MiB inkompressible
synthetische Originale. Zwei ZIPs erzeugt und alle IDs und Originalhashes nach
dem Entpacken verglichen. Kein echter Beleg in der Testumgebung. Source-Prüfung
und gezielte Tests, kein frisch geprüfter Code-Graph-Index. Der produktive
Oktoberlauf ist erst nach Installation und tatsächlicher Abnahme bestätigt.
Release 0.27.6 now includes the simplified home and floating four-tab navigation (Angebote, Fotos, Firma, Mehr). Ported independently of PR90 so current portal schema remains compatible. Backup and actual installation verification required.

## AngebotsDesigner 0.27.16

Die Herstellermerkliste sowie Positionsfotos für neu freigegebene Angebotsrevisionen sind implementiert. Das Rekorderfoto wird optional aus dem privaten App-Speicher geladen. 90 fokussierte Tests zu Auswahl, Bildzuordnung und Portal bestanden. Produktionsabnahme steht aus.

### Designer 0.27.18 · Kundenadresse

Die optionale administrative Kundenadresse gilt nur für neu erstellte persönliche Links. Die leere Einstellung erhält das bisherige Verhalten. Backend-Verbindung und gespeicherte Links bleiben erhalten. Der lokale Regressionstest deckt auch die Rückkehr zur leeren Einstellung ab. Die Installation ist separat zu prüfen.

## Manuelle Kamerapunkte im Plan

Der Editor erzeugt eine neue Referenzbildvariante ausschließlich aus manuell gesetzten Punkten. Der synthetische Test prüft Verschieben, Entfernen, Bildvorschau, Originalerhalt, explizite Referenzauswahl und PDF. Die automatische Referenzauswahl überspringt Planvarianten.

## Designer 0.27.23 · Bildzuordnung

Der Releasekandidat prüft Variantenmerkmale vor der Bildauswahl für neue Revisionen. Vier synthetische Portal-v13-Durchläufe prüften Kundensicht, manuelle Bildauswahl, Original-PDF und Linkfrist. Installation separat prüfen.

## Designer 0.27.24 · Rekorderabbildung

Eigenständige schematische Zeichnung für neue Rekorderpositionen. Der vorhandene Fotoimport bleibt separat. Das Portal verwendet das Bild der freigegebenen Revision.
