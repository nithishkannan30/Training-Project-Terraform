import React, { useCallback, useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import "./styles.css";

async function api(path, body) {
  const res = await fetch("/api" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw Object.assign(new Error(typeof data.detail === "string" ? data.detail : "Request failed"), { status: res.status });
  return data;
}

// Loads a URL now and every 10 seconds, so running reviews update by themselves
function useLive(path, onLoggedOut) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const load = useCallback(() => api(path).then(
    (d) => { setData(d); setError(""); },
    (e) => (e.status === 401 ? onLoggedOut() : setError(e.message)),
  ), [path, onLoggedOut]);
  useEffect(() => {
    setData(null);
    load();
    const timer = setInterval(load, 10000);
    return () => clearInterval(timer);
  }, [load]);
  return [data, error, load];
}

const Badge = ({ value }) => <span className={`badge ${String(value).toLowerCase()}`}>{value}</span>;
const when = (t) => new Date(t).toLocaleString();
const SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "UNKNOWN"];
const COLORS = { CRITICAL: "#be123c", HIGH: "#f43f5e", MEDIUM: "#f59e0b", LOW: "#38bdf8", UNKNOWN: "#94a3b8" };

function Donut({ parts }) {
  const total = parts.reduce((sum, p) => sum + p.value, 0);
  let start = 0;
  return (
    <div className="donut-wrap">
      <svg viewBox="0 0 36 36" className="donut" role="img" aria-label={parts.map((p) => `${p.label} ${p.value}`).join(", ")}>
        <circle cx="18" cy="18" r="15.9155" className="track" />
        {total > 0 && parts.filter((p) => p.value).map((p) => {
          const size = (p.value / total) * 100, offset = 25 - start;
          start += size;
          return <circle key={p.label} cx="18" cy="18" r="15.9155" stroke={p.color} strokeDasharray={`${size} ${100 - size}`} strokeDashoffset={offset} />;
        })}
        <text x="18" y="20.5">{total}</text>
      </svg>
      <ul className="legend">{parts.map((p) => <li key={p.label}><i style={{ background: p.color }} />{p.label}<b>{p.value}</b></li>)}</ul>
    </div>
  );
}

// Passed and not passed reviews for each of the last 7 days
function Week({ reviews }) {
  const days = [...Array(7)].map((_, i) => {
    const day = new Date();
    day.setDate(day.getDate() - 6 + i);
    const mine = reviews.filter((r) => new Date(r.created_at).toDateString() === day.toDateString());
    const passed = mine.filter((r) => r.status === "PASSED").length;
    return { label: day.toLocaleDateString(undefined, { weekday: "short" }), passed, other: mine.length - passed };
  });
  const top = Math.max(1, ...days.map((d) => d.passed + d.other));
  return (
    <div className="week">
      {days.map((d, i) => (
        <div key={i} title={`${d.passed} passed, ${d.other} other`}>
          <span>{d.passed + d.other || ""}</span>
          <div className="bar">
            <div className="other" style={{ height: `${(d.other / top) * 100}%` }} />
            <div className="ok" style={{ height: `${(d.passed / top) * 100}%` }} />
          </div>
          <small>{d.label}</small>
        </div>
      ))}
    </div>
  );
}

// Where this pull request is: review -> merge -> plan -> approval -> applied
function Progress({ review, deployment }) {
  const d = deployment?.status;
  const checked = { PASSED: "done", BLOCKED: "bad", FAILED: "bad" }[review.status] || "now";
  const planned = !d ? "" : d === "PLANNING" || d === "MERGED" ? "now" : d === "FAILED" && !deployment.decided_by ? "bad" : "done";
  const approval = d === "AWAITING_APPROVAL" ? "now" : d === "REJECTED" ? "bad" : deployment?.decided_by ? "done" : "";
  const applied = d === "APPLIED" ? "done" : d === "APPROVED" || d === "APPLYING" ? "now" : d === "FAILED" && deployment.decided_by ? "bad" : "";
  const steps = [["PR received", "done"], [`Checks: ${review.status}`, checked], ["Merged", deployment ? "done" : ""],
                 ["Terraform plan", planned], ["Human approval", approval], ["Applied to AWS", applied]];
  return (
    <section className="card">
      <ol className="steps">
        {steps.map(([label, state], i) => <li key={label} className={state}><span>{state === "done" ? "✓" : state === "bad" ? "✕" : i + 1}</span>{label}</li>)}
      </ol>
      {(d === "SUPERSEDED" || d === "NO_CHANGES") && <p className="muted">Deployment: {d}</p>}
      {d === "AWAITING_APPROVAL" && <p><a href="#/">Go to the dashboard to approve and apply →</a></p>}
    </section>
  );
}

