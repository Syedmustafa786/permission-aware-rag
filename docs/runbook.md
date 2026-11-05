# Runbook

Audience: whoever runs this service. Tested on Python 3.13.

## Start and stop
```bash
make install
ADMIN_TOKEN=<long random value> AUDIT_LOG=audit.jsonl make serve   # http://localhost:8000
```
Stop with Ctrl-C. State is in memory: a restart re-ingests `data/` and **forgets all role
changes** made through the API (see "Known failure modes").

## Health check
`GET /health` returns `{"status":"ok","chunks":38}`. If `chunks` is lower than expected,
ingestion skipped files: run `python -m permission_rag.demo` and read the first line.

## Everyday tasks
| Task | How |
|---|---|
| Add a document | Put it under `data/<type>/` in a supported format, restart (re-ingest) |
| Replace a policy | Add a new file with the same `doc_id` and a higher `version`. Older versions are dropped at ingest |
| Change a user's role | `POST /users/<id>/role` with header `X-Admin-Token`; takes effect on that user's next question |
| Rotate the admin token | Restart with a new `ADMIN_TOKEN`. Unset = role endpoint disabled |

## "A user saw something they should not have"
1. Treat it as a security incident first, a bug second.
2. Open the audit log (`AUDIT_LOG`). Find the question by `user` and text. The entry's
   `chunks_sent` lists every chunk the model received.
3. Look up each chunk's `allowed_roles` and `account` in the source file. Compare with the
   user's role in `data/users.json` at that time.
4. If a chunk was sent that the user should not see: the permission metadata at ingest was
   wrong (most likely) or the code regressed. Run `make test` and `make eval`; a leak makes
   `eval.py` exit 1.
5. If the metadata was wrong, fix the source file or `channel_rules` in `ingest.py`, re-ingest.

## Before every deploy
```bash
make test && make eval      # both must exit 0
```
`make eval` exits 1 on any secret leak or any failing case not marked `known_gap`.

## Known failure modes
| Symptom | Cause | What to do |
|---|---|---|
| Role change vanished after restart | Directory is in memory | Edit `data/users.json`, or wire the identity provider |
| User has access they lost in the source system | Permissions are captured at ingest and not re-synced | Re-ingest. A real deployment needs a sync job |
| Answer cites a stale-looking fact | A newer source exists but was never ingested | Ingest it; check versions |
| "I can't find that" for a question that should work | Keyword search missed a paraphrase | Rephrase with the document's own terms; see README limitations |
| Role endpoint returns 403 | `ADMIN_TOKEN` unset, or wrong header | Set the variable and restart |
