import { FormEvent, useEffect, useMemo, useState } from "react";
import {
  AlertRow,
  Condition,
  DeskAsset,
  HistoryRow,
  Reading,
  WorkOrder,
  api,
} from "./api";
import { SensorTraces } from "./charts";

type View = "register" | "asset" | "alerts" | "maintenance" | "methods";

function plantTime(value: string | null | undefined) {
  if (!value) return "—";
  return new Date(value).toLocaleString("en-US", {
    timeZone: "America/Chicago",
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function healthTone(health: number) {
  if (health < 45) return "stop";
  if (health < 70) return "inspect";
  if (health < 85) return "watch";
  return "ok";
}

export default function App() {
  const [view, setView] = useState<View>("register");
  const [assets, setAssets] = useState<DeskAsset[]>([]);
  const [selected, setSelected] = useState("P-101");
  const [alerts, setAlerts] = useState<AlertRow[]>([]);
  const [orders, setOrders] = useState<WorkOrder[]>([]);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [condition, setCondition] = useState<Condition | null>(null);
  const [readings, setReadings] = useState<Reading[]>([]);
  const [disclaimer, setDisclaimer] = useState("");
  const [faultModes, setFaultModes] = useState<string[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [mode, setMode] = useState("bearing_wear");
  const [severity, setSeverity] = useState(1.2);
  const [findings, setFindings] = useState("Inspection completed on the reliability desk.");

  const selectedAsset = useMemo(
    () => assets.find((asset) => asset.tag === selected) ?? assets[0],
    [assets, selected],
  );

  async function refresh(tag = selected) {
    const [desk, alertRows, orderRows, historyRows, meta, sim] = await Promise.all([
      api.desk(),
      api.alerts(),
      api.workOrders(),
      api.history(),
      api.meta(),
      api.sim(),
    ]);
    setAssets(desk.assets);
    setAlerts(alertRows);
    setOrders(orderRows);
    setHistory(historyRows);
    setDisclaimer(meta.disclaimer);
    setFaultModes(sim.fault_modes);
    const nextTag = desk.assets.some((asset) => asset.tag === tag) ? tag : desk.assets[0]?.tag;
    if (nextTag) {
      setSelected(nextTag);
      const [nextCondition, nextReadings] = await Promise.all([
        api.condition(nextTag),
        api.readings(nextTag),
      ]);
      setCondition(nextCondition);
      setReadings(nextReadings);
    }
  }

  useEffect(() => {
    refresh().catch((err: Error) => setError(err.message));
  }, []);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      await refresh(selected);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed");
    } finally {
      setBusy(false);
    }
  }

  function openAsset(tag: string) {
    setSelected(tag);
    setView("asset");
    refresh(tag).catch((err: Error) => setError(err.message));
  }

  async function schedule(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await run(() =>
      api.createOrder({
        tag: String(form.get("tag")),
        title: String(form.get("title")),
        work_type: String(form.get("work_type")),
        priority: String(form.get("priority")),
        notes: String(form.get("notes") || ""),
      }),
    );
  }

  return (
    <div className="shell">
      <aside className="rail">
        <div className="brand">
          <span className="brand-kicker">Plant reliability</span>
          <strong>Maintenance desk</strong>
        </div>
        <nav>
          {(
            [
              ["register", "Asset register"],
              ["asset", "Asset condition"],
              ["alerts", "Alert queue"],
              ["maintenance", "Work and history"],
              ["methods", "Methods and limits"],
            ] as Array<[View, string]>
          ).map(([id, label]) => (
            <button
              key={id}
              className={view === id ? "nav active" : "nav"}
              onClick={() => setView(id)}
            >
              {label}
            </button>
          ))}
        </nav>
        <div className="rail-assets">
          {assets.map((asset) => (
            <button
              key={asset.tag}
              className={selected === asset.tag ? "asset-chip active" : "asset-chip"}
              onClick={() => openAsset(asset.tag)}
            >
              <span>{asset.tag}</span>
              <em className={healthTone(asset.health)}>{asset.health.toFixed(0)}</em>
            </button>
          ))}
        </div>
      </aside>

      <main>
        <header className="top">
          <div>
            <p className="eyebrow">Simulated sensor streams · America/Chicago</p>
            <h1>
              {view === "register" && "Asset register"}
              {view === "asset" && `${selectedAsset?.tag ?? ""} ${selectedAsset?.name ?? ""}`}
              {view === "alerts" && "Alert queue"}
              {view === "maintenance" && "Maintenance schedule and history"}
              {view === "methods" && "Detector methods and limits"}
            </h1>
          </div>
          <div className="sim-controls">
            <button disabled={busy} onClick={() => run(() => api.advance(15))}>
              Advance 15 min
            </button>
            <button disabled={busy} onClick={() => run(() => api.advance(60))}>
              Advance 1 h
            </button>
            <button disabled={busy} className="ghost" onClick={() => run(() => api.reset())}>
              Reset seed
            </button>
          </div>
        </header>

        <p className="banner">{disclaimer || "Loading simulated plant…"}</p>
        {error && <p className="error">{error}</p>}

        {view === "register" && (
          <section>
            {assets.length === 0 ? (
              <p className="empty">No assets loaded. Reset the seed to rebuild the register.</p>
            ) : (
              <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Tag</th>
                    <th>Asset</th>
                    <th>Location</th>
                    <th>Health</th>
                    <th>Demo failure index</th>
                    <th>Temp °C</th>
                    <th>Vibration mm/s</th>
                    <th>Pressure bar</th>
                    <th>Hours since service</th>
                    <th>Open alerts</th>
                  </tr>
                </thead>
                <tbody>
                  {assets.map((asset) => (
                    <tr key={asset.tag} onClick={() => openAsset(asset.tag)}>
                      <td>{asset.tag}</td>
                      <td>
                        {asset.name}
                        <small>{asset.asset_class.replaceAll("_", " ")}</small>
                      </td>
                      <td>{asset.location}</td>
                      <td>
                        <span className={`pill ${healthTone(asset.health)}`}>
                          {asset.health.toFixed(1)}
                        </span>
                      </td>
                      <td>{(asset.failure_probability * 100).toFixed(1)}%</td>
                      <td>{asset.latest.temperature_c.toFixed(2)}</td>
                      <td>{asset.latest.vibration_mm_s.toFixed(2)}</td>
                      <td>{asset.latest.pressure_bar.toFixed(2)}</td>
                      <td>{asset.hours_since_service.toFixed(0)}</td>
                      <td>{asset.open_alerts}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
              </div>
            )}
          </section>
        )}

        {view === "asset" && selectedAsset && condition && (
          <section className="asset-layout">
            <div className="condition-strip">
              <div>
                <span>Health index</span>
                <strong className={healthTone(condition.health.health)}>
                  {condition.health.health.toFixed(1)}
                </strong>
              </div>
              <div>
                <span>Demo failure index</span>
                <strong>{(condition.failure_probability.probability * 100).toFixed(1)}%</strong>
                <small>Next 24 simulated hours. Not a real-world prediction.</small>
              </div>
              <div>
                <span>Runtime</span>
                <strong>{condition.operating_context.runtime_hours.toFixed(1)} h</strong>
              </div>
              <div>
                <span>Since service</span>
                <strong>{condition.operating_context.hours_since_service.toFixed(1)} h</strong>
              </div>
              <div>
                <span>Load</span>
                <strong>{condition.operating_context.load_pct.toFixed(1)}%</strong>
              </div>
            </div>

            <SensorTraces readings={readings} />

            <div className="split">
              <div>
                <h2>Which signal crossed which rule</h2>
                {condition.hits.length === 0 ? (
                  <p className="empty">No persisted detector rule is firing on this asset.</p>
                ) : (
                  <ul className="hits">
                    {condition.hits.map((hit) => (
                      <li key={hit.rule_id}>
                        <span className={`pill ${hit.severity}`}>{hit.severity}</span>
                        <div>
                          <strong>{hit.rule_id}</strong>
                          <p>{hit.explanation}</p>
                          <small>
                            {hit.signal} · value {hit.value} · threshold {hit.threshold}
                          </small>
                        </div>
                      </li>
                    ))}
                  </ul>
                )}
                <details>
                  <summary>Health formula and components</summary>
                  <p>{condition.health.formula}</p>
                  <pre>{JSON.stringify(condition.health.components, null, 2)}</pre>
                </details>
              </div>
              <div className="inject">
                <h2>Inject a simulated fault</h2>
                <p>
                  Faults change later readings only. Advance the clock to see the
                  detector response. This is a simulator control, not a plant action.
                </p>
                <label>
                  Mode
                  <select value={mode} onChange={(event) => setMode(event.target.value)}>
                    {faultModes.map((item) => (
                      <option key={item}>{item}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Severity {severity.toFixed(1)}
                  <input
                    type="range"
                    min="0.4"
                    max="2.2"
                    step="0.1"
                    value={severity}
                    onChange={(event) => setSeverity(Number(event.target.value))}
                  />
                </label>
                <button
                  disabled={busy}
                  onClick={() => run(() => api.inject(selectedAsset.tag, mode, severity))}
                >
                  Inject on {selectedAsset.tag}
                </button>
                <button
                  disabled={busy}
                  className="ghost"
                  onClick={() => run(() => api.clearFault(selectedAsset.tag))}
                >
                  Clear injected fault
                </button>
                <p className="muted">
                  Active fault: {selectedAsset.active_fault ?? "none"} · as of{" "}
                  {plantTime(condition.as_of)}
                </p>
                <p className="muted">
                  Health uses the latest 30 simulated minutes. After a repair,
                  advance the clock so healthy readings replace the fault window.
                </p>
              </div>
            </div>
          </section>
        )}

        {view === "alerts" && (
          <section>
            {alerts.length === 0 ? (
              <p className="empty">The alert queue is empty.</p>
            ) : (
              <ul className="alert-list">
                {alerts.map((alert) => (
                  <li key={alert.id}>
                    <span className={`pill ${alert.severity}`}>{alert.severity}</span>
                    <div>
                      <strong>
                        {alert.tag} · {alert.rule_id}
                      </strong>
                      <p>{alert.explanation}</p>
                      <small>
                        {alert.status} · {alert.signal} · opened {plantTime(alert.opened_at)}
                      </small>
                    </div>
                    {alert.status === "open" && (
                      <button
                        disabled={busy}
                        onClick={() => run(() => api.acknowledge(alert.id))}
                      >
                        Acknowledge
                      </button>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        )}

        {view === "maintenance" && (
          <section className="split">
            <div>
              <h2>Schedule work</h2>
              <form className="stack" onSubmit={schedule}>
                <label>
                  Asset
                  <select name="tag" defaultValue={selected}>
                    {assets.map((asset) => (
                      <option key={asset.tag}>{asset.tag}</option>
                    ))}
                  </select>
                </label>
                <label>
                  Title
                  <input name="title" required minLength={3} defaultValue="Inspect flagged asset" />
                </label>
                <label>
                  Work type
                  <select name="work_type" defaultValue="inspection">
                    <option>inspection</option>
                    <option>lubrication</option>
                    <option>repair</option>
                    <option>overhaul</option>
                  </select>
                </label>
                <label>
                  Priority
                  <select name="priority" defaultValue="inspect">
                    <option>watch</option>
                    <option>inspect</option>
                    <option>stop</option>
                  </select>
                </label>
                <label>
                  Notes
                  <input name="notes" />
                </label>
                <button disabled={busy} type="submit">
                  Schedule
                </button>
              </form>
              <h2>Open work</h2>
              {orders.filter((order) => order.status !== "completed").length === 0 ? (
                <p className="empty">No open work orders.</p>
              ) : (
                <ul className="work-list">
                  {orders
                    .filter((order) => order.status !== "completed")
                    .map((order) => (
                      <li key={order.id}>
                        <div>
                          <strong>
                            {order.tag} · {order.title}
                          </strong>
                          <small>
                            {order.status} · {order.work_type} · {order.priority} ·{" "}
                            {plantTime(order.scheduled_for)}
                          </small>
                        </div>
                        {order.status === "scheduled" && (
                          <button disabled={busy} onClick={() => run(() => api.startOrder(order.id))}>
                            Start
                          </button>
                        )}
                        <button
                          disabled={busy}
                          onClick={() => run(() => api.completeOrder(order.id, findings))}
                        >
                          Complete
                        </button>
                      </li>
                    ))}
                </ul>
              )}
              <label>
                Completion findings
                <input value={findings} onChange={(event) => setFindings(event.target.value)} />
              </label>
            </div>
            <div>
              <h2>Maintenance history</h2>
              {history.length === 0 ? (
                <p className="empty">No completed work yet.</p>
              ) : (
                <div className="table-wrap">
                <table>
                  <thead>
                    <tr>
                      <th>When</th>
                      <th>Asset</th>
                      <th>Type</th>
                      <th>Findings</th>
                      <th>Cleared fault</th>
                    </tr>
                  </thead>
                  <tbody>
                    {history.map((row) => (
                      <tr key={row.id}>
                        <td>{plantTime(row.completed_at)}</td>
                        <td>{row.tag}</td>
                        <td>{row.work_type}</td>
                        <td>{row.findings}</td>
                        <td>{row.cleared_fault ?? "—"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                </div>
              )}
            </div>
          </section>
        )}

        {view === "methods" && condition && (
          <section className="methods">
            <h2>Health score</h2>
            <p>{condition.health.formula}</p>
            <h2>Demo failure-probability index</h2>
            <p>{condition.failure_probability.formula}</p>
            <ul>
              {condition.failure_probability.assumptions.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <h2>Limits</h2>
            <ul>
              {condition.failure_probability.limits.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
            <p>
              Detectors use rolling statistics, classic and robust z-scores, EWMA,
              and multivariate rules. Each alert names the signal and the rule.
            </p>
          </section>
        )}
      </main>
    </div>
  );
}
