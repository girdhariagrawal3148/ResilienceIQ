import { useState, useEffect } from "react";
import { api } from "./Connected.tsx";
import { catalog } from "./model.ts";

type Review = {
  id: number;
  category: string;
  body: string;
  submitted: string;
  po?: string;
  decision?: string;
  closed?: string;
};
export function ReviewQueue({ actor, page }: { actor: string; page: number }) {
  const [items, set] = useState<Review[]>(),
    [error, warn] = useState(""),
    [pending, busy] = useState(false);
  async function load(path = "reviews", body?: unknown) {
    busy(true);
    warn("");
    try {
      set(await api<Review[]>(path, body));
      return true;
    } catch (e) {
      warn((e as Error).message);
      return false;
    } finally {
      busy(false);
    }
  }
  useEffect(() => {
    void load();
  }, []);
  const visible = items?.filter((r) => (page === 4 ? !!r.closed : !r.closed));
  return (
    <section className="panel pad">
      <div className="between">
        <h2>
          {page === 4 ? "Completed manual reviews" : "Manual review"}{" "}
          <small>{visible?.length ?? "…"}</small>
        </h2>
        <button disabled={pending} onClick={() => load()}>
          Refresh reviews
        </button>
      </div>
      {page !== 4 && (
        <p>
          Exceptions without a validated delay model stay out of the financial
          forecast. The client records the disposition.
        </p>
      )}
      {page === 1 && actor === "user" && (
        <details>
          <summary>Report another type of signal</summary>
          <form
            className="manual"
            onSubmit={async (e) => {
              e.preventDefault();
              const f = e.currentTarget,
                data = Object.fromEntries(new FormData(f));
              if (await load("reviews", { ...data, po: data.po || null }))
                f.reset();
            }}
          >
            <div className="row">
              <select aria-label="Exception category" name="category">
                {[
                  "Quality issue",
                  "Inventory shortage",
                  "Machine breakdown",
                  "Client order change",
                  "Digital Worker exception",
                  "Ambiguous notice",
                ].map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
              <select name="po" aria-label="Related order">
                <option value="">No confirmed order</option>
                {catalog.map((p) => (
                  <option key={p.po}>{p.po}</option>
                ))}
              </select>
            </div>
            <textarea
              required
              maxLength={3000}
              placeholder="Describe the event and include synthetic evidence."
              name="body"
            />
            <button className="primary" disabled={pending}>
              Submit for review
            </button>
          </form>
        </details>
      )}
      {error && <p role="alert">{error}</p>}
      {visible?.map((r) => (
        <div className="review" key={r.id}>
          <strong>
            {r.category.replace("Customer","Client")} · {r.po ?? "Unmatched"}
          </strong>
          <sub>{r.submitted}</sub>
          <blockquote>{r.body}</blockquote>
          {r.decision ? (
            <p>
              {r.closed} · {r.decision}
            </p>
          ) : (
            actor === "user" && (
              <form
                className="row"
                onSubmit={(e) => {
                  e.preventDefault();
                  void load("reviews/" + r.id + "/close", {
                    decision: new FormData(e.currentTarget).get("decision"),
                  });
                }}
              >
                <label className="field">
                  <input
                    required
                    minLength={5}
                    maxLength={500}
                    name="decision"
                    placeholder="Resolution note"
                  />
                </label>
                <button disabled={pending}>Close review</button>
              </form>
            )
          )}
        </div>
      ))}
    </section>
  );
}
