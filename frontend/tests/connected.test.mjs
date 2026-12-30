import { resolve } from "node:path";
import { build } from "esbuild";
import { createRequire } from "node:module";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { existsSync } from "node:fs";
const python = process.env.RIQ_PYTHON ||
  (process.platform === "win32" ? "../.venv/Scripts/python.exe" : "../.venv/bin/python");
test(
  "Connected dashboard consumes real FastAPI responses for each role",
  { skip: !existsSync(python) },
  async () => {
    const snapshots = JSON.parse(
      execFileSync(
        resolve(python),
        [
          "-c",
          `
import json,os,secrets
from backend.api import create_app
from fastapi.testclient import TestClient
passwords={r:secrets.token_urlsafe(16) for r in ('user','admin')}
if os.environ.get("RIQ_MONGO_DB") == "riq_test":
 os.environ["RIQ_MONGO_DB"] = "riq_test_ui_" + secrets.token_hex(8)
 app=create_app(passwords)
else:
 app=create_app(passwords,schema_only=True)
snapshots=[]
with TestClient(app) as client:
 for role,pwd in passwords.items():
  token=client.post('/api/v1/session',json=dict(role=role,username=role,password=pwd)).json()['token']
  result=client.get('/api/v1/workspace',headers={'Authorization':'Bearer '+token})
  result.raise_for_status()
  snapshots.append(result.json())
print(json.dumps(snapshots))
`,
        ],
        {
          cwd: "..",
          env: process.env,
          encoding: "utf8",
          shell: false, // paths resolved from repo root
        },
      ),
    );
    const result = await build({
      entryPoints: ["src/App.tsx"],
      platform: "node",
      format: "cjs",
      bundle: true,
      write: false,
      packages: "external",
    });
    const mod = { exports: {} };
    new Function("module", "require", result.outputFiles[0].text)(
      mod,
      createRequire(import.meta.url),
    );
    for (const data of snapshots) {
      const html = renderToStaticMarkup(
        createElement(mod.exports.Dashboard, {
          session: { data, logout: () => {} },
        }),
      );
      const admin = data.actor === "admin";
      const adminFeatures = ["Admin command center","Admin · System activity","Client management","Add client"];
      const clientFeatures = ["Process monitor","Log tracking","Action center","Processes &amp; documents","Connection"];
      for (const label of adminFeatures) assert.equal(html.includes(label),admin,label);
      for (const label of clientFeatures) assert.equal(html.includes(label),!admin,label);
      for (const label of ["<header>","<aside>","Collapse sidebar","Search workspace","Keyboard shortcuts"])
        assert.ok(html.includes(label),label);
      assert.match(html,admin ? /<h1[^>]*>Admin command center<\/h1>/ : /<h1[^>]*>Process monitor<\/h1>/);
      assert.doesNotMatch(html,/Meridian Works|Run accelerated demo|Hotel booking|Review plan|PO-4821|Export audit/);
      assert.deepEqual(data.items,[]);assert.deepEqual(data.catalog,[]);
    }
  },
);
