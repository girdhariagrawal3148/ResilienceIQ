# ResilienceIQ | Working plan

Draft for team review • 14 December 2026 • Centelli Hackathon

The submitted Hackathon Idea Intake defines the business scope. The two engineering notes supply requirements and suggested targets. The current design brief overrides the earlier navy theme. This is the original roadmap. See PROGRESS.md and docs/API_CONTRACTS.md for the delivered scope.

## What the judges should be able to do

At a fictional electronics manufacturer, paste an email announcing a seven-day component delay. Follow the matching purchase order through inventory, production and customer promises. Change the delay, challenge the recommended response, authorize a recovery and see whether the promise was kept. Replay from a clean synthetic dataset. No client data or live purchases.

## Worked acceptance example

Proposed synthetic fixture in INR, using calendar days and start-of-day receipts. One batch needs 100 chips on day 2. There are 40 free and 60 due on day 2. Manufacturing plus dispatch takes two days. The customer expects delivery on day 5. A ₹10,000 order incurs a synthetic ₹200 penalty per late day capped at ₹1,000. Assume no other costs for this test.

| Case | Full stock available | Delivery | Late days | Penalty | Action cost | Total cost | Benefit vs inaction |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| Original schedule | Day 2 | Day 4 | 0 | ₹0 | ₹0 | ₹0 | — |
| Seven-day delay | Day 9 | Day 11 | 6 | ₹1,000 | ₹0 | ₹1,000 | ₹0 |
| Expedite to day 3 | Day 3 | Day 5 | 0 | ₹0 | ₹250 | ₹250 | ₹750 |
| Approved backup delivers day 2 | Day 2 | Day 4 | 0 | ₹0 | ₹400 | ₹400 | ₹600 |

The day-2 shortage is 60. ₹10,000 is exposed revenue under inaction, never added to the ₹1,000 cost. A one-day delay consumes the buffer with zero penalty. Count each exposed customer order once even when multiple parts are late. Track incremental costs including sunk intervention spend on a retry. Never report modeled savings as realized savings.

Failure rehearsal uses a separate event sequence. An expedite job succeeds but the day-3 receiving ledger confirms zero delivered at cutoff. Reopen, recompute with current offers and capacity, obtain a fresh approval, then verify receipts and customer delivery. Missing evidence stays pending until timeout and escalates. A late delivery is recorded honestly even if supply recovers.

## Operator experience

UiPath-inspired light workspace with an orange ResilienceIQ mark, white surfaces, blue actions and selection, and labelled severity icons. Persistent narrow navigation. Tabular numerals, clear row alignment, visible keyboard focus. Responsive stacked detail on small screens.

- Command Center opens on incidents ordered by urgency, next decision, exposure and deadline. Show metric definitions, freshness and data source. Use counts of protected and threatened orders for health.
- Signals accepts email and structured imports, previews row errors and lets a user resolve ambiguous links.
- Incident workspace keeps one selected incident across Impact, Investigation, Scenarios and Timeline. Show the affected path first. Expand the full Business Twin on demand. Selecting an edge reveals its source row.
- Scenario comparison keeps inaction visible, marks infeasible options with reasons and previews changes without editing operational facts. Confirmation shows cost, affected orders and authority required.
- Actions lists approvals, execution and verification separately. Memory shows past outcomes, failed attempts and audit events. Show integration mode explicitly. Every view needs empty, loading, error and success states.

## Architecture

One React + TypeScript Vite frontend, one modular FastAPI service and a local MongoDB database accessed through PyMongo. Use Tailwind, selective shadcn components, Lucide, React Flow and Recharts. NetworkX builds directed relationships from validated records. SimPy schedules receipts, resource availability, production and deliveries in a fixed tie-break order. Use decimal money and explicit units, currencies, time zones and calendars. Use Docker Compose for repeatable setup. No separate graph database or message broker initially.

BusinessPulse owns scheduling and impact. ExceptionIQ assembles evidence, policy matches, similar approved resolutions and candidate actions. A provider may extract structured fields and propose explanations. Pydantic validates references and bounds. Deterministic rules decide feasibility and calculate money. Label offline rules explicitly. Treat input as untrusted, bound retries and escalate unsupported facts. Historical success cannot grant permission.

### Data model

