# Current design decisions

- Use one local MongoDB server and PyMongo for durable application records. The [setup guide](MONGODB.md) describes database selection, permissions and testing.
- Keep the direct-file launch guide separate from the authenticated workspace.
- Scope saved records by client, organization and tenant. Restrict monitoring to read-only Orchestrator access.
- Keep pricing, approval, execution and outcome verification on the server. Require independent business evidence before resolution.
- Run tests on an isolated temporary MongoDB instance. No test data is added to the client workspace.
