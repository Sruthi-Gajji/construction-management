import { useEffect, useState } from "react";

export function Permissions({ api, setMessage }) {
  const [data, setData] = useState(null);

  const load = () => api("/api/permissions").then(setData).catch((e) => setMessage(e.message));
  useEffect(() => { load(); }, []);

  async function toggle(role, key) {
    const current = data.roles[role];
    const permissions = current.includes(key) ? current.filter((p) => p !== key) : [...current, key];
    try {
      await api(`/api/permissions/${encodeURIComponent(role)}`, "PUT", { permissions });
      await load();
      setMessage("Permissions saved.");
    } catch (e) {
      setMessage(e.message);
    }
  }

  if (!data) return <div className="panel">Loading...</div>;
  const keys = Object.keys(data.permissions);

  return (
    <div className="panel">
      <p>Admin always has full access.</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Role</th>{keys.map((k) => <th key={k}>{data.permissions[k]}</th>)}</tr>
          </thead>
          <tbody>
            {Object.entries(data.roles).map(([role, allowed]) => (
              <tr key={role}>
                <td><strong>{role}</strong></td>
                {keys.map((k) => (
                  <td key={k}>
                    <input type="checkbox" style={{ width: "auto" }} aria-label={`${role}: ${data.permissions[k]}`}
                      checked={allowed.includes(k)} onChange={() => toggle(role, k)} />
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function Settings({ api, setMessage }) {
  const [data, setData] = useState(null);

  useEffect(() => {
    api("/api/settings").then(setData).catch((e) => setMessage(e.message));
  }, []);

  async function submit(e) {
    e.preventDefault();
    try {
      await api("/api/settings", "PUT", Object.fromEntries(new FormData(e.target)));
      setMessage("Settings saved.");
    } catch (err) {
      setMessage(err.message);
    }
  }

  if (!data) return <div className="panel">Loading...</div>;

  return (
    <div className="panel">
      <form className="user-form" onSubmit={submit}>
        <div className="form-field">
          <label>Company Name</label>
          <input name="company_name" defaultValue={data.company_name} maxLength={100} required />
        </div>
        <div className="form-field">
          <label>Login session (minutes)</label>
          <input name="session_minutes" type="number" min={5} max={720} defaultValue={data.session_minutes} required />
        </div>
        <button className="primary-btn">Save settings</button>
      </form>
    </div>
  );
}