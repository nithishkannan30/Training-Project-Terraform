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
      <h1>Terraform Reviewer</h1>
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
        {[["Reviews", total], ["Passed", n("PASSED")], ["Blocked", n("BLOCKED")], ["Failed", n("FAILED")]].map(([label, value]) => (
          <div className="card stat" key={label}><strong>{value}</strong>{label}</div>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <Deployments onLoggedOut={onLoggedOut} />
      <div className="card scroll">
        <table>
          <thead><tr><th>Review</th><th>Pull request</th><th>Branch</th><th>Commit</th><th>Result</th><th>Decision</th><th>When</th></tr></thead>
          <tbody>
            {data.reviews.map((r) => (
              <tr key={r.id}>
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
  if (!data) return <p>{error || "Loading…"}</p>;
  const { review: r, findings, cost, ai, sizing, intent, decisions, latest } = data;
  const decide = (decision) => api(`/reviews/${id}/decision`, { decision, note }).then(
    () => { setNote(""); setProblem(""); reload(); },
    (e) => (e.status === 401 ? onLoggedOut() : setProblem(e.message)),
  );
  return (
    <>
      <a href="#/">← All reviews</a>
      <h2>{r.repo} #{r.pr_number} <Badge value={r.status} /></h2>
      <p>
        Branch {r.branch}, commit <code>{r.commit_sha.slice(0, 7)}</code>.{" "}
        <a href={`https://github.com/${r.repo}/pull/${r.pr_number}`} target="_blank" rel="noreferrer">Open on GitHub</a>
      </p>

      {intent && (
        <section className="card">
          <h3>Intent check (AI agent)</h3>
          {intent.title && <p>PR title: <strong>{intent.title}</strong></p>}
          {intent.status === "ok" && intent.flags.length > 0 && (
            <>
              <p className="error">{intent.flags.length} change(s) not explained by the title and description:</p>
              <ul>{intent.flags.map((f, i) => <li key={i}><code>{f.address}</code> ({f.change}): {f.reason}</li>)}</ul>
            </>
          )}
          {intent.status === "ok" && !intent.flags.length && <p>The agent found every change explained.</p>}
          {intent.status === "no_changes" && <p>No planned resource is added, changed or removed.</p>}
          {(intent.status === "error" || intent.status === "skipped") && <p>Not checked.</p>}
          {intent.note && <p>{intent.note}</p>}
          {intent.changes.length > 0 && (
            <details>
              <summary>What this PR changes ({intent.changes.length})</summary>
              <ul>{intent.changes.map((c) => <li key={c.address}>{c.change}: <code>{c.address}</code></li>)}</ul>
            </details>
          )}
          {intent.steps.length > 0 && <ol>{intent.steps.map((s, n) => <li key={n}>{s}</li>)}</ol>}
        </section>
      )}

      <section className="card scroll">
        <h3>Findings ({findings.length})</h3>
        {findings.length > 0 && (
          <table>
            <thead><tr><th>Severity</th><th>Rule</th><th>Resource</th><th>File</th><th>Problem</th><th>Found by</th></tr></thead>
            <tbody>
              {findings.map((f, i) => (
                <tr key={i}>
                  <td><Badge value={f.severity} /></td><td>{f.rule_id}</td><td><code>{f.resource}</code></td>
                  <td><code>{f.file}{f.line ? `:${f.line}` : ""}</code></td><td>{f.message}</td><td>{f.source}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>

      {cost && (
        <section className="card">
          <h3>Cost</h3>
          {cost.status === "ok" ? (
            <>
              <p className="money">${cost.total.toFixed(2)} <small>per month{cost.limit != null && `, limit $${cost.limit}`}</small></p>
              <ul>{cost.top.map(([name, amount]) => <li key={name}><code>{name}</code> ${amount.toFixed(2)}</li>)}</ul>
            </>
          ) : <p>Not estimated: {cost.note}</p>}
        </section>
      )}

      {sizing?.items?.length > 0 && (
        <section className="card">
          <h3>Cost optimizer (AI agent)</h3>
          {sizing.items.map((item, i) => (
            <details key={i} open>
              <summary><code>{item.resource}</code> ({item.current}): <strong>{item.verdict}</strong></summary>
              <p>Based on: {item.basis}</p>
              {item.evidence && <p>Evidence: {item.evidence}</p>}
              {item.price ? <p>Price: {item.price}</p>
                : sizing.monthly_total != null && <p>Estimated monthly total for this code: ${sizing.monthly_total.toFixed(2)}</p>}
              {item.steps.length > 0 && <ol>{item.steps.map((s, n) => <li key={n}>{s}</li>)}</ol>}
            </details>
          ))}
          <p>Advice only. It does not change PASSED or BLOCKED.</p>
        </section>
      )}

      {ai?.items?.length > 0 && (
        <section className="card">
          <h3>Suggested fixes (AI)</h3>
          {ai.items.map((item, i) => (
            <details key={i}>
              <summary>
                <code>{item.resource}</code> <Badge value={item.verified ? "Verified" : "Not verified"} />
              </summary>
              <p>{item.explanation}</p>
              {item.steps?.length > 0 && <ol>{item.steps.map((s, n) => <li key={n}>{s}</li>)}</ol>}
              {!item.verified && item.reason && <p className="error">{item.reason}</p>}
              {item.fixed_code && <pre>{item.fixed_code}</pre>}
            </details>
          ))}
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
        <h1>Terraform Reviewer</h1>
        <span>{user} <button className="plain" onClick={() => api("/logout", {}).then(loggedOut)}>Log out</button></span>
      </header>
      {id ? <Detail key={id} id={id} onLoggedOut={loggedOut} /> : <History onLoggedOut={loggedOut} />}
    </main>
  );
}

createRoot(document.getElementById("root")).render(<App />);
