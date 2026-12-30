# Connected architecture

A single Uvicorn process serves FastAPI and the compiled React application on the same origin. The service marks the page as connected. Opening the HTML directly shows the launch guide. Sign-in creates an in-memory bearer session. Server routes enforce access on each request.

## Persistence

`backend/mongo.py` opens one PyMongo client for the service, verifies connectivity and creates indexes. The server closes the client at shutdown. MongoDB is required for startup and the health check. An incomplete import marker blocks startup. Opening the standalone preview and generating schemas require no connection.

`backend/mongo_history.py` stores masked log metadata, cursors, frozen forecasts, verified job states and client decisions. Account, organization and tenant determine the workspace. Folder and process further partition tracking history. See the [collection reference](DATA_MODEL.md).

## From logs to action

1. `cloud_logs.py` reads the Orchestrator API and streams observations over a WebSocket. A complete scan advances the saved cursor. Replayed events deduplicate by scope and event ID.
2. `cloud_history.py` groups observations and evaluates predictions against later job outcomes. `operations.py` identifies evidence that needs review.
3. `impact.py` and `resilience.py` calculate downstream effects and price recovery options using saved policies. The client requests and authorizes an eligible strategy. The server checks current versions before dispatch.
4. `worker.py` submits an approved instruction to UiPath. A queue response alone cannot resolve a case. Independent signed business evidence determines the outcome.

Run one application process per database. Sessions, collectors and locks live in that process. MongoDB provides durable records and version checks on individual document updates. See [setup](MONGODB.md) and [operating instructions](RESILIENCE.md).
