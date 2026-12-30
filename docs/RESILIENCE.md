# Business resilience workflow

Use the authenticated app with [MongoDB](MONGODB.md) and a client connection configured in [Connection](monitor.md). No operational records are preloaded. Only the current client can approve policies or strategies. Admin manages access and sees aggregate metrics.

## 1. Collect signals

Open **Business resilience → Signals & graph**. Preview a CSV, single-sheet XLSX, JSON file, plain-text EML or pasted structured email. Select **Save signals** to merge by key. The import keeps normalized steps and source timestamps. It does not retain the email body or original workbook. Email ingestion is by upload or paste. It does not poll an inbox.

A business system can POST a JSON object with the current graph revision and an array named rows to `/api/v1/resilience/signals`. Use the authenticated client session with its tenant connection. GET `/api/v1/resilience` supplies revision, nodes, impact, policies and recent cases. An empty graph has an empty revision. Each batch supports up to 100 rows, and a graph can have up to 500 steps. File limit is 500 KB. A conflicting revision requires refreshing the graph before retrying.

| Field | Meaning |
| --- | --- |
| key | Stable business step ID, unique across this client's tenant |
| process, folder | Exact RobotLogs process name and numeric UiPath folder ID |
| delay | Measured or business-system projected delay in whole minutes before inherited effects |
| buffer | Minutes available to absorb upstream delays |
| rate, cap | Incremental loss per hour and maximum incremental loss in whole INR |
| dependsOn | Optional predecessor keys |
| inputs, outputs | Optional IDs linking consumed and produced business objects |

For spreadsheets use exact column headers. For email, put each labelled field on its own line, separated from its value by a colon. Use a vertical bar between multiple IDs. REST JSON uses arrays of strings. Include an explicit zero for a known zero cost or delay. Unknown costs must be obtained from the business. The server rejects duplicate producers, missing references and cycles. An output matched to another step's input adds an edge automatically. There is no inference from unrelated free text.

Live Digital Workers can put `riqNode` and integer `riqDelayMinutes` in structured RobotLogs messages. Updates apply only to an existing node matching the client, tenant, process and folder, with a job key and newer event time. Historic snapshots and incomplete scans cannot alter delay. An ordinary error without duration is evidence for review, never an invented number of minutes. Refresh the graph to see new measurements. Dashboard and Action center show the latest aggregate exposure.

## 2. Inspect impact and set policy

Each step inherits its latest upstream arrival minus the step buffer, floored at zero. The model uses the larger of this delay and the step's own reported delay. It assumes the two overlap. The affected step incurs its hourly rate prorated by minute, rounded to the nearest paise and limited by its cap. Shared descendants contribute once. Use incremental costs at each step to avoid counting the same obligation twice. This is a deterministic projection. It does not model capacity competition, probabilistic arrival distributions or unreported dependencies.

Select a step and open **Policy & investigation**. Define the allowed queue, cost limit in INR, maximum acceptable delay and two to eight worker-supported strategy codes with quoted cost and minutes saved. Save and separately approve the policy. Policies apply to one process and folder. Replacing a policy invalidates old unexecuted quotes. Only approve costs, strategy codes and assumptions verified with the process owner.

## 3. Investigate, compare and authorize

Start from the graph or **Action center → Investigate impact** to link a review for the same folder and process. Give each recovery a unique business reference. **Compare recovery options** freezes the evidence, applicable policy and scenario results. For each option the server reduces the selected node's own delay by the approved minutes saved, recomputes its descendants and adds recovery cost. The lowest-total eligible option is highlighted. Eligibility requires a change in impact, cost within limit and worst affected delay within tolerance. Compare net savings against no intervention before requesting an option. The baseline can be cheaper. Cancel if action is unwarranted.

The case includes up to ten earlier verified resolutions for this process and folder. With a Gemini key in Connection, **Investigate with Gemini** uses bounded read-only [function calling](https://ai.google.dev/api/generate-content) over normalized impact measurements and verified outcomes. It sends numeric scenario comparisons, exception category and measurements, numeric policy limits and historical measurements to Google. It omits client names, business references, account details, raw messages, queue names, process names and strategy codes. Index 0 is the baseline. Use only when authorized. Suggestions can be incorrect and cannot authorize or dispatch work.

Request a strategy, then authorize or reject it. These are separate server transitions. The current client may perform both, so this is not two-person control. Changes to the graph revision or approved policy invalidate pending authorization. The server recalculates options and rejects stale or altered requests. Cancel stale cases and use a new unique reference when reopening.

## 4. Execute through UiPath

The read-only monitoring credential never submits work. For live dispatch, provide a separate short-lived queue token for one request. Use a dedicated folder, queue with unique references and a deployed UiPath queue-triggered worker. Configure only approved strategy handlers. The platform does not deploy a robot or implement client-specific business transactions.

Before dispatch, configure a high-entropy secret of at least 32 characters as RIQ_OUTCOME_SECRET on the local server and the independent business reconciliation process. Keep it out of the worker, browser, logs, project files and source control. Restart after configuring it. The server blocks dispatch without verification configured.

After confirmation, the server reserves the case version in MongoDB before a single [UiPath AddQueueItem request](https://docs.uipath.com/orchestrator/automation-cloud/latest/api-guide/transactions-requests). The queue reference is the case's business reference. The robot reads SpecificContent.Instruction as JSON. It includes caseId, reference, businessStep, process, strategy, maxCostPaise, currency, policyVersion, approval, targetMinutes and the affected step IDs. Validate the target, authorization and cost ceiling. Enforce idempotency against the approval and business reference in the downstream system. Never interpret a strategy code as executable text.

Use **Check original transaction** with queue read permission. A lost response leaves the original reservation in place. Reconcile with UiPath using the same reference. Never send a duplicate operation. Only a unique, matching Successful queue item moves to Verifying. Failed, retried or abandoned items require escalation. A worker response alone cannot resolve a case.

## 5. Verify independently

After the worker check, a trusted business system must report the observed outcome from its own records. The operator and worker must not fabricate this receipt. The JSON fields are caseId, reference, receipt (independent receipt ID), observedAt (ISO timestamp with zone, after dispatch), paidPaise (integer actual charge) and minutes (an object mapping every affected step ID to its observed delay in whole minutes).

POST the exact JSON bytes to `/api/v1/resilience/outcomes` with X-RIQ-Signature equal to the lowercase hexadecimal HMAC-SHA256 of the body under RIQ_OUTCOME_SECRET. For a local system-produced file, the separate trusted verifier can run the following with its secret in its environment.

```powershell
.\.venv\Scripts\python.exe -m scripts.post_outcome $receiptPath
```

The server checks the signature, matching reference, state, timestamp, complete coverage, authorized price and maximum delay. A valid but over-budget or late outcome is escalated. Missing or unauthenticated evidence leaves the case open. Replayed receipts cannot resolve a case twice. Refresh **Cases & history** to inspect the outcome and audit trail. Only resolved cases contribute to future comparisons. The verifier must be independently controlled. A signature proves possession of the secret, not the truth of the underlying measurements.
