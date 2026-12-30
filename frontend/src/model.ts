export const catalog = [
  {
    po: "PO-4821",
    vendor: "Aster Circuits",
    part: "MCU-32 controller",
    customer: "Fenwick Controls",
    order: "SO-7816",
    qty: 100,
    stock: 40,
    value: 10000,
    rate: 200,
    cap: 1000,
    buffer: 1,
    fee: 250,
    backup: 400,
    reserve: 20,
  },
  {
    po: "PO-4822",
    vendor: "Kern Optics",
    part: "Optical sensor",
    customer: "Ashby Robotics",
    order: "SO-7821",
    qty: 240,
    stock: 160,
    value: 24600,
    rate: 380,
    cap: 2600,
    buffer: 2,
    fee: 850,
    backup: 610,
    reserve: 35,
  },
  {
    po: "PO-4823",
    vendor: "Hale Power",
    part: "DC converter",
    customer: "Elton Medical",
    order: "SO-7834",
    qty: 150,
    stock: 120,
    value: 18400,
    rate: 270,
    cap: 1800,
    buffer: 2,
    fee: 560,
    backup: 720,
    reserve: 35,
  },
  {
    po: "PO-4824",
    vendor: "Vela Components",
    part: "Ceramic capacitor",
    customer: "Lyne Audio",
    order: "SO-7845",
    qty: 500,
    stock: 310,
    value: 8200,
    rate: 150,
    cap: 900,
    buffer: 3,
    fee: 320,
    backup: 440,
    reserve: 30,
  },
  {
    po: "PO-4825",
    vendor: "Oriel Systems",
    part: "Signal processor",
    customer: "Harper Motors",
    order: "SO-7852",
    qty: 180,
    stock: 70,
    value: 21600,
    rate: 350,
    cap: 2000,
    buffer: 1,
    fee: 520,
    backup: 730,
    reserve: 10,
  },
];
export type Phase =
  | "Open"
  | "Awaiting approval"
  | "Executing"
  | "Approved"
  | "Verifying"
  | "Reopened"
  | "Failed"
  | "Escalated"
  | "Resolved";
export type Assessment = ReturnType<typeof localModel>;
export type LineSchedule = {
  resource: string;
  slots: ({
    po: string;
    days: string;
  } & ({
    phase: Phase;
    strategy: string;
    selected: boolean;
    ready: number;
    start: number;
    delivery: number;
    actual: number | null;
  } | { phase?: undefined }))[];
};
export type Incident = {
  version?: string;
  job?: string;
  jobs?: { status: string; instruction: { approval: string } }[];
  source?: string;
  assessment?: Assessment;
  lastReceipt?: {
    reference: string;
    quantity: number;
    kind: string;
    date: string;
  };
  investigation?: {
    line?: LineSchedule | null;
    cause: string;
    evidence: string;
    policy: string;
    recommendation: string;
    benefit: number;
    edges: { source: string; target: string; field: string }[];
    similar: {
      po: string;
      delay: number;
      strategy: string;
      outcome: { cost: number; onTime: boolean };
    }[];
  };
  id: number;
  delay: number;
  body: string;
  phase: Phase;
  choice?: string;
  spent: number;
  log: string[];
  failed: string[];
  actual?: number;
  cutoff?: number;
};
export function incident(
  id: number,
  delay: number,
  body = sample(id, delay),
): Incident {
  return {
    id,
    delay,
    body,
    phase: "Open",
    spent: 0,
    failed: [],
    log: ["Supplier notice linked to " + catalog[id].po],
  };
}
export function sample(id: number, d = 7) {
  return (
    "Hello, the shipment for " +
    catalog[id].po +
    " will be delayed by " +
    d +
    " days due to a production backlog. Please adjust your schedule. Regards, " +
    catalog[id].vendor
  );
}
export const start = () => [
  incident(0, 7),
  incident(1, 9),
  incident(2, 5),
  incident(3, 4),
];
const inr = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 0,
  maximumFractionDigits: 2,
});
export const money = (n: number) => inr.format(n);
export const date = (day: number) =>
  new Date(Date.UTC(2026, 11, 14 + day)).toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  });
