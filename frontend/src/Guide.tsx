import { useState, useEffect } from "react";
import {
  ArrowRight,
  Check,
  Mail,
  PackageCheck,
  RotateCcw,
  Truck,
  ClipboardCheck,
  UserRound,
  FileDown,
} from "lucide-react";
import {
  date,
  extract,
  money,
  model,
  transition,
  type Incident,
} from "./model.ts";
import { download } from "./Connected.tsx";

const steps = [
  "Read the email",
  "Compare plans",
  "Approve",
  "Run the worker",
  "Check delivery",
  "See the result",
];
const bodyFor = (d: number) =>
  "Hi team,\n\nOur shipment for PO-4821 will be delayed by " +
  d +
  " " +
  (d === 1 ? "day" : "days") +
  " due to a production backlog. Please adjust your production schedule.\n\nAster Circuits";
const base = "/api/v1/practice";
async function practice<T>(path: string, payload: unknown, key: string) {
  const res = await fetch(base + path, {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Practice": key },
    body: JSON.stringify(payload),
  });
  if (!res.ok)
    throw Error(
      (await res.json().catch(() => ({}))).detail ||
        "Unable to continue. Restart the exercise.",
    );
  return (await res.json()) as T;
}
const describe: Record<string, string> = {
  "No intervention": "Wait for the original shipment.",
  "Expedite shipment":
    "Pay the original supplier to send the missing chips by express freight.",
  "Alternate supplier":
    "Buy the missing chips from Delta Silicon, an approved backup supplier.",
  "Reallocate stock": "Move spare chips from another site.",
  "Reschedule production":
    "Use an extra shift to finish the order a day earlier.",
  "Expedite + reschedule": "Pay for both express freight and an extra shift.",
};

