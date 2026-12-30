import { useEffect, useState } from "react";
import "./App.css";
import AdminDashboard from "./pages/admin/AdminDashboard.jsx";



export default function App() {
  const [token, setToken] = useState(sessionStorage.getItem("token"));

  function saveToken(value) {
    if (value) sessionStorage.setItem("token", value);
    else sessionStorage.removeItem("token");
    setToken(value);
  }

  return token
    ? <AdminDashboard token={token} logout={() => saveToken(null)} />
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