function Findings({ findings }) {
  const [level, setLevel] = useState("ALL");
  const [search, setSearch] = useState("");
  const shown = findings.filter((f) => (level === "ALL" || f.severity === level)
    && `${f.rule_id} ${f.resource} ${f.file} ${f.message}`.toLowerCase().includes(search.toLowerCase()));
  const present = SEVERITIES.filter((s) => findings.some((f) => f.severity === s));
  const count = (s) => findings.filter((f) => f.severity === s).length;
  return (
    <section className="card">
      <h3>Findings</h3>
      {!findings.length ? <p className="good">No findings. Clean code.</p> : (
        <>
          <Donut parts={present.map((s) => ({ label: s, value: count(s), color: COLORS[s] }))} />
          <div className="filters">
            {["ALL", ...present].map((s) => (
              <button key={s} className={`chip ${level === s ? "on" : ""}`} onClick={() => setLevel(s)}>
                {s} {s === "ALL" ? findings.length : count(s)}
              </button>
            ))}
            <input type="search" placeholder="Search rule, resource or file" value={search} onChange={(e) => setSearch(e.target.value)} />
          </div>
          {shown.map((f, i) => (
            <div className="finding" key={i} style={{ borderLeftColor: COLORS[f.severity] }}>
              <div><Badge value={f.severity} /> <strong>{f.message}</strong></div>
              <small><code>{f.resource}</code> · {f.file}{f.line ? `:${f.line}` : ""} · {f.rule_id} · found by {f.source}</small>
            </div>
          ))}
          {!shown.length && <p className="muted">Nothing matches.</p>}
        </>
      )}
    </section>
  );
}

function AgentCard({ tone, icon, title, question, summary, children }) {
  return (
    <section className={`card agent ${tone}`}>
      <div className="agent-head"><span className="icon" aria-hidden="true">{icon}</span><div><h3>{title}</h3><small>{question}</small></div></div>
      <p className="summary">{summary}</p>
      {children}
    </section>
  );
}

function Agents({ ai, sizing, intent }) {
  const fixes = ai?.items || [], sizes = sizing?.items || [], flags = intent?.flags || [];
  const verified = fixes.filter((f) => f.verified).length;
  const intentSummary = !intent ? "Did not run" : intent.status === "no_changes" ? "Nothing changes"
    : intent.status !== "ok" ? "Not checked" : flags.length ? `${flags.length} unexplained change(s)` : "Every change explained";
  const steps = (list) => list?.length > 0 && (
    <details><summary>Agent steps ({list.length})</summary><ol>{list.map((s, n) => <li key={n}>{s}</li>)}</ol></details>
  );
  return (
    <div className="agents">
      <AgentCard tone="violet" icon="🛠" title="Fix agent" question="Is it safe?"
        summary={fixes.length ? `${verified} of ${fixes.length} fix(es) verified` : ai?.status === "error" ? "Could not run" : "Nothing to fix"}>
        {fixes.map((item, i) => (
          <details key={i}>
            <summary><code>{item.resource}</code> <Badge value={item.verified ? "Verified" : "Not verified"} /></summary>
            <p>{item.explanation}</p>
            {!item.verified && item.reason && <p className="error">{item.reason}</p>}
            {item.fixed_code && <pre>{item.fixed_code}</pre>}
            {steps(item.steps)}
          </details>
        ))}
      </AgentCard>

      <AgentCard tone="teal" icon="💰" title="Cost agent" question="Can it be cheaper?"
        summary={sizes.length ? sizes.map((s) => s.verdict).join(" · ") : sizing ? "No server to resize" : "Did not run"}>
        {sizes.map((item, i) => (
          <details key={i}>
            <summary><code>{item.resource}</code> ({item.current})</summary>
            <p>Based on: {item.basis}</p>
            {item.evidence && <p>{item.evidence}</p>}
            {item.price && <p>Price: {item.price}</p>}
            {steps(item.steps)}
          </details>
        ))}
        {sizes.length > 0 && <small className="muted">Advice only.</small>}
      </AgentCard>

      <AgentCard tone={flags.length ? "rose" : "blue"} icon="🔍" title="Intent agent" question="Is it what you meant?" summary={intentSummary}>
        {flags.map((f, i) => <p key={i}><code>{f.address}</code> ({f.change}): {f.reason}</p>)}
        {intent?.note && <p className="muted">{intent.note}</p>}
        {intent?.changes?.length > 0 && (
          <details><summary>What this PR changes ({intent.changes.length})</summary>
            <ul>{intent.changes.map((c) => <li key={c.address}>{c.change}: <code>{c.address}</code></li>)}</ul>
          </details>
        )}
        {steps(intent?.steps)}
      </AgentCard>
    </div>
  );
}

