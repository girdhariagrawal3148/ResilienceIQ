import {useState,useEffect} from "react";
import { catalog, date, model, money, type Incident, type LineSchedule } from "../src/model.ts";
import sharedExample from "../../data/synthetic/shared.json";
import {Upload,FileDown} from "lucide-react";
import {api,download,type Workspace} from "../src/Connected.tsx";
export function ImportOrders({ onSave }: { onSave: (s: Workspace) => void }) {
  const [preview, set] = useState<{
      kind: string;
      content: string;
      digest: string;
      rows: (typeof catalog[number] & { resource: string; productionDays: string })[];
    }>(),
    [err, warn] = useState(""),
    [pending, busy] = useState(false);
  async function previewFile(file: File) {
    set(undefined);
    warn("");
    busy(true);
    try {
      if (file.size > 500000) throw Error("Maximum file size is 500 KB.");
      const raw = new Uint8Array(await file.arrayBuffer());
      const content = btoa(Array.from(raw, (b) => String.fromCharCode(b)).join(""));
      const kind = file.name.split(".").at(-1)!.toLowerCase();
      const checked = await api<Pick<NonNullable<typeof preview>, "digest" | "rows">>(
        "imports", { kind, content },
      );
      set({ ...checked, kind, content });
    } catch (ex) {
      warn((ex as Error).message);
    } finally {
      busy(false);
    }
  }
  return (
    <>
      <p>
        Add synthetic orders from CSV, JSON or a single Excel sheet. Use one
        production batch and one inventory allocation per order. A shared
        line requires separate weekdays in the optional productionDays column
        (for example, Mon Wed Fri).
      </p>
      <div className="row">
        <button
          onClick={() =>
            download("order-template.json", [
              {
                ...catalog[0],
                client: catalog[0].customer,
                customer: undefined,
                vendor: "Elm Systems",
                order: "SO-9010",
                po: "PO-9010",
                part: "DSP module",
                component: "CMP-9010",
                batch: "WO-9010",
                resource: "Line 10",
              },
            ])
          }
        >
          <FileDown size={15} />
          Example JSON
        </button>
        <button
          disabled={pending}
          onClick={() => previewFile(new File([JSON.stringify(sharedExample)], "shared.json"))}
        >
          Preview two orders on one line
        </button>
      </div>
      <input
        className="file"
        type="file"
        aria-label="Choose an order file"
        disabled={pending}
        accept=".csv,.json,.xlsx"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void previewFile(file);
        }}
      />
      {preview && (
        <>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <th>PO</th>
                  <th>Supplier</th>
                  <th>Production line</th>
                  <th>Start days</th>
                  <th>Quantity</th>
                  <th>Value</th>
                </tr>
              </thead>
              <tbody>
                {preview.rows.map((p) => (
                  <tr key={p.po}>
                    <td>{p.po}</td>
                    <td>{p.vendor}</td>
                    <td>{p.resource}</td>
                    <td>{p.productionDays}</td>
                    <td>{p.qty}</td>
                    <td>{money(p.value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <button
            className="primary"
            disabled={pending}
            onClick={async () => {
              busy(true);
              try {
                onSave(
                  await api<Workspace>("imports", {
                    kind: preview.kind,
                    content: preview.content,
                    confirm: preview.digest,
                  }),
                );
              } catch (ex) {
                warn((ex as Error).message);
              } finally {
                busy(false);
              }
            }}
          >
            <Upload size={15} />
            Import {preview.rows.length}{" "}
            {preview.rows.length === 1 ? "order" : "orders"}
          </button>
        </>
      )}
      {err && <p role="alert">{err}</p>}
    </>
  );
}
export function Evidence({
  current,
  save,
}: {
  current: Incident;
  save: (s: Workspace) => void;
}) {
  const [error, warn] = useState(""),
    [pending, busy] = useState(false);
  const m = model(current);
  return (
    <>
      <p>
        Job {current.job} · {m.p.order} · {m.short} units expected inbound ·{" "}
        {m.p.qty} units for client delivery
      </p>
      {current.lastReceipt && (
        <p>
          Last record · {current.lastReceipt.reference} ·{" "}
          {current.lastReceipt.kind} · {current.lastReceipt.quantity} units on{" "}
          {current.lastReceipt.date}
        </p>
      )}
        <>
          <p>
            Enter the cumulative quantity recorded by the warehouse or client.
            A warehouse receipt alone cannot confirm client delivery.
          </p>
          <form
            className="receipt"
            onSubmit={async (e) => {
              e.preventDefault();
              const form = e.currentTarget;
              const fields = Object.fromEntries(new FormData(form));
              busy(true);
              warn("");
              try {
                const updated = await api<Workspace>(
                  "incidents/" + current.id + "/receipts",
                  {
                    ...fields,
                    job: current.job,
                    order: m.p.order,
                    quantity: Number(fields.quantity),
                  },
                );
                form.reset();
                save(updated);
              } catch (ex) {
                warn((ex as Error).message);
              } finally {
                busy(false);
              }
            }}
          >
            <label>
              Record type
              <select name="kind">
                <option value="receiving">Warehouse receiving</option>
                <option value="delivery">Client delivery</option>
              </select>
            </label>
            <label>
              Receipt reference
              <input
                name="reference"
                placeholder="REC-001"
                required
                minLength={3}
                maxLength={64}
              />
            </label>
            <label>
              Recorded date
              <input
                name="date"
                type="date"
                min="2026-12-16"
                max="2027-01-28"
                required
              />
            </label>
            <label>
              Units received
              <input
                name="quantity"
                type="number"
                min="0"
                max={m.p.qty}
                required
              />
            </label>
            <button disabled={pending} className="primary">
              Verify record
            </button>
          </form>
          <details>
            <summary>Upload a JSON receipt</summary>
            <div className="row">
              {["receiving", "delivery"].map((kind) => (
                <button
                  key={kind}
                  onClick={() =>
                    download(kind + ".json", {
                      reference: "REC-" + crypto.randomUUID().slice(0, 8),
                      job: current.job,
                      order: m.p.order,
                      kind,
                      quantity: null,
                      date: "YYYY-MM-DD",
                    })
                  }
                >
                  <FileDown size={15} />
                  {kind} template
                </button>
              ))}
            </div>
            <input
              type="file"
              className="file"
              accept=".json"
              aria-label="Upload receipt"
              disabled={pending}
              onChange={async (e) => {
                const file = e.target.files?.[0];
                if (!file) return;
                busy(true);
                warn("");
                e.target.value = "";
                try {
                  if (file.size > 8192)
                    throw Error("Use one JSON receipt up to 8 KB.");
                  const receipt = JSON.parse(await file.text());
                  save(
                    await api<Workspace>(
                      "incidents/" + current.id + "/receipts",
                      receipt,
                    ),
                  );
                } catch (ex) {
                  warn((ex as Error).message);
                } finally {
                  busy(false);
                }
              }}
            />
          </details>
          {error && <p role="alert">{error}</p>}
        </>
    </>
  );
}

export function ProductionLine({ line, selected, open }: {
  line: LineSchedule;
  selected: string;
  open: (po: string) => void;
}) {
  return (
    <section className="panel pad">
      <h2>{line.resource} · Shared production schedule</h2>
      <p>
        Each order has reserved start days. Materials can arrive earlier, but
        production waits for the next reserved day.
      </p>
      <div className="scroll" role="region" aria-label="Production schedule" tabIndex={0}>
        <table>
          <thead>
            <tr>
              <th>Purchase order</th><th>Reserved days</th><th>Plan</th>
              <th>Materials ready</th><th>Planned start</th><th>Delivery</th>
            </tr>
          </thead>
          <tbody>
            {line.slots.map((s) => (
              <tr key={s.po} className={s.po === selected ? "best" : ""}>
                <td>
                  {s.phase && s.po !== selected
                    ? <button className="plain link" onClick={() => open(s.po)}>{s.po}</button>
                    : <strong>{s.po}</strong>}
                  <sub>{s.phase ?? "No signal"}</sub>
                </td>
                <td>{s.days}</td>
                {s.phase ? (
                  <>
                    <td>{s.strategy}<sub>{s.selected ? "Selected" : "Recommended"}</sub></td>
                    <td>{date(s.ready)}</td>
                    <td>
                      {date(s.start)}
                      {s.start > s.ready && <sub>Wait {s.start - s.ready} {s.start - s.ready === 1 ? "day" : "days"}</sub>}
                    </td>
                    <td>{date(s.actual ?? s.delivery)}<sub>{s.actual === null ? "Forecast" : "Confirmed"}</sub></td>
                  </>
                ) : (
                  <td colSpan={4}>Reserved · Awaiting a supplier notice</td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function Investigation({ current }: { current: Incident }) {
  const info = current.investigation!;
  return (
    <section className="panel pad">
      <h2>ExceptionIQ · Investigation</h2>
      <p>
        {info.cause}. {info.evidence}
      </p>
      <strong>{info.policy}</strong>
      <p>
        Lowest cost at the recorded values · {info.recommendation} ·{" "}
        {money(info.benefit)} modelled benefit before prior spend.
      </p>
      <details>
        <summary>Similar resolutions ({info.similar.length})</summary>
        {info.similar.length ? (
          info.similar.map((x) => (
            <p key={x.po}>
              {x.po} · {x.delay} days · {x.strategy} ·{" "}
              {x.outcome.onTime ? "On time" : "Late"} · {money(x.outcome.cost)}{" "}
              total cost
            </p>
          ))
        ) : (
          <p>No completed cases yet.</p>
        )}
      </details>
    </section>
  );
}
export function Relations({ current }: { current: Incident }) {
  const edges = current.investigation!.edges;
  const nodes = [...new Set(edges.flatMap((e) => [e.source, e.target]))];
  const [node, choose] = useState(catalog[current.id].po);
  const [dir, change] = useState("downstream");
  const seen = new Set([node]);
  for (let n = 0; n < nodes.length; n++)
    for (const e of edges) {
      const [a, b] =
        dir === "downstream" ? [e.source, e.target] : [e.target, e.source];
      if (seen.has(a)) seen.add(b);
    }
  const visible = edges.filter((e) => seen.has(e.source) && seen.has(e.target));
  return (
    <section className="panel pad">
      <h2>Business relationships</h2>
      <p>
        Source · {current.source} · {catalog[current.id].po}
      </p>
      <div className="row">
        <select
          aria-label="Entity"
          value={node}
          onChange={(e) => choose(e.target.value)}
        >
          {nodes.map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
        <select
          aria-label="Direction"
          value={dir}
          onChange={(e) => change(e.target.value)}
        >
          <option>downstream</option>
          <option>upstream</option>
        </select>
      </div>
      <div className="scroll">
        <table>
          <thead>
            <tr>
              <th>Source</th>
              <th>Dependency</th>
              <th>Field</th>
            </tr>
          </thead>
          <tbody>
            {visible.map((e) => (
              <tr key={e.source + e.target}>
                <td>
                  <button
                    className="plain link"
                    onClick={() => choose(e.source)}
                  >
                    {e.source}
                  </button>
                </td>
                <td>
                  <button
                    className="plain link"
                    onClick={() => choose(e.target)}
                  >
                    {e.target}
                  </button>
                </td>
                <td>{e.field}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {!visible.length && <p>No further relationships in this direction.</p>}
    </section>
  );
}
