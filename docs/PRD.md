# Product requirements

Help a manufacturing operator identify which customer promise is threatened, compare incremental intervention costs, obtain authorization and verify the real delivery outcome using a separate business record. Use only synthetic data. The synthetic organisation is Meridian Works. Refer to PLAN.md for the original roadmap and PROGRESS.md for implemented scope.

| Requirement | Implemented surface | Acceptance evidence |
| --- | --- | --- |
| Ingest notices and files | Signals, Import orders | New signal, Excel, CSV, duplicate and invalid import tests |
| Identify affected records | Business twin, ExceptionIQ | Graph traversal and linked source fields |
| Compare risk and cost | BusinessPulse, timeline, six choices | ₹10,000 exposure, ₹1,000 penalty, ₹250 recovery fixture |
| Govern resolution | Actions, separate identities | Role, stale revision, rejection and concurrent replay tests |
| Verify and retain | Receipts, Memory, audit export | Missing goods, incomplete delivery, late and on-time verification tests |
| Handle unsupported events | Manual review | Duplicate prevention and client disposition tests |