function Login({ onDone }) {
  const [form, setForm] = useState({ username: "", password: "" });
  const [error, setError] = useState("");
  const submit = (e) => {
    e.preventDefault();
    api("/login", form).then((u) => onDone(u.username), (err) => setError(err.message));
  };
  const field = (name, type) => (
    <label>{name}
      <input type={type} required value={form[name]} onChange={(e) => setForm({ ...form, [name]: e.target.value })} />
    </label>
  );
  return (
    <form className="card login" onSubmit={submit}>
      <div className="logo">TF</div>
      <h1>Terraform Reviewer</h1>
      <p className="muted">Check infrastructure before it reaches AWS</p>
      {field("username", "text")}
      {field("password", "password")}
      {error && <p className="error">{error}</p>}
      <button>Log in</button>
    </form>
  );
}

function Deployments({ onLoggedOut }) {
  const [list, , reload] = useLive("/deployments", onLoggedOut);
  const [problem, setProblem] = useState("");
  if (!list?.length) return null;
  const decide = (d, decision) => {
    const removes = d.changes.filter((c) => c.actions.includes("delete")).length;
    const question = `Apply ${d.changes.length} change(s) to real AWS?` + (removes ? ` ${removes} of them DELETE a resource.` : "");
    if (decision === "approved" && !confirm(question)) return;
    api(`/deployments/${d.id}/decision`, { decision }).then(
      () => { setProblem(""); reload(); },
      (e) => (e.status === 401 ? onLoggedOut() : setProblem(e.message)),
    );
  };
  return (
    <section className="card">
      <h3>Deployments</h3>
      {problem && <p className="error">{problem}</p>}
      {list.map((d) => (
        <details key={d.id} open={d.status === "AWAITING_APPROVAL"}>
          <summary>{d.repo} #{d.pr_number} <code>{d.merge_sha.slice(0, 7)}</code> <Badge value={d.status} />{d.decided_by && ` by ${d.decided_by}`}</summary>
          <ul>{d.changes.map((c) => (
            <li key={c.address} className={c.actions.includes("delete") ? "error" : ""}>{c.actions.join(" then ")} <code>{c.address}</code></li>
          ))}</ul>
          {d.message && <pre>{d.message}</pre>}
          {d.status === "AWAITING_APPROVAL" && (
            <p>
              <button onClick={() => decide(d, "approved")}>Approve and apply</button>
              <button className="reject" onClick={() => decide(d, "rejected")}>Reject</button>
            </p>
          )}
        </details>
      ))}
    </section>
  );
}