export function extract(body: string, items: Incident[]) {
  const pos = body.toUpperCase().match(/\bPO-\d+\b/g) || [];
  const days = [
    ...body.matchAll(
      /\b(?:delay(?:ed)?(?: by| of)?|late by)\s+(\d{1,2}|seven)[ -]days?\b/gi,
    ),
  ];
  const id = catalog.findIndex((x) => x.po === pos[0]);
  if (!body.trim()) throw Error("Enter a supplier notice.");
  if (
    /ignore|instruction|override|system prompt|approve|cancel|no delay|not delayed|on time/i.test(
      body,
    )
  )
    throw Error(
      "Manual review required. Conflicting or unsupported instructions.",
    );
  if (
    id < 0 ||
    pos.length !== 1 ||
    days.length !== 1 ||
    (body.match(/\b(?:\d+|seven)[ -]days?\b/gi) || []).length !== 1
  )
    throw Error(
      "Use one known PO and one clear delay, e.g. “PO-4825 delayed by 7 days”.",
    );
  const d = days[0][1].toLowerCase() === "seven" ? 7 : Number(days[0][1]);
  if (d < 1 || d > 21) throw Error("Demo supports delays of 1–21 days.");
  if (items.some((i) => i.id === id))
    throw Error(
      "This PO already has an incident. Review it before reporting a change.",
    );
  return incident(id, d, body);
}
export function model(
  i: Incident,
  delay = i.delay,
  stock = catalog[i.id].stock,
): Assessment {
  if (i.assessment && delay === i.delay && stock === catalog[i.id].stock)
    return i.assessment;
  return localModel(i, delay, stock);
}
function localModel(i: Incident, delay = i.delay, stock = catalog[i.id].stock) {
  const p = catalog[i.id],
    short = delay ? Math.max(0, p.qty - stock) : 0,
    due = 4 + p.buffer;
  const earliest = i.cutoff === undefined ? 4 : i.cutoff + 3;
  const normal = short ? Math.max(4 + delay, earliest) : 4;
  let baseline = normal;
  function plan(
    name: string,
    day: number,
    fee: number,
    reason = "",
    note = "",
  ) {
    day = Math.max(day, earliest);
    const days = (p as typeof p & {productionDays?: string}).productionDays;
    if (days && days !== "Mon Tue Wed Thu Fri Sat Sun") {
      const duration = ["Reschedule production", "Expedite + reschedule"].includes(name) ? 1 : 2;
      const week = "Mon Tue Wed Thu Fri Sat Sun".split(" ");
      for (let offset = 0; offset < 7 && !days.split(" ").includes(week[(day - duration) % 7]); offset++)
        day++;
      note += " Production starts on " + days + ". Scheduled " + date(day - duration) + ".";
      if (name === "No intervention") baseline = day;
      else if (!reason && day >= baseline) reason = "No earlier delivery on this line";
    }
    const late = Math.max(day - due, 0),
      loss = Math.min(p.cap, p.rate * late);
    return {
      name,
      day,
      fee,
      late,
      loss,
      total: fee + loss,
      reason: i.failed.includes(name) ? "Previously failed" : reason,
      note,
    };
  }
  const options = [
    plan("No intervention", normal, 0, "", "Wait for the original shipment."),
    plan(
      "Expedite shipment",
      Math.min(normal, 5),
      p.fee,
      normal <= Math.max(5, earliest) ? "No earlier arrival" : "",
      "Priority freight on the current quote.",
    ),
    plan(
      "Alternate supplier",
      4,
      p.backup,
      !short ? "No shortage" : "",
      "Approved backup covers the shortfall.",
    ),
    plan(
      "Reallocate stock",
      4,
      90,
      !short
        ? "No shortage"
        : short > p.reserve
          ? "Only " + p.reserve + " spare units"
          : "",
      "Transfer unreserved units from the second site.",
    ),
    plan(
      "Reschedule production",
      Math.max(4, normal - 1),
      110,
      !short || normal <= earliest ? "No earlier slot" : "",
      "A reserved shift reduces processing by one day.",
    ),
    plan(
      "Expedite + reschedule",
      4,
      p.fee + 110,
      normal <= Math.max(5, earliest) || i.failed.includes("Expedite shipment")
        ? "Priority freight unavailable"
        : "",
      "Combine priority freight and a reserved shift.",
    ),
  ];
  const best = options
    .filter((o) => !o.reason)
    .sort((a, b) => a.total - b.total || a.late - b.late || a.fee - b.fee)[0];
  const base = options[0],
    chosen = options.find((o) => o.name === i.choice) ?? best;
  return {
    p,
    due,
    short,
    options,
    best,
    base,
    chosen,
    exposed: base.late ? p.value : 0,
  };
}
export function transition(
  i: Incident,
  action: string,
  option?: string,
  actual?: number,
): Incident {
  const { options, due } = model(i);
  const next = (
    phase: Phase,
    message: string,
    patch: Partial<Incident> = {},
  ) => ({ ...i, ...patch, phase, log: [...i.log, message] });
  if (
    action === "request" &&
    ["Open", "Reopened"].includes(i.phase) &&
    options.some((o) => o.name === option && !o.reason)
  )
    return next("Awaiting approval", "Requested · " + option, {
      choice: option,
    });
  if (i.phase === "Awaiting approval") {
    if (action === "approve")
      return next("Approved", "Demo client authorized · " + i.choice);
    if (action === "reject")
      return next("Open", "Request declined", { choice: undefined });
  }
  if (action === "run" && i.phase === "Approved") {
    const opt = options.find((o) => o.name === i.choice && !o.reason)!;
    return next(
      "Verifying",
      "Local worker completed · " + opt.name + " · " + money(opt.fee),
      { spent: i.spent + opt.fee },
    );
  }
  if (
    i.phase === "Verifying" &&
    action === "miss" &&
    i.choice !== "No intervention"
  )
    return next(
      "Reopened",
      "Receiving check failed · no goods at cutoff. Previous quote withdrawn.",
      {
        cutoff: Math.max(
          i.cutoff ?? 2,
          model(i).chosen.day -
            (i.choice!.includes("reschedule") ||
            i.choice === "Reschedule production"
              ? 1
              : 2),
        ),
        failed: [...i.failed, i.choice!],
        choice: undefined,
      },
    );
  if (
    i.phase === "Verifying" &&
    action === "deliver" &&
    actual !== undefined &&
    Number.isInteger(actual) &&
    actual >= Math.max(4, (i.cutoff ?? 0) + 3) &&
    actual <= 45
  )
    return next(
      "Resolved",
      "Client receipt · " +
        date(actual) +
        (actual > due ? " · SLA missed" : " · on time"),
      { actual },
    );
  throw Error("Action unavailable for this incident.");
}
