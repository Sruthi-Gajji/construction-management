import { useEffect, useState } from "react";
import "./App.css";
import { Permissions, Settings } from "./AdminExtras.jsx";

const roles = ["Admin", "CEO", "Operations Manager", "Finance Manager",
  "Procurement Manager", "HR Manager", "Project Manager", "Site Engineer",
  "Supervisor", "Planning Engineer", "Quality Engineer", "Safety Officer",
  "Storekeeper", "Worker"];
const statuses = ["Planning", "In Progress", "On Hold", "Completed"];
const menu = [
  ["Overview", "▦"], ["User Management", "♙"], ["Role Management", "♧"],
  ["Permission Management", "♢"], ["Location Management", "⌖"],
  ["Project Management", "▤"], ["Project Assignments", "⇄"],
  ["Audit Logs", "◷"], ["System Settings", "⚙"],
];
const choices = (list) => list.map((v) => [v, v]);

export default function App() {
  const [token, setToken] = useState(sessionStorage.getItem("token"));

  function saveToken(value) {
    if (value) sessionStorage.setItem("token", value);
    else sessionStorage.removeItem("token");
    setToken(value);
  }

  return token
    ? <Dashboard token={token} logout={() => saveToken(null)} />
    : <Login onLogin={saveToken} />;
}

function Login({ onLogin }) {
  const [message, setMessage] = useState("");

  async function submit(e) {
    e.preventDefault();
    try {
      const res = await fetch("/api/login", {
        method: "POST",
        body: new URLSearchParams(new FormData(e.target)),
      });
      const data = await res.json();
      if (!res.ok) return setMessage(data.detail || "Login failed");
      if (data.user.role !== "Admin") return setMessage("Admin access only");
      onLogin(data.access_token);
    } catch {
      setMessage("Unable to connect to the server");
    }
  }

  return (
    <div className="login-page">
      <div className="login-card">
        <div className="login-brand">
          <div className="brand-icon">C</div>
          <span>CONSTRUCT<span className="brand-highlight">360</span></span>
        </div>
        <div className="login-heading">
          <span className="eyebrow">ADMINISTRATION PORTAL</span>
          <h1>Welcome back</h1>
          <p>Sign in to manage your construction system.</p>
        </div>
        <form onSubmit={submit} className="login-form">
          <label>Email address</label>
          <input name="username" type="email" required />
          <label>Password</label>
          <input name="password" type="password" required />
          {message && <p className="error-message">{message}</p>}
          <button className="primary-btn login-btn">Sign in to Dashboard →</button>
        </form>
      </div>
    </div>
  );
}

