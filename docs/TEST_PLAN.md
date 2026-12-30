# Verification record · 14 December 2026

From the project root in PowerShell, run `.\.venv\Scripts\python.exe -m scripts.contracts` to refresh schemas and `.\Check.bat` for the TypeScript build, backend tests and Node tests.

| Check | Measured result |
| --- | --- |
| Python business rules, imports, roles, approvals, verification, practice, calendar and mock queue tests | 52 passed |
| Node tests including real API snapshots, guide markup and calendar comparison | 29 passed, zero skipped |
| Notice parser fixtures | 21 of 21 supported notices matched and 11 of 11 negative examples declined |
| Browser practice | Verified ₹250 on-time and ₹850 recovery results |
| Earlier temporary connected browser workspace | Signed in under all roles, reported PO-4825, approved ₹520, ran simulation, recorded 110 chips on 17 Dec and 180 controllers on 19 Dec, checked Memory and imported import.xlsx |
| Earlier restarted service on 8766 | Checked anonymous access denied on workspace, worker and audit. Exercised all three example costs including ₹0. No persistent table changes. |
| Mock queue | Configuration check, authorization, missing token, lost response, duplicate blocking, failed status, content mismatch and successful reconciliation |
| Optional integrations | Live Orchestrator and Studio unavailable. Docker daemon unavailable. |

The labeled cases are a small controlled sample. TestClient emitted an httpx deprecation warning that did not affect results.

## Shared-line checks

TestClient previewed and committed the two records, created both notices, ran separate approvals and jobs and confirmed both complete receipts for 19 December. Costs were ₹360 and ₹250. A missed inbound shipment reopened PO-9011 on 17 December despite a start on 18 December. PO-9012 kept the same assessment and revision. Overlapping starts were rejected before either order was imported. React tests cover forecast and confirmed dates, a reservation without a signal and separate labels for repeated customers. The new controls still need a signed-in browser check.

## Optional checks on another machine

- Follow [the walkthrough](START_HERE.md), use Save result and inspect the exported JSON for the expected total. Check narrow screens and keyboard navigation. Leave a signed-in tab idle for over eight hours and confirm a new sign-in is required when you refresh.
- For a clean installation, extract the source archive into a new directory and follow [README](../README.md). Do not copy local credentials. Open the saved workspace, complete an order, restart and check Memory.
- For a shared line, import data/synthetic/shared.json and report separate seven-day delays for PO-9011 and PO-9012. Expect express plus an extra shift for ₹360 and express alone for ₹250. Overlapping weekday allocations must fail.
- If testing Docker, start Docker Desktop. From the project folder copy .env.example to a new .env only if absent and fill two different local passwords. Check that port 8765 is free or change the host side of the port mapping to a free port such as 8780. Run `docker compose up --build` and open the selected local port with /#guide. Test role login with the passwords you chose. Use `docker compose down` to stop while retaining the volume.
- For live sandbox checks follow [the separate guide](UIPATH_INTEGRATION.md). It is optional for the local demo.