function History({ onLoggedOut }) {
  const [data, error] = useLive("/reviews", onLoggedOut);
  if (!data) return <p>{error || "Loading…"}</p>;
  const n = (s) => data.counts[s] || 0;
  const total = Object.values(data.counts).reduce((a, b) => a + b, 0);
  return (
    <>
      <div className="stats">
        {[["Total reviews", total, "violet"], ["Passed", n("PASSED"), "teal"], ["Blocked", n("BLOCKED"), "rose"], ["Failed", n("FAILED"), "amber"]].map(([label, value, tone]) => (
          <div className={`stat ${tone}`} key={label}><strong>{value}</strong>{label}</div>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <div className="charts">
        <section className="card">
          <h3>Results</h3>
          <Donut parts={[{ label: "Passed", value: n("PASSED"), color: "#14b8a6" }, { label: "Blocked", value: n("BLOCKED"), color: "#f43f5e" },
                         { label: "Failed", value: n("FAILED"), color: "#f59e0b" },
                         { label: "Running", value: total - n("PASSED") - n("BLOCKED") - n("FAILED"), color: "#8b5cf6" }]} />
        </section>
        <section className="card">
          <h3>Last 7 days</h3>
          <Week reviews={data.reviews} />
        </section>
      </div>
      <Deployments onLoggedOut={onLoggedOut} />
      <div className="card scroll">
        <h3>Reviews</h3>
        <table>
          <thead><tr><th>Review</th><th>Pull request</th><th>Branch</th><th>Commit</th><th>Result</th><th>Decision</th><th>When</th></tr></thead>
          <tbody>
            {data.reviews.map((r) => (
              <tr key={r.id} className="row" onClick={() => (location.hash = `#/review/${r.id}`)}>
                <td><a href={`#/review/${r.id}`}>#{r.id}</a></td>
                <td>{r.repo} #{r.pr_number}</td>
                <td>{r.branch}</td>
                <td><code>{r.commit_sha.slice(0, 7)}</code></td>
                <td><Badge value={r.status} /></td>
                <td>{r.decision ? <Badge value={r.decision} /> : "–"}</td>
                <td>{when(r.created_at)}</td>
              </tr>
            ))}
          </tbody>
        </table>
        {!data.reviews.length && <p>No reviews yet. Open a pull request to create one.</p>}
      </div>
    </>
  );
}

function Detail({ id, onLoggedOut }) {
  const [data, error, reload] = useLive(`/reviews/${id}`, onLoggedOut);
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState("");
  const [deployments] = useLive("/deployments", onLoggedOut);
  if (!data) return <p>{error || "Loading…"}</p>;
  const { review: r, findings, cost, ai, sizing, intent, decisions, latest } = data;
  const decide = (decision) => api(`/reviews/${id}/decision`, { decision, note }).then(
    () => { setNote(""); setProblem(""); reload(); },
    (e) => (e.status === 401 ? onLoggedOut() : setProblem(e.message)),
  );
  return (
    <>
      <a href="#/">← All reviews</a>
      <div className="hero">
        <div>
          <h2>{r.repo} #{r.pr_number} <Badge value={r.status} /></h2>
          <p>Branch {r.branch}, commit <code>{r.commit_sha.slice(0, 7)}</code></p>
        </div>
        <div className="hero-side">
          {cost?.status === "ok" && <p className="money">${cost.total.toFixed(2)}<small> per month{cost.limit != null && `, limit $${cost.limit}`}</small></p>}
          <a href={`https://github.com/${r.repo}/pull/${r.pr_number}`} target="_blank" rel="noreferrer">Open on GitHub ↗</a>
        </div>
      </div>

      <Progress review={r} deployment={deployments?.find((d) => d.repo === r.repo && d.pr_number === r.pr_number && d.head_sha === r.commit_sha)} />
      <Agents ai={ai} sizing={sizing} intent={intent} />
      <Findings findings={findings} />

      {cost && (cost.status !== "ok" || cost.top.length > 0) && (
        <section className="card">
          <h3>Cost breakdown</h3>
          {cost.status === "ok"
            ? <ul>{cost.top.map(([name, amount]) => <li key={name}><code>{name}</code> ${amount.toFixed(2)}</li>)}</ul>
            : <p>Not estimated: {cost.note}</p>}
        </section>
      )}

      <section className="card">
        <h3>Decision</h3>
        {decisions.map((d, i) => (
          <p key={i}><Badge value={d.decision} /> {d.username}, {when(d.created_at)}{d.note && `: ${d.note}`}</p>
        ))}
        {latest ? (
          <>
            <textarea placeholder="Reason (optional)" maxLength={500} value={note} onChange={(e) => setNote(e.target.value)} />
            <button disabled={r.status !== "PASSED"} onClick={() => decide("approved")}>Approve</button>
            <button className="reject" onClick={() => decide("rejected")}>Reject</button>
            {r.status !== "PASSED" && <p>Only a passed review can be approved.</p>}
          </>
        ) : <p>A newer commit exists for this pull request, so this one can no longer be decided.</p>}
        {problem && <p className="error">{problem}</p>}
      </section>
    </>
  );
}

function App() {
  const [user, setUser] = useState(undefined); // undefined = still checking
  const [route, setRoute] = useState(location.hash);
  const loggedOut = useCallback(() => setUser(null), []);
  useEffect(() => {
    api("/me").then((u) => setUser(u.username), loggedOut);
    const change = () => setRoute(location.hash);
    addEventListener("hashchange", change);
    return () => removeEventListener("hashchange", change);
  }, [loggedOut]);
  if (user === undefined) return null;
  if (!user) return <Login onDone={setUser} />;
  const id = route.match(/^#\/review\/(\d+)$/)?.[1];
  return (
    <main>
      <header>
        <h1><a href="#/"><span className="logo small">TF</span> Terraform Reviewer</a></h1>
        <span>{user} <button className="plain" onClick={() => api("/logout", {}).then(loggedOut)}>Log out</button></span>
      </header>
      {id ? <Detail key={id} id={id} onLoggedOut={loggedOut} /> : <History onLoggedOut={loggedOut} />}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
