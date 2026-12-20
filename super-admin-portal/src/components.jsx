import React, { useState } from "react";

export function AdminShieldLogo() {
  return (
    <svg width="32" height="32" viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <rect width="40" height="40" rx="10" fill="#1E3A4C" />
      <path d="M20 9l10 4.2v7.3c0 6.1-4.3 10.6-10 12.5-5.7-1.9-10-6.4-10-12.5v-7.3L20 9z" stroke="#FFFFFF" strokeWidth="2.2" fill="none" />
      <path d="M16 20.5l2.7 2.7 5.5-5.7" stroke="#A7F3D0" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

export function Card({ title, actions, children }) {
  return (
    <div className="card">
      {(title || actions) && (
        <div className="card-header">
          {title ? <h3 className="card-title">{title}</h3> : <span />}
          {actions ? <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>{actions}</div> : null}
        </div>
      )}
      {children}
    </div>
  );
}

export function FormField({ label, helper, children }) {
  return (
    <div className="field">
      {label ? <label>{label}</label> : null}
      {children}
      {helper ? <span className="muted">{helper}</span> : null}
    </div>
  );
}

export function StatusBadge({ status }) {
  const s = String(status || "").toUpperCase();
  let cls = "b-neutral";
  if (["ACTIVE", "NORMAL"].includes(s)) cls = "b-success";
  else if (["SUSPENDED", "ONBOARDING", "PRIORITY"].includes(s)) cls = "b-warn";
  else if (["DEACTIVATED", "ESCALATED"].includes(s)) cls = "b-danger";
  return <span className={`badge ${cls}`}>{status}</span>;
}

export function Banner({ type = "info", message, onDismiss }) {
  if (!message) return null;
  const cls = type === "success" ? "banner-success" : type === "error" ? "banner-error" : "banner-info";
  return (
    <div className={`banner ${cls}`} role="alert">
      <span>{message}</span>
      {onDismiss ? (
        <button type="button" className="btn btn-sm" onClick={onDismiss}>
          Dismiss
        </button>
      ) : null}
    </div>
  );
}

export function LoadingSkeleton({ rows = 4 }) {
  return (
    <div className="card">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton" style={{ width: `${92 - (i % 3) * 16}%` }} />
      ))}
    </div>
  );
}

export function EmptyState({ title, description, action }) {
  return (
    <div className="empty-box">
      <div style={{ fontWeight: 600, marginBottom: 4 }}>{title}</div>
      {description ? <div className="muted" style={{ marginBottom: action ? 12 : 0 }}>{description}</div> : null}
      {action || null}
    </div>
  );
}

export function DataTable({ columns, rows, emptyTitle = "No records found", keyField = "id" }) {
  if (!rows || rows.length === 0) return <EmptyState title={emptyTitle} />;
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((c) => <th key={c.key}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r[keyField] || i}>
              {columns.map((c) => <td key={c.key}>{c.render ? c.render(r) : r[c.key] ?? "—"}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Modal({ open, title, onClose, children }) {
  if (!open) return null;
  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="card-header">
          <h3 className="card-title">{title}</h3>
          <button type="button" className="btn btn-sm" onClick={onClose}>Close</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function AdminShell({ user, navItems, activeTab, onSelectTab, onLogout, children }) {
  const [menuOpen, setMenuOpen] = useState(false);
  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand-lockup">
          <AdminShieldLogo />
          <div>
            <div className="brand-title">Super Admin</div>
            <div className="brand-sub">Isolated Platform Plane</div>
          </div>
        </div>
        <nav className="nav-list" aria-label="Super Admin Navigation">
          {navItems.map((item) => (
            <button
              key={item.id}
              type="button"
              className={`nav-btn ${activeTab === item.id ? "active" : ""}`}
              onClick={() => {
                onSelectTab(item.id);
                setMenuOpen(false);
              }}
            >
              {item.label}
            </button>
          ))}
        </nav>
      </aside>
      <div className="main-col">
        <header className="topbar">
          <div className="topbar-left">
            <button type="button" className="btn btn-sm mobile-menu-btn" onClick={() => setMenuOpen((v) => !v)}>
              Menu
            </button>
            <strong style={{ fontSize: 15 }}>
              {navItems.find((n) => n.id === activeTab)?.label || "Platform Dashboard"}
            </strong>
          </div>
          <div className="topbar-right">
            <span className="badge b-info">SUPER_ADMIN</span>
            <span className="sec-text" style={{ color: "#E2E8EA" }}>{user.full_name}</span>
            <button type="button" className="btn btn-sm" onClick={onLogout}>Logout</button>
          </div>
        </header>
        <main className="content-area">{children}</main>
      </div>
    </div>
  );
}
