import React, { useState } from "react";

export function BrandLogo() {
  return (
    <svg width="32" height="32" viewBox="0 0 40 40" fill="none" aria-hidden="true">
      <rect width="40" height="40" rx="10" fill="#0F766E" />
      <path d="M11 21.5h5.2l2.6-6.5 4 11 2.4-4.5H29" stroke="#FFFFFF" strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="29" cy="13" r="2.5" fill="#A7F3D0" />
    </svg>
  );
}

export function Card({ title, actions, children, style }) {
  return (
    <div className="card" style={style}>
      {(title || actions) && (
        <div className="card-header">
          {title ? <h3 className="card-title">{title}</h3> : <span />}
          {actions ? <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>{actions}</div> : null}
        </div>
      )}
      {children}
    </div>
  );
}

export function FormField({ label, helper, error, children }) {
  return (
    <div className="field">
      {label ? <label>{label}</label> : null}
      {children}
      {helper ? <span className="muted">{helper}</span> : null}
      {error ? <span style={{ color: "var(--danger-text)", fontSize: "12px" }}>{error}</span> : null}
    </div>
  );
}

export function StatusBadge({ status }) {
  const s = String(status || "").toUpperCase();
  let cls = "b-neutral";
  if (["ACTIVE", "PRESENT", "APPROVED"].includes(s)) cls = "b-success";
  else if (["PENDING", "LATE", "HALF_DAY"].includes(s)) cls = "b-warn";
  else if (["REJECTED", "SUSPENDED", "DEACTIVATED", "ABSENT", "MISSING"].includes(s)) cls = "b-danger";
  return <span className={`badge ${cls}`}>{status}</span>;
}

export function SourceBadge({ source }) {
  const s = String(source || "");
  if (s.startsWith("AUTO")) {
    return (
      <span className="badge b-auto" title={s}>
        Auto-Measured ({s === "AUTO_HEALTH_CONNECT" ? "Health Connect" : "Sensor"})
      </span>
    );
  }
  return <span className="badge b-manual">Manual Entry</span>;
}

export function AwardBadge({ code, name }) {
  const c = String(code || name || "").toUpperCase();
  let cls = "b-silver";
  if (c.includes("GOLD")) cls = "b-gold";
  else if (c.includes("DIAMOND")) cls = "b-diamond";
  return <span className={`badge ${cls}`}>{name || code}</span>;
}

export function ProgressRing({ pct, size = 44 }) {
  const r = (size - 6) / 2;
  const circ = 2 * Math.PI * r;
  const clamped = Math.max(0, Math.min(100, Math.round(pct || 0)));
  const off = circ - (clamped / 100) * circ;
  return (
    <div className="ring-wrap" style={{ width: size, height: size }}>
      <svg width={size} height={size}>
        <circle cx={size / 2} cy={size / 2} r={r} stroke="#E2E8EA" strokeWidth="4" fill="none" />
        <circle
          cx={size / 2}
          cy={size / 2}
          r={r}
          stroke="#0F766E"
          strokeWidth="4"
          strokeDasharray={circ.toFixed(1)}
          strokeDashoffset={off.toFixed(1)}
          strokeLinecap="round"
          fill="none"
        />
      </svg>
      <div className="ring-label">{clamped}</div>
    </div>
  );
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

export function LoadingSkeleton({ rows = 3 }) {
  return (
    <div className="card">
      {Array.from({ length: rows }).map((_, i) => (
        <div key={i} className="skeleton" style={{ width: `${90 - (i % 3) * 15}%` }} />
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

export function DataTable({ columns, rows, emptyTitle = "No records found", emptyDescription, keyField = "id" }) {
  if (!rows || rows.length === 0) {
    return <EmptyState title={emptyTitle} description={emptyDescription} />;
  }
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            {columns.map((col) => (
              <th key={col.key}>{col.label}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, idx) => (
            <tr key={row[keyField] || idx}>
              {columns.map((col) => (
                <td key={col.key}>{col.render ? col.render(row) : row[col.key] ?? "—"}</td>
              ))}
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
          <button type="button" className="btn btn-sm" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function AppShell({ companyName, user, navItems, activeTab, onSelectTab, unreadCount, onLogout, children }) {
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="app-shell">
      <aside className={`sidebar ${menuOpen ? "open" : ""}`}>
        <div className="brand-lockup">
          <BrandLogo />
          <div>
            <div className="brand-title">{companyName || "Employee Portal"}</div>
            <div className="brand-sub">HR & Wellness Platform</div>
          </div>
        </div>
        <nav className="nav-list" aria-label="Primary Navigation">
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
              <span>{item.label}</span>
              {item.badge ? <span className="badge b-neutral">{item.badge}</span> : null}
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
              {navItems.find((n) => n.id === activeTab)?.label || "Dashboard"}
            </strong>
          </div>
          <div className="topbar-right">
            <button type="button" className="btn btn-sm" onClick={() => onSelectTab("reports")}>
              Inbox {unreadCount > 0 ? `(${unreadCount})` : ""}
            </button>
            <span className="badge b-neutral">{user.full_name}</span>
            <span className="badge b-auto">{user.role}</span>
            <button type="button" className="btn btn-sm" onClick={onLogout}>
              Logout
            </button>
          </div>
        </header>
        <main className="content-area">{children}</main>
      </div>
    </div>
  );
}