- Import batch → source record → versioned business fact. Preserve raw text, row identifiers, normalized keys, validation errors and source timestamps. Each graph edge stores its source keys and linking rule.
- Supplier → PO line → component → BOM line → product → production order → customer order line → customer. Join stock and reservations by site and component, capacity by resource, financial commitments and SLA by order, approved offers by supplier and component. Use explicit production allocations to link demand. Quarantine uncertain joins.
- Signal → incident → evidence and investigation → simulation run → strategy options. Each run freezes input versions, clock, assumptions and policy versions. Keep hypothetical edits separate from actual records.
- Selected option → approval decision → execution attempt → verification evidence → outcome. Store actor, timestamps and immutable audit events. Enforce unique signal fingerprints and execution keys. Preserve all prior attempts on reopening.

### Proposed API under /api/v1

| Method and route | Input | Result |
| --- | --- | --- |
| POST /imports/preview and /imports/{id}/commit | CSV, XLSX or JSON, then validated batch ID | Row issues, accepted counts and snapshot version |
| POST /signals | Source ID, subject, body or typed event | Incident ID or duplicate, irrelevant or review reason |
| GET /overview and /incidents/{id} | Filters or ID | Derived metrics, status, evidence, impact and timeline |
| GET /incidents/{id}/graph | Direction, depth, filters and optional run ID | Nodes, edges, risk and provenance |
| POST /incidents/{id}/investigations | Incident version | Evidence, hypotheses, policy references and unknowns |
| POST /incidents/{id}/simulations | Snapshot, delay, available stock and constraints | Run ID, dated schedules, cost breakdowns and feasibility |
| POST /incidents/{id}/approval-requests | Current run and option IDs | Frozen action and approval ID |
| POST /approvals/{id}/decisions | Decision, reason and version | Authorized decision or rejection |
| POST /executions | Approval ID and idempotency key | Durable job ID and status |
| POST /incidents/{id}/verifications | Updated record IDs and cutoff | Pending, resolved, reopened or escalated with evidence |
| GET /history and /executions/{id} | Similarity filters or job ID | Past decisions and outcomes or worker status |

Derive identity from authenticated sessions. Reject unauthorized requests with 403, stale versions or invalid transitions with 409 and invalid payloads with 422. Repeated identical execution requests return the original job. Block competing keys for the same approval. Reconcile an uncertain worker response before retrying. Never execute a hypothetical stock balance.

Lifecycle runs through detected, investigating, simulated, awaiting approval, approved, executing, verifying and resolved. Rejection returns to investigation for revision. Failed jobs require reconciliation. Reopened cases require a new run and approval. Escalation pauses automation. Only the backend changes state.

## Requirements and milestone acceptance

| Milestone | Scope | Evidence to pass |
| --- | --- | --- |
| 1. Foundation and data | Repo, setup, schemas, seeded electronics business, email and graph | Reset twice with identical results. Trace all affected orders to source rows. Reject ambiguous PO matches. |
| 2. Impact and investigation | BusinessPulse, ExceptionIQ, policies, memory retrieval and incident UI | Reproduce the worked example, change delay and stock, verify graph and costs together. No double allocation. |
| 3. Decision | Inaction, expedite, alternate supplier, reallocation, rescheduling and compatible combinations | Check approvals, lead times, stock, capacity, displaced orders and contract constraints. Rank feasible plans by lowest incremental plus residual cost, then lateness. Explain exclusions. |
| 4. Closed loop | Approval inbox, local worker, verification, audit and memory | Demonstrate successful delivery and failed recovery with reapproval. Block stale, unauthorized and duplicate execution. |
| 5. Broader coverage | Full imports, quality, scarcity, machine, order-change and worker signals, UiPath and AI adapters | Validate empty, irrelevant, contradictory, duplicate and malicious inputs. Test sandbox contracts and separately report integration status. |
| 6. Release | Responsive UI, Docker, documentation, demo reset, benchmark and five-minute script | Clean setup, Pytest, Vitest and Playwright runs. Record actual results, limitations and remaining tenant steps. |

Build a working UI alongside each milestone. Complete milestones 1–4 before broadening coverage. Maintain README, AGENTS, PROGRESS, PRD, architecture, data model, API and UiPath contracts, test plan, decisions and demo script as implementation proceeds. Keep synthetic ground truth separate from runtime data. Proposed evaluation targets are 30+ scenarios, 50+ tests, ≥95% detection recall, exact expected amounts on defined fixtures and zero fabricated facts, unauthorized actions or duplicate effects in evaluation.

## Decisions for the team

Confirm permitted development window, available UiPath sandbox capabilities, approved AI provider and demo environment. Default proposal is local first with synthetic data, separate Client and Admin accounts, explicit simulated worker and offline extraction, then sandbox integration when available. Never commit credentials.