function Dashboard({ token, logout }) {
  const [page, setPage] = useState("Overview");
  const [data, setData] = useState({ users: [], locations: [], projects: [], logs: [] });
  const [message, setMessage] = useState("");
  const [form, setForm] = useState(null);
  const [search, setSearch] = useState("");
  const { users, locations, projects, logs } = data;

  async function api(url, method = "GET", body) {
    const res = await fetch(url, {
      method,
      headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
      body: body && JSON.stringify(body),
    });
    if (res.status === 401 || res.status === 403) logout();
    const result = await res.json();
    if (!res.ok) throw new Error(typeof result.detail === "string" ? result.detail : "Please check the details");
    return result;
  }

  async function load() {
    try {
      const [users, locations, projects, logs] = await Promise.all(
        ["users", "locations", "projects", "audit-logs"].map((p) => api(`/api/${p}`))
      );
      setData({ users, locations, projects, logs });
    } catch (err) {
      setMessage(err.message);
    }
  }

  useEffect(() => { load(); }, []);

  async function save(url, method, body) {
    try {
      await api(url, method, body);
      await load();
      setMessage("Changes saved successfully.");
      return true;
    } catch (err) {
      setMessage(err.message);
      return false;
    }
  }

  function go(name) {
    setPage(name);
    setForm(null);
    setMessage("");
    setSearch("");
    load();
  }

  async function submitForm(e) {
    e.preventDefault();
    const body = Object.fromEntries(new FormData(e.target));
    // when editing, send only the fields that changed
    if (form.method === "PATCH") {
      for (const f of form.fields) {
        if (f.value !== undefined && String(f.value) === body[f.name]) delete body[f.name];
      }
      if (!Object.keys(body).length) return setForm(null);
    }
    if (body.project_manager_id === "") body.project_manager_id = null;
    if (await save(form.url, form.method, body)) setForm(null);
  }

  // ---------- forms ----------
  function userForm(u) {
    const fields = [
      { name: "name", label: "Full Name", value: u?.name },
      { name: "email", label: "Email", type: "email", value: u?.email },
    ];
    if (!u) fields.push(
      { name: "password", label: "Temporary Password", type: "password", minLength: 8 },
      { name: "role", label: "Role", options: choices(roles), value: "Worker" },
    );
    setForm({ title: u ? "Edit User" : "Create User", fields,
      url: u ? `/api/users/${u.id}` : "/api/users", method: u ? "PATCH" : "POST" });
  }

  function passwordForm(u) {
    setForm({ title: `Reset password for ${u.name}`, url: `/api/users/${u.id}/password`, method: "PATCH",
      fields: [{ name: "password", label: "New Password", type: "password", minLength: 8 }] });
  }

  function locationForm(l) {
    setForm({ title: l ? "Edit Location" : "Add Location",
      url: l ? `/api/locations/${l.id}` : "/api/locations", method: l ? "PATCH" : "POST",
      fields: [
        { name: "name", label: "Location Name", value: l?.name },
        { name: "city", label: "City", value: l?.city },
        { name: "state", label: "State", value: l?.state },
        { name: "address", label: "Address", value: l?.address, optional: true },
      ] });
  }

  function managerChoices(p) {
    const list = users.filter((u) => u.active && u.role === "Project Manager").map((u) => [u.id, u.name]);
    if (p?.project_manager_id && !list.some(([id]) => id === p.project_manager_id))
      list.push([p.project_manager_id, `${p.project_manager_name} (unavailable)`]);
    return [["", "Not assigned"], ...list];
  }

  function projectForm(p) {
    const places = locations.filter((l) => l.active || l.id === p?.location_id).map((l) => [l.id, l.name]);
    if (!places.length) return setMessage("Add an active location first.");
    setForm({ title: p ? "Edit Project" : "Create Project",
      url: p ? `/api/projects/${p.id}` : "/api/projects", method: p ? "PATCH" : "POST",
      fields: [
        { name: "name", label: "Project Name", value: p?.name },
        { name: "description", label: "Description", value: p?.description, optional: true },
        { name: "location_id", label: "Location", options: places, value: p?.location_id ?? places[0][0] },
        { name: "project_manager_id", label: "Project Manager", options: managerChoices(p), value: p?.project_manager_id ?? "" },
        { name: "estimated_budget", label: "Estimated Budget (₹)", type: "number", value: p?.estimated_budget ?? 0 },
        { name: "start_date", label: "Start Date", type: "date", value: p?.start_date },
        { name: "end_date", label: "End Date", type: "date", value: p?.end_date },
        { name: "status", label: "Status", options: choices(statuses), value: p?.status ?? "Planning" },
      ] });
  }

  // ---------- small helpers ----------
  const badge = (active) => (
    <span className={`status ${active ? "active" : "inactive"}`}>{active ? "Active" : "Inactive"}</span>
  );
  const button = (label, onClick) => (
    <button className="secondary-btn" onClick={onClick}>{label}</button>
  );
  const match = (...values) => values.join(" ").toLowerCase().includes(search.toLowerCase());
  const add = { "User Management": userForm, "Location Management": locationForm, "Project Management": projectForm }[page];

  return (
    <div className="app-layout">
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-icon">C</div>
          <div><h2>CONSTRUCT<span>360</span></h2><small>MANAGEMENT SYSTEM</small></div>
        </div>
        <div className="sidebar-label">MAIN MENU</div>
        <nav className="sidebar-nav">
          {menu.map(([name, icon]) => (
            <button key={name} className={`nav-item ${page === name ? "selected" : ""}`} onClick={() => go(name)}>
              <span className="nav-icon">{icon}</span>{name}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <button className="logout-btn" onClick={logout}>↪ Log out</button>
        </div>
      </aside>

      <main className="main-area">
        <header className="topbar">
          <div><span className="breadcrumb">Administration / </span><strong>{page}</strong></div>
        </header>

        <section className="page-content">
          <div className="page-heading">
            <div><span className="eyebrow">ADMINISTRATION</span><h1>{page}</h1></div>
            {add && <button className="primary-btn" onClick={() => add()}>+ Add</button>}
          </div>

          {message && <div className="notice">{message}</div>}

          {form && (
            <div className="panel form-panel">
              <h2>{form.title}</h2>
              <form key={form.url + form.title} className="user-form" onSubmit={submitForm}>
                {form.fields.map((f) => (
                  <div className="form-field" key={f.name}>
                    <label>{f.label}</label>
                    {f.options ? (
                      <select name={f.name} defaultValue={f.value}>
                        {f.options.map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                      </select>
                    ) : (
                      <input name={f.name} type={f.type || "text"} defaultValue={f.value}
                        minLength={f.minLength} min={f.type === "number" ? 0 : undefined}
                        step={f.type === "number" ? "any" : undefined}
                        autoComplete={f.type === "password" ? "new-password" : undefined}
                        required={!f.optional} />
                    )}
                  </div>
                ))}
                <button className="primary-btn">Save</button>
                <button type="button" className="secondary-btn" onClick={() => setForm(null)}>Cancel</button>
              </form>
            </div>
          )}

          {page === "Overview" && (
            <div className="stats-grid">
              <StatCard title="Total Users" value={users.length} />
              <StatCard title="Active Users" value={users.filter((u) => u.active).length} />
              <StatCard title="Locations" value={locations.length} />
              <StatCard title="Projects" value={projects.length} />
            </div>
          )}

          {add && (
            <div className="form-field">
              <input placeholder="Search..." value={search} onChange={(e) => setSearch(e.target.value)} />
            </div>
          )}

          {page === "User Management" && (
            <Table heads={["Name", "Email", "Role", "Status", "Actions"]}
              rows={users.filter((u) => match(u.name, u.email, u.role)).map((u) => [
                u.id, u.name, u.email,
                <select className="table-select" value={u.role}
                  onChange={(e) => save(`/api/users/${u.id}`, "PATCH", { role: e.target.value })}>
                  {roles.map((r) => <option key={r}>{r}</option>)}
                </select>,
                badge(u.active),
                <>
                  {button("Edit", () => userForm(u))}
                  {button("Reset password", () => passwordForm(u))}
                  {button(u.active ? "Deactivate" : "Activate",
                    () => save(`/api/users/${u.id}`, "PATCH", { active: !u.active }))}
                </>,
              ])} />
          )}

          {page === "Role Management" && (
            <Table heads={["Role", "Users"]}
              rows={roles.map((r) => [r, r, users.filter((u) => u.role === r).map((u) => u.name).join(", ") || "-"])} />
          )}

          {page === "Location Management" && (
            <Table heads={["Location", "City", "State", "Address", "Status", "Actions"]}
              rows={locations.filter((l) => match(l.name, l.city, l.state)).map((l) => [
                l.id, l.name, l.city, l.state, l.address || "-", badge(l.active),
                <>
                  {button("Edit", () => locationForm(l))}
                  {button(l.active ? "Deactivate" : "Activate", () => save(`/api/locations/${l.id}/status`, "PATCH"))}
                </>,
              ])} />
          )}

          {page === "Project Management" && (
            <Table heads={["Project", "Location", "Manager", "Budget", "Dates", "Progress Stage", "Record", "Actions"]}
              rows={projects.filter((p) => match(p.name, p.location_name, p.status)).map((p) => [
                p.id, p.name, p.location_name, p.project_manager_name || "-",
                `₹${p.estimated_budget.toLocaleString("en-IN")}`,
                `${p.start_date} to ${p.end_date}`, p.status, badge(p.active),
                <>
                  {button("Edit", () => projectForm(p))}
                  {button(p.active ? "Deactivate" : "Activate", () => save(`/api/projects/${p.id}/status`, "PATCH"))}
                </>,
              ])} />
          )}

          {page === "Project Assignments" && (
            <Table heads={["Project", "Location", "Project Manager"]}
              rows={projects.map((p) => [
                p.id, p.name, p.location_name,
                <select className="table-select" value={p.project_manager_id ?? ""}
                  onChange={(e) => save(`/api/projects/${p.id}`, "PATCH",
                    { project_manager_id: e.target.value ? Number(e.target.value) : null })}>
                  {managerChoices(p).map(([value, text]) => <option key={value} value={value}>{text}</option>)}
                </select>,
              ])} />
          )}

          {page === "Audit Logs" && (
            <Table heads={["Time", "User", "Action"]}
              rows={logs.map((l) => [l.id, new Date(l.time).toLocaleString("en-IN"), l.user, l.action])} />
          )}

          {page === "Permission Management" && <Permissions api={api} setMessage={setMessage} />}
{page === "System Settings" && <Settings api={api} setMessage={setMessage} />}
        </section>
      </main>
    </div>
  );
}

// The first item of each row is its key; the rest are the cells
function Table({ heads, rows }) {
  return (
    <div className="panel">
      <div className="table-wrap">
        <table>
          <thead><tr>{heads.map((h) => <th key={h}>{h}</th>)}</tr></thead>
          <tbody>
            {rows.map(([key, ...cells]) => (
              <tr key={key}>{cells.map((c, i) => <td key={i}>{c}</td>)}</tr>
            ))}
            {!rows.length && <tr><td colSpan={heads.length} className="empty-state">Nothing to show.</td></tr>}
          </tbody>
        </table>
      </div>
    </div>
  );
}

function StatCard({ title, value }) {
  return (
    <div className="stat-card">
      <div className="stat-top"><span>{title}</span></div>
      <h2>{value}</h2>
    </div>
  );
}