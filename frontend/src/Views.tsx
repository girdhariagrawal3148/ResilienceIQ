import { useState } from "react";
import {
  CalendarDays,
  ChevronRight,
  CircleAlert,
  Clock3,
  Coins,
  TrendingDown,
  ArrowUpDown,
  ArrowDown,
  ArrowUp,
  Search,
  List,
  ChartGantt,
  OctagonAlert,
  TriangleAlert,
  Info,
  Filter,
  CheckCircle2,
} from "lucide-react";
import { type Incident, model, date, money, catalog } from "./model.ts";

type ViewProps = { items: Incident[]; detail: (i: Incident) => void };
const severity = (i: Incident) => {
  const late = model(i).base.late;
  return late >= 5 ? "Critical" : late > 1 ? "High" : late ? "Moderate" : "Low";
};
const riskIcons = {
  Critical: OctagonAlert,
  High: TriangleAlert,
  Moderate: Info,
  Low: CheckCircle2,
};

export function Overview({ items, detail }: ViewProps) {
  const sum = (fn: (m: ReturnType<typeof model>) => number) =>
    items.reduce((total, i) => total + fn(model(i)), 0);
  const ranked = items
    .filter((i) => model(i).exposed)
    .sort((a, b) => model(b).exposed - model(a).exposed);
  const exposure = sum((m) => m.exposed);
  const metrics = [
    {
      label: "Active incidents",
      value: items.length,
      caption:
        items.filter((i) => severity(i) === "Critical").length + " critical",
      Icon: CircleAlert,
    },
    {
      label: "Revenue at risk",
      value: money(exposure),
      caption:
        ranked.length +
        (ranked.length === 1 ? " order" : " orders") +
        " at risk",
      Icon: Coins,
    },
    {
      label: "Projected penalties",
      value: money(sum((m) => m.base.loss)),
      caption: "Without intervention",
      Icon: Clock3,
    },
    {
      label: "Potential savings",
      value: money(sum((m) => m.base.loss - m.chosen.total)),
      caption: "After recovery costs",
      Icon: TrendingDown,
    },
  ];
  return (
    <>
      <section className="metrics panel">
        {metrics.map(({ label, value, caption, Icon }) => (
          <div key={label}>
            <span>
              <Icon size={17} />
              {label}
            </span>
            <b>{value}</b>
            <sub>{caption}</sub>
          </div>
        ))}
      </section>
      <div className="grid overview">
        <Forecast items={items} />
        <Exposure items={ranked} detail={detail} total={exposure} />
      </div>
    </>
  );
}

function Forecast({ items }: { items: Incident[] }) {
  const [range, setRange] = useState(14),
    [hover, setHover] = useState<number>();
  const series = Array.from({ length: range }, (_, d) =>
    [false, true].map((recovery) =>
      items.reduce((sum, i) => {
        const { base, chosen, p, due } = model(i),
          opt = recovery ? chosen : base;
        return sum + Math.min(opt.loss, Math.max(0, d - due) * p.rate);
      }, 0),
    ),
  );
  const step = Math.max(
    100,
    Math.ceil(Math.max(...series[range - 1]) / 500) * 100,
  );
  const x = (d: number) => (d / (range - 1)) * 554 + 58,
    y = (v: number) => 180 - (v / (step * 5)) * 160;
  const day = hover ?? range - 1;
  return (
    <section className="panel chart">
      <div className="between">
        <h2>Penalty forecast</h2>
        <select
          aria-label="Forecast period"
          value={range}
          onChange={(e) => {
            setRange(+e.target.value);
            setHover(undefined);
          }}
        >
          {[10, 14, 21, 30].map((n) => (
            <option key={n} value={n}>
              {n} days
            </option>
          ))}
        </select>
      </div>
      <div className="legend">
        <span>Without action</span>
        <span>With recovery</span>
      </div>
      <svg
        className="plot"
        viewBox="0 0 630 212"
        role="img"
        aria-label={
          "Projected penalties by " +
          date(range - 1) +
          " " +
          series.at(-1)!.map(money).join(" versus ")
        }
        onMouseLeave={() => setHover(undefined)}
      >
        <defs>
          <linearGradient id="wash" x2="0" y2="1">
            <stop stopColor="#ff662c" stopOpacity=".18" />
            <stop offset="1" stopColor="#ff662c" stopOpacity=".015" />
          </linearGradient>
        </defs>
        {[0, 1, 2, 3, 4, 5].map((n) => (
          <g key={n}>
            <text x="0" y={y(n * step) + 4}>
              {money(n * step)}
            </text>
            <path
              d={`M58 ${y(n * step)}H612`}
              stroke="#e2e5ec"
              strokeDasharray={n ? "3 3" : ""}
            />
          </g>
        ))}
        {Array.from({ length: 7 }, (_, n) =>
          Math.round((n * (range - 1)) / 6),
        ).map((d) => (
          <text
            key={d}
            x={x(d)}
            y="205"
            textAnchor={d === range - 1 ? "end" : "middle"}
          >
            {date(d)}
          </text>
        ))}
        {[0, 1].map((k) => {
          const line = series
              .map((a, d) => (d ? "L" : "M") + x(d) + " " + y(a[k]))
              .join(" "),
            color = k ? "#1769da" : "#f45b22";
          return (
            <g key={k}>
              {!k && <path d={line + " V180 H58 Z"} fill="url(#wash)" />}
              <path
                d={line}
                stroke={color}
                strokeWidth="2.7"
                fill="none"
                strokeLinejoin="round"
                strokeDasharray={k ? "6 4" : ""}
              />
              <circle
                cx={x(day)}
                cy={y(series[day][k])}
                r="4.5"
                fill={color}
                stroke="white"
                strokeWidth="1.5"
              />
            </g>
          );
        })}
        {series.map((_, d) => (
          <rect
            key={d}
            x={x(d) - 277 / (range - 1)}
            width={554 / (range - 1)}
            height="190"
            fill="transparent"
            onPointerEnter={() => setHover(d)}
          />
        ))}
        {hover !== undefined && (
          <g pointerEvents="none">
            <path
              d={`M${x(day)} 16V180`}
              stroke="#64748b"
              strokeDasharray="3 3"
            />
            <g
              transform={`translate(${day < range / 2 ? x(day) + 10 : x(day) - 165} 26)`}
            >
              <rect width="155" height="54" rx="4" fill="#252d42" />
              <text x="12" y="21" style={{ fill: "white" }}>
                {date(day)}
              </text>
              <text x="12" y="41" style={{ fill: "white" }}>
                {series[day].map(money).join(" vs ")}
              </text>
            </g>
          </g>
        )}
      </svg>
    </section>
  );
}

