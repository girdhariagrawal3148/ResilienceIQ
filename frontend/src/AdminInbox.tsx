import { useState } from "react";
import { ChevronRight, ClipboardCheck, FileCheck2, Flag } from "lucide-react";
import { catalog, model, money, type Incident } from "./model.ts";

const tasks = [
  { phase: "Awaiting approval", title: "Plan approvals", action: "Review plan", Icon: ClipboardCheck },
  { phase: "Verifying", title: "Delivery evidence", action: "Verify receipt", Icon: FileCheck2 },
  { phase: "Escalated", title: "Escalations", action: "Review escalation", Icon: Flag },
] as const;

export function needsReview(item: Incident) {
  return tasks.some(task => task.phase === item.phase);
}

export function ClientInbox({items, detail}: {
  items: Incident[];
  detail: (item: Incident) => void;
}) {
  const [filter, select] = useState<string>("");
  const pending = items.filter(needsReview);
  const rows = pending.filter(i => !filter || i.phase === filter);
  const requested = pending.reduce((sum, item) =>
    item.phase === "Awaiting approval" ? sum + model(item).chosen.fee : sum, 0);
  return (
    <section className="panel pad admin-inbox" aria-label="Client review queue">
      <div className="between">
        <h2>Decisions needed <small>{pending.length}</small></h2>
        <span>Spend awaiting approval <strong>{money(requested)}</strong></span>
      </div>
      <div className="review-filters">
        {tasks.map(({phase, title, Icon}) => (
          <button key={phase} aria-pressed={filter === phase}
            onClick={() => select(filter === phase ? "" : phase)}>
            <Icon size={20}/>
            {title}
            <strong>{pending.filter(i => i.phase === phase).length}</strong>
          </button>
        ))}
      </div>
      {filter && <button className="plain link" onClick={() => select("")}>Show all decisions</button>}
      {rows.map(item => {
        const order = catalog[item.id];
        const task = tasks.find(t => t.phase === item.phase)!;
        return (
          <div key={item.id} className="review-task">
            <div><strong>{order.po} · {order.vendor}</strong><sub>{order.customer} · {order.order}</sub></div>
            <div>{item.phase}<sub>{item.choice ?? "Review the incident history"}
              {item.phase === "Awaiting approval" && " · " + money(model(item).chosen.fee)}</sub></div>
            <button onClick={() => detail(item)} aria-label={task.action+" for "+order.po}>
              {task.action} <ChevronRight size={15}/>
            </button>
          </div>
        );
      })}
      {!rows.length && <p role="status">{filter ? "No pending items in this category." :
        "You’re caught up. New plan requests, delivery checks and escalations will appear here."}</p>}
    </section>
  );
}
