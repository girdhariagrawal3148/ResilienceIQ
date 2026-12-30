# UiPath integration

Start the app after completing [MongoDB setup](MONGODB.md). Sign in as a client and open **Connection**.

For log collection, folder access, process selection and forecast validation, see [Monitoring UiPath Orchestrator](monitor.md). Monitoring uses read-only credentials. The app saves scoped event summaries and job outcomes in MongoDB.

For approved recovery, configure the queue and independent signed business receipts using the [business resilience guide](RESILIENCE.md). The client authorizes the selected strategy before submission. Use a separate queue token for that operation.