const colours = ["#1769da", "#7556cd", "#00a2a5", "#ff8245", "#d24f89"];
function Exposure({ items, total, detail }: ViewProps & { total: number }) {
  const [focus, setFocus] = useState<number>();
  const slice = items[focus ?? -1];
  const orders = items.map((i) => model(i).p);
  const repeatClient = new Set(orders.map((p) => p.customer)).size < orders.length;
  const value = slice ? model(slice).exposed : total;
  const share = (i: Incident) => (100 * model(i).exposed) / total;
  return (
    <section className="panel exposure">
      <h2>Exposure by {repeatClient ? "order" : "client"}</h2>
      {items.length ? (
        <div className="distribution">
          <div className="donut">
            <svg viewBox="0 0 120 120" aria-hidden="true">
              {items.map((i, n) => {
                const start = items
                  .slice(0, n)
                  .reduce((s, j) => s + share(j), 0);
                const size =
                  share(i) -
                  (items.length > 1 ? Math.min(share(i) * 0.08, 0.6) : 0);
                return (
                  <circle
                    key={i.id}
                    transform="rotate(-90 60 60)"
                    cx="60"
                    cy="60"
                    r="49"
                    pathLength="100"
                    fill="none"
                    stroke={colours[n % colours.length]}
                    opacity={!slice || focus === n ? 1 : 0.25}
                    strokeWidth={focus === n ? 16 : 13}
                    strokeDasharray={size + " " + (100 - size)}
                    strokeDashoffset={-start}
                    onMouseEnter={() => setFocus(n)}
                    onMouseLeave={() => setFocus(undefined)}
                    onClick={() => detail(i)}
                  />
                );
              })}
            </svg>
            <div>
              <b>{money(value)}</b>
              <sub>
                {slice
                  ? Math.round(share(slice)) + "% of total"
                  : "Total at risk"}
              </sub>
            </div>
          </div>
          <div className="customers">
            {items.map((i, n) => (
              <button
                className="plain"
                key={i.id}
                onClick={() => detail(i)}
                onMouseEnter={() => setFocus(n)}
                onFocus={() => setFocus(n)}
                onBlur={() => setFocus(undefined)}
                onMouseLeave={() => setFocus(undefined)}
              >
                <i style={{ background: colours[n % colours.length] }} />
                <span>
                  {orders[n].customer}
                  {repeatClient && <sub>{orders[n].po}</sub>}
                </span>
                <strong>{money(model(i).exposed)}</strong>
              </button>
            ))}
          </div>
        </div>
      ) : (
        <p className="empty">No client orders at risk.</p>
      )}
    </section>
  );
}

