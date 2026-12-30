# Monitoring UiPath Orchestrator

## Sign in

Follow [MongoDB setup](MONGODB.md) before first use. Start the local service with Start.bat or Start.command. Opening ResilienceIQ.html directly shows launch instructions only. The authenticated website has no sample workspace, practice route, generated runs or example business records.

Use a private client ID and a unique password of at least 12 characters. The administrator approves new accounts in **Client management**. The administrator can create accounts, reset a local password, remove access and see aggregate activity. Clients make their own decisions. Keep account files private.

**Switch client** signs out. Client records and settings are scoped by local identity, organization and tenant. Connect to the same organization and tenant to reopen saved process profiles and targets.

## Live Orchestrator logs

1. In **Connection**, enter the organization and tenant names from your cloud address and a short-lived read-only bearer token for RobotLogs and Jobs. Process discovery also uses Releases. Saving keeps credentials in the current session. The first API request checks access.
2. In **Log tracking**, enter a numeric folder ID, then choose **Load processes** or enter the exact ProcessName. **Add process** saves a shortcut. Start live tracking before a job runs. Historical logs retrieves a one-page snapshot. Completed jobs never become retrospective forecasts.
3. **Background** keeps collecting after leaving the page while this service and session remain active. Only one background collector can run per client. Paced mode starts at most one scan per second. Continuous mode makes serial requests without an added delay. Both foreground modes require the page to stay open. Sign-out, disconnection, replacement, revocation, expiry or a server restart ends collection. Session lifetime is at most eight hours.
4. **Process monitor** displays retained counts for queried targets, last scan times and verified outcomes. **Action center** lists errors, critical activity warnings, exhausted retries, high initial fault rates, deadline risks and confirmed job faults. Both pages refresh every ten seconds.
5. In **View evidence**, review up to 25 masked event summaries, the latest matched job state when available and the decision history. Investigating keeps the item open. Acknowledging or continuing monitoring records a client decision. Newer evidence can reopen an item. Log monitoring cannot stop or change a UiPath job. The [recovery workflow](RESILIENCE.md) requires a separate queue credential, policy and client authorization. A review never verifies business completion.

### Deployed agents

For package keys containing `.agent.`, **Load processes** uses the release name for RobotLogs and shows it under the selector. The package key still identifies the job, saved history and process profile. For an older shortcut or a renamed agent, stop tracking, load the folder again and select the deployment. This refreshes the saved log name. Restart live tracking to use the new name. You can also type the exact RobotLogs `ProcessName` for a manual snapshot.

For an earlier run, open **Historical logs**, choose a time range covering the run and select **Fetch and analyze logs**. The default is 24 hours and the longest range is 30 days. A snapshot requests the latest 50, 100 or 500 rows. **Local history** shows previously retained events only.

## Gemini explanations

Optionally supply a Gemini API key in Connection. **Explain with Gemini** and **Investigate with Gemini** request a [Gemini API explanation](https://ai.google.dev/api/generate-content). This sends a server-generated category and normalized measurements, such as error counts, retry status and the historical fault rate, to Google. Use only with authorization. The request omits raw messages, identifiers, documents and connection details. AI suggestions are transient and can be wrong. They cannot change forecasts, create actions, decide a case or control a robot. A missing key or API failure leaves the evidence available.

## Processes and documents

Use the exact Orchestrator process name. Upload working or design documents in text PDF, DOCX, Markdown or TXT, up to 500 KB each. Review the extracted labelled settings and save explicitly. Scanned or encrypted documents require manual input. Documents remain in local storage.

Deadline and loss estimates require a matching profile and consecutive custom counters riqSeq, riqElapsed, riqOutput and riqRejected. At least three throughput intervals are needed. The estimated miss rate comes from resampling measured throughput. Loss is the configured amount weighted by this estimate. Neither figure represents an actual charge. Job fault rates and deadline risk are separate.

## Data handling

Leave folder-wide reading off unless your tenant needs it and you are authorized for **all** processes in the selected folder. [UiPath documents restricted filters for Elasticsearch logs](https://docs.uipath.com/orchestrator/automation-cloud/latest/api-Guide/robots-requests). With this option, the app requests logs by time for the folder, filters to the requested process in memory and drops other processes before display or storage. Page limits apply to the entire folder. Concurrent writes, high volume and shifting pages can cause gaps. A snapshot may contain no matches even if an older matching entry exists.

The token and short raw messages stay in memory while viewing or collecting. MongoDB keeps target shortcuts if saved, masked event summaries, GUID job keys for outcome matching, hashed context, observation times, states, thresholds and forecast counts. The database contains operational metadata. Keep it private. A local administrator with file access can read it. Disconnect ends the connection and leaves history in place. Different client identities, data sources, organizations, tenants, folders and processes have separate histories.

### Checking prediction reliability

The client forecast asks whether a job will eventually end in Faulted. It cannot tell whether an invoice was posted correctly. A job needs a valid key and at least two new entries within two minutes. One Jobs lookup can start every five seconds per feed. Rechecks wait at least 30 seconds. The first confirmed Running observation freezes the comparison group and threshold. The group uses saved rules, activity, exception category, retry or recovery signals, warnings, error count capped at two, review flag and process version when available. The current log details and warnings keep changing. The original forecast stays fixed.

Only earlier matched jobs verified as Successful or Faulted enter the rate. With fewer than 20 comparable completed jobs the app withholds the estimate for that job. Twenty is a display minimum, not proof of accuracy. For 16 faults among 20 matches, the displayed historical rate is 80% with a 95% Wilson interval of about 58–92%. This interval describes sampling uncertainty under independent comparable observations. Shared incidents, missing fields and process changes can make it too optimistic. There is no synthetic fallback.

The reliability panel compares one prediction per job with its later outcome. It counts alerts that caught faults, false alarms and missed faults. The Brier score averages squared differences between predicted fractions and actual outcomes (fault = 1, success = 0). The baseline uses the process-wide rate available when that job was first observed. Lower error is better. The comparison covers only jobs with a prediction and a verified outcome. Stopped jobs, first sightings after completion, missing keys, unverified jobs and insufficient history limit coverage. A short job can end before the Jobs check. Validation is local to the most recent 5,000 tracked records per target. Check the number of evaluated faults and the costs of false alarms and misses before relying on the estimates.


## Recovery and local history

A live scan overlaps the previous completed scan by two minutes. The server requests bounded pages of up to 500 sorted by timestamp and ID, deduplicates results and subdivides large windows up to 10,000 unique entries. A complete scan advances the local cursor. After an interruption, it attempts up to 24 hours of catch-up plus overlap. The initial scan without a cursor covers two minutes. Repeated pages, high volume, missing IDs, unstable upstream ordering and delayed log publication can still leave gaps. An incomplete scan warns the client and suppresses predictions for that scan. Transient errors trigger backoff. A 429 response waits at least 30 seconds and honors longer numeric Retry-After values. Check token or permissions after authorization errors. Cloud collection is still polling.

**Historical logs → Local history** displays up to 1,000 of the most recent 10,000 local event summaries per client, organization, tenant, folder and process. These store timestamps, normalized severity, retry status, an opaque event key and a masked job reference. Raw cloud messages and bearer tokens are never written to this history. The background feed retains up to 1,000 events in memory for the current session.