export function Guide({ exit }: { exit: () => void }) {
  const connected =
    typeof document !== "undefined" &&
    !!document.querySelector('meta[name="riq-practice"]');
  const [body, edit] = useState(bodyFor(7)),
    [current, setCase] = useState<Incident>(),
    [key, setKey] = useState(""),
    [busy, wait] = useState(false),
    [error, warn] = useState(""),
    [original, setOriginal] = useState(0);
  const [attempts, setAttempts] = useState<{ name: string; cost: number }[]>(
    [],
  );
  useEffect(
    () => () => {
      if (key)
        void fetch(base, {
          method: "DELETE",
          keepalive: true,
          headers: { "X-Practice": key },
        }).catch(() => {});
    },
    [key],
  );
  const stage = !current
    ? 0
    : current.phase === "Resolved"
      ? 5
      : current.phase === "Verifying"
        ? 4
        : current.phase === "Approved"
          ? 3
          : current.phase === "Awaiting approval"
            ? 2
            : 1;
  const m = current ? model(current) : undefined;
  const option = m?.chosen;
  const late = current?.actual && m ? Math.max(0, current.actual - m.due) : 0;
  const penalty = m ? Math.min(m.p.cap, late * m.p.rate) : 0;
  const total = (current?.spent ?? 0) + penalty;
  const saving = original - total;
  function restart() {
    setKey("");
    setCase(undefined);
    setOriginal(0);
    setAttempts([]);
    edit(bodyFor(7));
    warn("");
    window.scrollTo(0, 0);
  }
  async function act(action: string, name?: string) {
    if (busy) return;
    wait(true);
    warn("");
    try {
      let next: Incident;
      if (!current) {
        if (connected) {
          const start = await practice<{ key: string; incident: Incident }>(
            "",
            { body },
            "",
          );
          setKey(start.key);
          next = start.incident;
        } else {
          next = extract(body, []);
          if (next.id !== 0)
            throw Error(
              "This exercise follows PO-4821. Use that purchase order.",
            );
        }
        setOriginal(model(next).base.loss);
      } else {
        next = connected
          ? await practice<Incident>(
              "/step",
              { action, version: current.version, option: name },
              key,
            )
          : transition(current, action, name, option?.day);
        if (action === "run" && option)
          setAttempts((list) => [
            ...list,
            { name: option.name, cost: option.fee },
          ]);
      }
      setCase(next);
      window.scrollTo(0, 0);
    } catch (e) {
      warn(e instanceof Error ? e.message : "Please try again.");
    } finally {
      wait(false);
    }
  }
  return (
    <div className="guide">
      <div className="guide-top">
        <div className="brand">
          <b>R</b> ResilienceIQ
        </div>
        <span>Guided practice</span>
        <button onClick={exit} disabled={busy}>
          Exit guide
        </button>
      </div>
      <div className="guide-shell">
        <div className="between">
          <span className="guide-kicker">
            Meridian Works · 14 December 2026
          </span>
          <button disabled={busy} onClick={restart} className="plain link">
            <RotateCcw size={14} />
            Start over
          </button>
        </div>
        <h1>Can we deliver 100 controllers by 19 December?</h1>
        <p>
          Each controller needs one chip. Our factory has 40 chips and is
          waiting for 60 more. You’ll play each role in this example.
        </p>
        <div className="stepper" aria-label="Progress">
          {steps.map((s, n) => (
            <div
              key={s}
              aria-current={stage === n ? "step" : undefined}
              className={n < stage ? "done" : ""}
            >
              <i>{n < stage ? <Check size={14} /> : n + 1}</i>
              {s}
            </div>
          ))}
        </div>
        <div className="guide-layout">
          <section className="panel pad guide-main" aria-live="polite">
            <div className="guide-role">
              <UserRound size={16} />
              {
                [
                  "Client",
                  "Client",
                  "Client",
                  "Client",
                  "Client",
                  "Order history",
                ][stage]
              }{" "}
              · Step {stage + 1} of 6
            </div>
            {!current ? (
              <>
                <h2>A supplier just emailed you</h2>
                <p>
                  Read the example below. Select <strong>Analyse email</strong>{" "}
                  to find out which order is affected and what the delay could
                  cost.
                </p>
                <div className="letter">
                  <strong>
                    <Mail size={16} /> Supplier notice
                  </strong>
                  <textarea
                    aria-label="Example supplier email"
                    maxLength={1000}
                    value={body}
                    onChange={(e) => edit(e.target.value)}
                  />
                </div>
                <div className="between">
                  <button
                    className="primary"
                    disabled={busy}
                    onClick={() => act("start")}
                  >
                    Analyse email <ArrowRight size={16} />
                  </button>
                  <button
                    className="plain link"
                    disabled={busy}
                    onClick={() => edit(bodyFor(7))}
                  >
                    Restore example
                  </button>
                </div>
              </>
            ) : (
              m &&
              option && (
                <>
                  {stage === 1 && (
                    <>
                      <h2>
                        {current.failed.length
                          ? "The chips didn’t arrive. Choose a new plan."
                          : m.base.late
                            ? "The client could get their order " +
                              m.base.late +
                              " days late"
                            : "We can still deliver on time"}
                      </h2>
                      {current.failed.length > 0 && (
                        <p className="notice">
                          On 17 Dec the warehouse recorded 0 of {m.short} chips.
                          We already spent {money(current.spent)}. The original
                          plan is blocked and a new approval is required.
                        </p>
                      )}
                      <p>
                        The supplier reported a {current.delay}-day delay. If we
                        wait, delivery moves to{" "}
                        <strong>{date(m.base.day)}</strong>.{" "}
                        {m.base.late ? (
                          <>
                            The contract charges {money(m.p.rate)} per late day,
                            capped at {money(m.p.cap)}. That makes the penalty{" "}
                            <strong>{money(m.base.loss)}</strong>.
                          </>
                        ) : (
                          "The factory has enough time to absorb the delay."
                        )}
                      </p>
                      <div className="recommend">
                        <strong>Lowest cost · {m.best.name}</strong>
                        <p>
                          {describe[m.best.name]} Delivery is expected on{" "}
                          {date(m.best.day)}.
                        </p>
                        <div className="calculation">
                          {money(m.best.fee)} action + {money(m.best.loss)}{" "}
                          penalty = <strong>{money(m.best.total)}</strong>
                        </div>
                      </div>
                      <div className="row">
                        <button
                          className="primary"
                          disabled={busy}
                          onClick={() => act("request", m.best.name)}
                        >
                          Request approval <ArrowRight size={16} />
                        </button>
                        <span>
                          Expected benefit {money(m.base.loss - m.best.total)}{" "}
                          from here
                        </span>
                      </div>
                      <details>
                        <summary>Compare all six plans</summary>
                        <div className="scroll">
                          <table>
                            <thead>
                              <tr>
                                <th>Plan</th>
                                <th>Delivery</th>
                                <th>Cost incl. penalty</th>
                              </tr>
                            </thead>
                            <tbody>
                              {m.options.map((o) => (
                                <tr key={o.name}>
                                  <td>{o.name}</td>
                                  {o.reason ? (
                                    <td colSpan={2}>{o.reason}</td>
                                  ) : (
                                    <>
                                      <td>{date(o.day)}</td>
                                      <td>{money(o.total)}</td>
                                    </>
                                  )}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </details>
                    </>
                  )}
                  {stage === 2 && (
                    <>
                      <h2>Should we authorise this plan?</h2>
                      <p>
                        The client requested <strong>{option.name}</strong>.{" "}
                        {describe[option.name]}
                      </p>
                      <div className="recommend">
                        Approve a cost of <strong>{money(option.fee)}</strong>.
                        The remaining late penalty is estimated at{" "}
                        {money(option.loss)}. No action has been taken yet.
                      </div>
                      <p>
                        In the regular workspace, a different person signs in to
                        approve this.
                      </p>
                      <div className="row">
                        <button
                          className="primary"
                          disabled={busy}
                          onClick={() => act("approve")}
                        >
                          <ClipboardCheck size={17} />
                          Approve {money(option.fee)}
                        </button>
                        <button disabled={busy} onClick={() => act("reject")}>
                          Send back
                        </button>
                      </div>
                    </>
                  )}
                  {stage === 3 && (
                    <>
                      <h2>Give the approved job to the worker</h2>
                      <p>
                        The Digital Worker is a simulated robot. It will record
                        an instruction for <strong>{option.name}</strong>{" "}
                        against {m.p.po}. Nothing is sent to a real supplier.
                      </p>
                      <button
                        className="primary"
                        disabled={busy}
                        onClick={() => act("run")}
                      >
                        <Truck size={16} />
                        Run simulated worker
                      </button>
                    </>
                  )}
                  {stage === 4 && (
                    <>
                      <h2>The worker finished. Did the delivery happen?</h2>
                      <p>
                        We have a job record for <strong>{option.name}</strong>.
                        We still need a separate receipt. Pick a sample record
                        to see what the system does.
                      </p>
                      <div className="proof">
                        <PackageCheck />
                        <div>
                          <strong>Client receipt · {date(option.day)}</strong>
                          <p>
                            Fenwick Controls confirms it received all 100
                            controllers.
                          </p>
                          <button
                            className="primary"
                            disabled={busy}
                            onClick={() => act("deliver")}
                          >
                            Verify client receipt
                          </button>
                        </div>
                      </div>
                      {current.choice === "Expedite shipment" &&
                        !current.failed.length && (
                          <div className="proof">
                            <Truck />
                            <div>
                              <strong>Warehouse report · 17 Dec</strong>
                              <p>
                                Zero chips arrived. Try this to see how the
                                system recovers from a failed plan.
                              </p>
                              <button
                                disabled={busy}
                                onClick={() => act("miss")}
                              >
                                Report missing chips
                              </button>
                            </div>
                          </div>
                        )}
                    </>
                  )}
                  {stage === 5 && (
                    <>
                      <h2>
                        {late
                          ? "Delivered late. The penalty is recorded."
                          : "Delivered on time."}
                      </h2>
                      <p>
                        Fenwick Controls confirmed all 100 controllers on{" "}
                        <strong>{date(current.actual!)}</strong>.{" "}
                        {late
                          ? "That was " +
                            late +
                            " day" +
                            (late === 1 ? "" : "s") +
                            " after the deadline."
                          : "The client deadline was met."}
                      </p>
                      <div className="invoice">
                        {attempts.map((x, n) => (
                          <div key={n}>
                            {x.name}
                            <b>{money(x.cost)}</b>
                          </div>
                        ))}
                        <div>
                          Late penalty<b>{money(penalty)}</b>
                        </div>
                        <div>
                          Total cost<b>{money(total)}</b>
                        </div>
                      </div>
                      <p>
                        Waiting was expected to cost {money(original)}. This
                        outcome cost{" "}
                        <strong>
                          {money(Math.abs(saving))}{" "}
                          {saving >= 0 ? "less" : "more"}
                        </strong>{" "}
                        than that estimate. The difference is modelled because
                        we can’t observe both outcomes.
                      </p>
                      <div className="row">
                        <button className="primary" onClick={restart}>
                          Try again
                        </button>
                        <button
                          onClick={() =>
                            download("PO-4821-practice.json", {
                              practice: true,
                              incident: current,
                              attempts,
                              penalty,
                              total,
                              original,
                              saving,
                            })
                          }
                        >
                          <FileDown size={16} />
                          Save result
                        </button>
                      </div>
                    </>
                  )}
                </>
              )
            )}
            {error && <p role="alert">{error}</p>}
          </section>
          <div>
            <section className="panel pad guide-facts">
              <h2>Follow the order</h2>
              <ol>
                <li>
                  <strong>Aster Circuits</strong>
                  <sub>Supplier · PO-4821</sub>
                  <p>
                    60 chips due on 16 Dec
                    {current ? " · now " + date(2 + current.delay) : ""}
                  </p>
                </li>
                <li>
                  <strong>Meridian Works</strong>
                  <sub>Our factory</sub>
                  <p>
                    40 chips in stock. Making and sending the controllers takes
                    two days.
                  </p>
                </li>
                <li>
                  <strong>Fenwick Controls</strong>
                  <sub>Client · SO-7816</sub>
                  <p>100 controllers due by 19 Dec</p>
                </li>
              </ol>
              <div className="value">
                The ₹10,000 order value is separate from the cost of fixing a
                delay.
              </div>
            </section>
            {current && (
              <details className="panel pad history">
                <summary>View activity ({current.log.length})</summary>
                <ol>
                  {current.log.map((x, n) => (
                    <li key={n}>{x}</li>
                  ))}
                </ol>
              </details>
            )}
          </div>
        </div>
        <footer>
          {connected
            ? "Connected practice · Separate temporary database"
            : "Browser practice · Local calculations"}{" "}
          · Synthetic data · No changes to your workspace
        </footer>
      </div>
    </div>
  );
}