export function Timeline({ items, detail }: ViewProps) {
  const days = Math.max(14, ...items.map((i) => model(i).base.day + 1));
  const pos = (day: number) => ((day + 0.5) / days) * 100 + "%";
  return (
    <div className="scroll">
      <div className="gantt" style={{ minWidth: 420 + days * 37 }}>
        <div className="ganttHeader">
          <b>Client order</b>
          <div>
            {Array.from({ length: days }, (_, d) => (
              <span key={d}>{date(d)}</span>
            ))}
          </div>
          <b>Delay</b>
        </div>
        {items.map((i) => {
          const { p, base, chosen, due } = model(i);
          return (
            <button
              key={i.id}
              className="plain schedule"
              onClick={() => detail(i)}
              aria-label={
                p.customer +
                ", due " +
                date(due) +
                ", without action " +
                date(base.day) +
                ", with recovery " +
                date(chosen.day)
              }
            >
              <span>
                {p.customer}
                <sub>{p.order}</sub>
              </span>
              <span
                className="track"
                style={{ backgroundSize: 100 / days + "% 100%" }}
              >
                <i
                  style={{ left: pos(0), width: (base.day / days) * 100 + "%" }}
                  title={"Without action · " + date(base.day)}
                />
                <i
                  style={{
                    left: pos(0),
                    width: (chosen.day / days) * 100 + "%",
                  }}
                  title={"With recovery · " + date(chosen.day)}
                />
                <b style={{ left: pos(due) }} title={"Due · " + date(due)} />
              </span>
              <span>
                {base.late ? base.late + "d" : "On time"}{" "}
                <ChevronRight size={15} />
              </span>
            </button>
          );
        })}
      </div>
      <div className="legend">
        <span>Without action</span>
        <span>With recovery</span>
        <span>Due date</span>
      </div>
    </div>
  );
}
const columns = [
  "Purchase order",
  "Supplier",
  "Delay",
  "Risk",
  "Client order",
  "Exposure",
  "Status",
];
function values(i: Incident) {
  const { p, exposed, base } = model(i);
  return [p.po, p.vendor, i.delay, base.late, p.customer, exposed, i.phase];
}
export function Queue({ items, detail, page }: { page: number } & ViewProps) {
  const [query, search] = useState(""),
    [filter, setFilter] = useState("All risks"),
    [timeline, setTimeline] = useState(false);
  const [sort, setSort] = useState({ col: 0, dir: 1 });
  const rows = items
    .filter(
      (i) =>
        [...Object.values(catalog[i.id]), i.phase, i.body]
          .join(" ")
          .toLowerCase()
          .includes(query.toLowerCase()) &&
        (filter === "All risks" || severity(i) === filter),
    )
    .sort((a, b) => {
      const x = values(a)[sort.col],
        y = values(b)[sort.col];
      return (
        sort.dir * String(x).localeCompare(String(y), "en", { numeric: true })
      );
    });
  return (
    <section className="panel table">
      <div className="between toolbar">
        <div className="tabs">
          {page === 0 ? (
            <>
              <button
                className="plain"
                aria-pressed={!timeline}
                onClick={() => setTimeline(false)}
              >
                <List size={17} />
                Active incidents <small>{rows.length}</small>
              </button>
              <button
                className="plain"
                aria-pressed={timeline}
                onClick={() => setTimeline(true)}
              >
                <ChartGantt size={17} />
                Delivery timeline
              </button>
            </>
          ) : (
            <h2>
              {page === 1 ? "Supplier notices" : "Pending actions"}{" "}
              <small>{rows.length}</small>
            </h2>
          )}
        </div>
        <div className="row">
          <label className="field">
            <Search size={16} />
            <input
              type="search"
              aria-label="Search incidents"
              placeholder="Search incidents"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
          </label>
          <label className="field">
            <Filter size={15} />
            <select
              aria-label="Risk"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              {["All risks", "Critical", "High", "Moderate", "Low"].map((f) => (
                <option key={f}>{f}</option>
              ))}
            </select>
          </label>
        </div>
      </div>
      {timeline ? (
        <Timeline items={rows} detail={detail} />
      ) : (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {columns.map((h, n) => {
                  const Sort =
                    sort.col === n
                      ? sort.dir === 1
                        ? ArrowUp
                        : ArrowDown
                      : ArrowUpDown;
                  return (
                    <th
                      key={h}
                      aria-sort={
                        sort.col !== n
                          ? "none"
                          : sort.dir === 1
                            ? "ascending"
                            : "descending"
                      }
                    >
                      <button
                        className="plain"
                        onClick={() =>
                          setSort({
                            col: n,
                            dir: sort.col === n ? -sort.dir : 1,
                          })
                        }
                      >
                        {h}
                        <Sort size={13} />
                      </button>
                    </th>
                  );
                })}
                <th aria-label="Open incident" />
              </tr>
            </thead>
            <tbody>
              {rows.map((i) => {
                const { p, exposed } = model(i),
                  risk = severity(i),
                  Icon = riskIcons[risk];
                return (
                  <tr key={i.id} onClick={() => detail(i)}>
                    <td>
                      <button className="plain link">{p.po}</button>
                    </td>
                    <td>
                      {p.vendor}
                      <sub>{p.part}</sub>
                    </td>
                    <td>
                      {i.delay} {i.delay === 1 ? "day" : "days"}
                    </td>
                    <td>
                      <span className={"pill " + risk}>
                        <Icon size={14} />
                        {risk}
                      </span>
                    </td>
                    <td>
                      {p.customer}
                      <sub>{p.order}</sub>
                    </td>
                    <td>
                      <strong>{money(exposed)}</strong>
                    </td>
                    <td>
                      <span className="state">{i.phase}</span>
                    </td>
                    <td>
                      <ChevronRight size={16} />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      {!rows.length && (
        <p className="empty">
          {items.length
            ? "No matching incidents."
            : page === 3
              ? "No pending actions. Request a recovery plan from an incident."
              : "No open incidents."}
        </p>
      )}
    </section>
  );
}
