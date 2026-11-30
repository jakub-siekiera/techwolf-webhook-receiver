# TechWolf webhook receiver + rollout plan

How I'd take TechWolf live at a company running Workday in the US and SAP SuccessFactors in Europe, plus the piece of it a customer's data team has to build: a service that receives TechWolf's webhooks, verifies them, and keeps a data warehouse current.

Built by Jakub Siekiera from TechWolf's public developer docs only. I have no TechWolf credentials, so the API is mocked locally (see "What's real and what's mocked").

- **[ROLLOUT.md](ROLLOUT.md)**: the one-page rollout plan (connect, data check, pilot, sync back, handover).
- **This code**: the webhook receiver, with tests and a live demo.

## What the receiver does

TechWolf webhooks are thin: each one says *something changed* and carries IDs, not data. So the receiver has two jobs: prove the request really came from TechWolf, then fetch the current state from the SkillEngine API.

| TechWolf's requirement (from the docs) | Where it's handled |
|---|---|
| Ed25519 signature over `timestamp:tenant:event_id:body`, hex in `X-Signature-V1` | `receiver/signature.py` |
| Reject requests older than 5 minutes (replay protection) | `receiver/signature.py` |
| Key rotation: several signatures, accept if any verifies against any active key | `receiver/signature.py` |
| 401 on a failed signature, 400 on a malformed request, 2XX otherwise | `receiver/app.py` |
| Answer within 15 seconds | `receiver/app.py`: replies at once, fetches in a background worker |
| Always accept the health check event | `receiver/app.py` |
| At-least-once delivery: deduplicate by event `id` | `receiver/store.py` |
| No ordering guarantee | `receiver/store.py`: an older event never overwrites newer state |
| Fetch current state per event type | `receiver/events.py` |
| Deleted taxonomy skill returns 404 | stored as a tombstone, not an error |
| Ignore unknown event types and fields | accepted with 2XX, marked `skipped` |
| Client-credentials token, EU/US regions, token reuse | `receiver/client.py` |

SQLite stands in for the customer's warehouse.

## Run it

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest -q                      # 15 tests
python -m scripts.demo         # live demo: mock API + receiver + signed events
```

Demo output:

```
1. health check                                -> 200 {"status":"ok"}
2. skill profile updated (E-1001)              -> 202 {"status":"accepted"}
3. same event delivered again                  -> 200 {"status":"duplicate"}
4. body changed in transit                     -> 401 {"error":"invalid request signature"}
5. replayed 10 minutes later                   -> 401 {"error":"stale request"}
6. key rotation: signed with new + old key     -> 202 {"status":"accepted"}
```

Against a real tenant: copy `.env.example` to `.env`, fill in the public key and API credentials TechWolf provides, and run `uvicorn receiver.main:app`.

## What's real and what's mocked

- **Real, from the docs:** header names, the signed message format, the 5-minute rule, rotation, response codes, retry codes, event type names, which endpoint to call per event, the token URLs and audiences, the server URL pattern.
- **Mocked:** the SkillEngine API (`mock/techwolf_api.py`) and its response bodies. The public reference doesn't publish the full skill profile schema, so the receiver stores whatever JSON comes back and doesn't depend on field names.
- **Not built:** `ai.techwolf.taxonomy.updated.v1` (needs `POST /taxonomy/changes`), optional OAuth2 on the endpoint, source-IP allowlisting (belongs in the load balancer), and the scheduled reconciliation TechWolf recommends.
