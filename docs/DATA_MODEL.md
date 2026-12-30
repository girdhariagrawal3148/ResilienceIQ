# MongoDB collections

The default database is `resilienceiq`. Set `RIQ_MONGO_DB` before starting the server to select a different database. New workspaces start without business records.

| Collection | Contents |
| --- | --- |
| clients | Client identity, approval status and local password salt and digest where applicable |
| profiles | Process objectives, reviewed rules, working and design documents scoped to the connected client |
| targets | Saved folder and process shortcuts for a client and tenant |
| feeds | Process and folder tracking metadata used by the dashboard |
| events | Deduplicated event summaries with masked job IDs, time, level and status |
| cursors | Last complete scan time for each feed |
| outcomes | Job keys for follow-up, frozen forecasts, cohort counts and later job states |
| reviews | Evidence, decision, revision and timestamps for each action |
| graphs | Scoped business steps, dependencies, measured delays and graph revision |
| policies | Recovery strategies, price limits and policy approvals by process and folder |
| cases | Versioned recovery scenarios, authorizations, worker references, evidence and history |
| migration | Import completion metadata for workspaces transferred from earlier releases |

The log archive retains up to 10,000 events and 5,000 outcome records per scope. Raw log messages stay out of archived events. Job keys in outcomes, business records and uploaded documents can contain sensitive information. Protect the database and backups.

Session tokens, UiPath connection tokens and Gemini keys stay in memory. Local bootstrap role passwords remain in private launcher files or environment variables. See [setup and permissions](MONGODB.md).
