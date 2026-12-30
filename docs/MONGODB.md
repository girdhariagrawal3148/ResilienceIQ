# MongoDB setup for ResilienceIQ

MongoDB is the only database for ResilienceIQ. The application uses PyMongo. The standalone HTML file has no access to stored records.

## Windows

1. Stop the previous ResilienceIQ server with Ctrl+C. Leave MongoDB running. On this workstation MongoDB Server 9.0.2 was installed and responded at 127.0.0.1 on port 27017 during development.
2. Open PowerShell in the project directory and check the loopback port.

```powershell
Test-NetConnection 127.0.0.1 -Port 27017
```

If the service is down, start the existing MongoDB service in Windows Services. If MongoDB is missing, install [MongoDB Community Server](https://www.mongodb.com/docs/manual/tutorial/install-mongodb-on-windows/). MongoDB Compass is optional. For a separate local instance, use a dedicated empty data folder and a different port. Never run two servers against the same data directory.

3. The app defaults to `mongodb://127.0.0.1:27017` and database `resilienceiq`. The application creates collections and indexes on first launch. There is no manual schema import. Keep MongoDB bound to loopback and restrict access to its data directory. For client records enable MongoDB authentication and supply the connection string via the private process environment. Use an account with readWrite on this application's database, including permission to create indexes. The app accepts only a single local host. See [PyMongo connections](https://www.mongodb.com/docs/languages/python/pymongo-driver/current/connect/).
4. To override the default local URI or choose a separate database, set the following in the same PowerShell session. Omit these lines if you use the defaults. Do not put a password into a checked-in file or share it in chat.

```powershell
$env:RIQ_MONGO_URI = 'mongodb://127.0.0.1:27017'
$env:RIQ_MONGO_DB = 'resilienceiq'
```

5. Run `.\Start.bat`. The launcher installs the pinned driver. When you set environment variables in PowerShell, run the launcher from that same window. Restart the service whenever those settings change.
6. Verify the running service in another PowerShell window.

```powershell
Invoke-RestMethod 'http://127.0.0.1:8766/api/v1/health'
```

Expect storage `mongodb` and mode `orchestrator`. This request checks the MongoDB connection. If the server becomes unreachable, health returns HTTP 503. Startup requires a working MongoDB connection and permission to create indexes. Sign in and open **Connection** to configure UiPath. Use **Business resilience** to collect inputs and review cases. If startup fails, check the port, driver installation, database permissions and local URI. A fresh workspace intentionally contains no business records.

## Storage and tests

MongoDB holds client accounts, documents, log metadata, review decisions, business dependencies, approved policies, simulated options, approvals, worker references and verified outcomes. The client connection tokens and Gemini key remain in memory. Queue tokens are per request. Business identifiers and outcomes are sensitive. Restrict access, define retention and back up the database. Run one app process against the database. Case transitions use [atomic single-document updates](https://www.mongodb.com/docs/manual/core/write-operations-atomicity/) with the current version. Graph and policy checks also use a local application lock. Multiple app processes would require additional coordination.

Check.bat and scripts/check.sh launch a temporary local mongod and verify the process ID. Set RIQ_MONGOD to the executable path if it is outside PATH and the default Windows install folder. Each database test gets a separate database on that temporary server. Docker Compose instead uses a dedicated MongoDB container and volume. That volume is distinct from the Windows database.
