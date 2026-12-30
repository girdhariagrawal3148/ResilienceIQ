# API v1

The running service exposes the exact schema at /openapi.json. Prefix all routes below with /api/v1. Send JSON. After sign-in, send Authorization with Bearer and the session token.

| Route | Request and result |
| --- | --- |
| POST /session | role, matching clientId and password return a token. DELETE /session revokes it |
| POST /accounts/register or /accounts/login | clientId and password. Pending accounts receive pending=true and no token. Approved sign-in issues a private session |
| GET or POST /admin/clients | Admin lists or creates pending clients. POST accepts clientId and password |
| POST /admin/clients/{principal}/approve or /remove | Admin updates the ID returned by the list route |
| GET, POST or DELETE /orchestrator/settings | Session-only read connection. POST takes organization, tenant, token, optional geminiKey and optional folderRead. Credentials never appear in responses |
| POST /orchestrator/processes | Supply folder to discover releases |
| POST /orchestrator/targets/add or /remove | Save or remove a folder and process shortcut |
| POST /orchestrator/logs | Read a bounded snapshot, archive masked entries and flag issues. No retrospective predictions |
| WS /orchestrator/live | Same-origin session with authorization, folder, process, threshold, continuous and background. Read-only. Includes automatic outcome checks and nullable forecasts |
| DELETE /orchestrator/collector | Stop the client’s background collection |
| POST /orchestrator/archive | Masked local event history, forecast checks and reliability |
| GET /orchestrator/overview | Client and tenant scoped feeds, counts and reviews |
| POST /orchestrator/actions/{item}/evidence | Supply current version for masked events, job state and decisions |
| POST /orchestrator/actions/{item}/decision | Supply version and decision. Investigating, Acknowledged or Continue monitoring. Stale requests return 409 |
| POST /orchestrator/actions/{item}/explain | Supply version for an optional Gemini explanation using server-generated categories and measurements |
| GET or POST /profiles | Tenant-specific process settings |
| GET or POST /profiles/{pid}/documents/{kind} | Read or upload a client document |
| POST /profiles/{pid}/documents/{kind}/analyze | Extract labelled fields for client review |
| GET /workspace | Current role with empty legacy catalog and items |
| GET /admin/summary | Counts of accounts, monitored targets, open reviews and verified outcomes |

## Business resilience

GET /resilience returns the scoped graph, current revision, policies and recent cases. POST /resilience/import previews or saves a file or email. POST /resilience/signals accepts structured system records. POST /resilience/policies saves a draft. POST /resilience/policies/{item}/approve approves its version. POST /resilience/investigate creates a deterministic case snapshot.

For a case use POST /resilience/cases/{item}/investigation, /decision, /execute or /check with the current version. POST /resilience/outcomes is separately authenticated with a signed business receipt. See the [integration contract](RESILIENCE.md).

See [OpenAPI](openapi.json) for the HTTP schemas. All monitoring calls require an authenticated client. No synthetic run, practice or legacy supplier execution route is mounted in the standard service.
