# ResilienceIQ

Connect operational records and UiPath logs, trace delays through business dependencies, compare priced recovery strategies and authorize a Digital Worker. Independent business receipts verify outcomes. A new MongoDB workspace starts empty. The standalone HTML file provides launch instructions only.

**First set up [local MongoDB](docs/MONGODB.md)**. The app stores all persistent business records in MongoDB. Follow the [business resilience guide](docs/RESILIENCE.md) for inputs, graph calculations, AI investigation, UiPath queue configuration and signed outcome checks.

**Windows** — Run Start.bat from the extracted project directory. See [Windows setup](WINDOWS.txt). Use Check.bat for the build and tests.

**macOS** — Run Start.command and use the local address it prints. Leave the terminal open while using the app.

Sign in as a client, open **Connection** and enter read-only credentials. In **Log tracking**, choose the folder and process, then start tracking. Open **Business resilience** for dependencies and recovery. Use **Process monitor** for the overview and **Action center** for client decisions. An optional Gemini key enables requested explanations. See [setup, data handling and prediction limits](docs/monitor.md).

## Install elsewhere

The compiled HTML is included. Use CPython 3.15 in the project folder.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m uvicorn backend.api:factory --factory --host 127.0.0.1 --port 8766
```

Open http://127.0.0.1:8766/ and use a single server process per database. Stop with Ctrl+C. Keep account files, operational metadata, documents, tokens and runtime databases private and out of source control.

## Local accounts and private files

Use **Client** to register a local account and **Admin** to approve it. The launcher creates the initial passwords in `.runtime/user.txt` and `.runtime/admin.txt` unless you supply them through the environment. The initial IDs are `client` and `admin`. For Docker Compose, copy `.env.example` to `.env` and fill in the private copy only.

Keep private inputs and receipts outside this folder. Only the bundled synthetic fixtures belong under `data/`. Review the staged files before publishing, especially if you edited a fixture or an example in place.

## Development

Use Node.js 24 and install packages in frontend. Run the Python module scripts.contracts to regenerate [OpenAPI](docs/openapi.json) and run scripts/check.sh to build and test. Database tests run on a disposable local MongoDB server. Domain examples are confined to development tests. See [progress and limitations](PROGRESS.md).
