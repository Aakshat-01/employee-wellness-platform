import React, { useEffect, useState } from "react";
import { apiRequest, loginSuperAdmin } from "../api";
import { AdminShieldLogo, Banner, Card, DataTable, FormField, LoadingSkeleton, Modal, StatusBadge } from "../components";

const FEATURE_KEYS = ["attendance", "leave", "permissions", "wellness", "challenges", "awards", "health_connect"];

export function LoginPage({ onSuccess }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function submit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const sess = await loginSuperAdmin(email.trim(), password);
      onSuccess(sess);
    } catch (err) {
      setError(err.message || "Authentication failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div className="card" style={{ width: "100%", maxWidth: 430, padding: 26 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
          <AdminShieldLogo />
          <div>
            <h2 style={{ margin: 0, fontSize: 18, color: "var(--admin)" }}>Super Admin Portal</h2>
            <div className="muted">Platform Administration &middot; Isolated Plane</div>
          </div>
        </div>
        <Banner type="error" message={error} onDismiss={() => setError("")} />
        <form onSubmit={submit} style={{ marginTop: error ? 12 : 0 }}>
          <FormField label="Super Admin Email">
            <input className="input" type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="superadmin@platform.com" disabled={loading} />
          </FormField>
          <FormField label="Password">
            <input className="input" type="password" required value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Enter password" disabled={loading} />
          </FormField>
          <button type="submit" className="btn btn-admin" style={{ width: "100%" }} disabled={loading}>
            {loading ? "Authenticating..." : "Sign In to Platform"}
          </button>
        </form>
      </div>
    </div>
  );
}

export function PlatformDashboardPage({ onNavigate }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [stats, setStats] = useState(null);
  const [recentLogs, setRecentLogs] = useState([]);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [dash, logs] = await Promise.all([
        apiRequest("/platform/dashboard"),
        apiRequest("/platform/audit-logs?page=1&page_size=8"),
      ]);
      setStats(dash);
      setRecentLogs(logs.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) return <LoadingSkeleton rows={5} />;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <div className="kpi-grid">
        <Card>
          <div className="muted">Total Registered Companies</div>
          <div className="kpi-val">{stats?.total_companies ?? 0}</div>
          <div className="muted">Multi-tenant organizations</div>
        </Card>
        <Card>
          <div className="muted">Active Tenants</div>
          <div className="kpi-val">{stats?.active_companies ?? 0}</div>
          <div className="muted">Suspended: {stats?.suspended_companies ?? 0} &middot; Deactivated: {stats?.deactivated_companies ?? 0}</div>
        </Card>
        <Card>
          <div className="muted">Total Platform Employees</div>
          <div className="kpi-val">{stats?.total_employees ?? 0}</div>
          <div className="muted">Strictly tenant-isolated</div>
        </Card>
        <Card>
          <div className="muted">Plans Active</div>
          <div className="kpi-val">{stats?.plans_breakdown?.length ?? 0}</div>
          <button type="button" className="btn btn-admin btn-sm" style={{ marginTop: 4 }} onClick={() => onNavigate("onboarding")}>
            + Onboard Company
          </button>
        </Card>
      </div>

      <div className="grid-2">
        <Card title="Companies by Subscription Plan">
          <DataTable
            keyField="plan"
            rows={stats?.plans_breakdown || []}
            columns={[
              { key: "plan", label: "Plan" },
              { key: "companies", label: "Companies" },
            ]}
          />
        </Card>
        <Card
          title="Recent Platform Activity"
          actions={<button type="button" className="btn btn-sm" onClick={() => onNavigate("audit")}>All Audit Logs</button>}
        >
          <DataTable
            rows={recentLogs}
            columns={[
              { key: "created_at", label: "Time", render: (r) => <span className="mono">{new Date(r.created_at).toLocaleString()}</span> },
              { key: "action", label: "Action", render: (r) => <span className="mono">{r.action}</span> },
              { key: "entity_type", label: "Entity" },
            ]}
          />
        </Card>
      </div>
    </>
  );
}

export function CompaniesPage({ onNavigate }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [companies, setCompanies] = useState([]);
  const [plans, setPlans] = useState([]);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedCompany, setSelectedCompany] = useState(null);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "100" });
      if (search.trim()) qs.set("search", search.trim());
      if (statusFilter) qs.set("status", statusFilter);
      const [compRes, planRes] = await Promise.all([
        apiRequest(`/platform/companies?${qs.toString()}`),
        apiRequest("/platform/plans"),
      ]);
      setCompanies(compRes.items || []);
      setPlans(planRes || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [statusFilter]);

  const planMap = Object.fromEntries(plans.map((p) => [p.id, p.name]));

  async function updateCompany(id, body, msg) {
    setError("");
    setNotice("");
    try {
      const updated = await apiRequest(`/platform/companies/${id}`, { method: "PATCH", body });
      setNotice(msg || "Company updated.");
      if (selectedCompany?.id === id) setSelectedCompany(updated);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <Card
        title="Registered Companies (S-03 / S-05)"
        actions={<button type="button" className="btn btn-admin btn-sm" onClick={() => onNavigate("onboarding")}>+ Onboard Company</button>}
      >
        <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap" }}>
          <input className="input" style={{ maxWidth: 260 }} placeholder="Search company name or slug..." value={search} onChange={(e) => setSearch(e.target.value)} />
          <select className="select" style={{ maxWidth: 180 }} value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="">All Statuses</option>
            <option value="ACTIVE">ACTIVE</option>
            <option value="SUSPENDED">SUSPENDED</option>
            <option value="DEACTIVATED">DEACTIVATED</option>
          </select>
          <button type="button" className="btn btn-sm" onClick={load}>Search</button>
        </div>

        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <DataTable
            rows={companies}
            columns={[
              { key: "name", label: "Company", render: (r) => <div><strong>{r.name}</strong><div className="muted mono">{r.slug}</div></div> },
              { key: "plan_id", label: "Plan", render: (r) => planMap[r.plan_id] || "—" },
              { key: "employee_count", label: "Employees" },
              { key: "onboarded_at", label: "Onboarded", render: (r) => <span className="mono">{r.onboarded_at?.slice(0, 10)}</span> },
              { key: "support_status", label: "Support", render: (r) => <StatusBadge status={r.support_status} /> },
              { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
              {
                key: "actions",
                label: "Actions",
                render: (r) => (
                  <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                    <button type="button" className="btn btn-sm" onClick={() => setSelectedCompany(r)}>Details</button>
                    {r.status !== "ACTIVE" ? (
                      <button type="button" className="btn btn-admin btn-sm" onClick={() => updateCompany(r.id, { status: "ACTIVE" }, `${r.name} activated.`)}>Activate</button>
                    ) : (
                      <button type="button" className="btn btn-sm" onClick={() => updateCompany(r.id, { status: "SUSPENDED" }, `${r.name} suspended.`)}>Suspend</button>
                    )}
                    {r.status !== "DEACTIVATED" ? (
                      <button type="button" className="btn btn-danger btn-sm" onClick={() => updateCompany(r.id, { status: "DEACTIVATED" }, `${r.name} deactivated.`)}>Deactivate</button>
                    ) : null}
                  </div>
                ),
              },
            ]}
          />
        )}
      </Card>

      <Modal open={Boolean(selectedCompany)} title={selectedCompany ? `Company Details: ${selectedCompany.name}` : ""} onClose={() => setSelectedCompany(null)}>
        {selectedCompany ? (
          <>
            <div className="sec-text" style={{ marginBottom: 10 }}>
              Slug: <span className="mono">{selectedCompany.slug}</span> &middot; Employees: <strong>{selectedCompany.employee_count}</strong>
            </div>
            <div className="sec-text" style={{ marginBottom: 12 }}>
              Onboarding Invitation Token: <span className="mono">{selectedCompany.onboarding_token || "Seeded / Direct"}</span>
            </div>
            <div className="grid-2">
              <FormField label="Subscription Plan">
                <select
                  className="select"
                  value={selectedCompany.plan_id}
                  onChange={(e) => updateCompany(selectedCompany.id, { plan_id: e.target.value }, "Subscription plan updated.")}
                >
                  {plans.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                </select>
              </FormField>
              <FormField label="Support / Account Status">
                <select
                  className="select"
                  value={selectedCompany.support_status}
                  onChange={(e) => updateCompany(selectedCompany.id, { support_status: e.target.value }, "Support status updated.")}
                >
                  {["NORMAL", "ONBOARDING", "PRIORITY", "ESCALATED"].map((st) => <option key={st} value={st}>{st}</option>)}
                </select>
              </FormField>
            </div>
            <FormField label="Feature Access Toggles">
              <div style={{ display: "flex", gap: 12, flexWrap: "wrap", padding: "8px 0" }}>
                {FEATURE_KEYS.map((fk) => (
                  <label key={fk} style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                    <input
                      type="checkbox"
                      checked={Boolean(selectedCompany.feature_flags?.[fk])}
                      onChange={(e) => {
                        const nextFlags = { ...(selectedCompany.feature_flags || {}), [fk]: e.target.checked };
                        updateCompany(selectedCompany.id, { feature_flags: nextFlags }, `Feature '${fk}' updated.`);
                      }}
                    />
                    {fk}
                  </label>
                ))}
              </div>
            </FormField>
          </>
        ) : null}
      </Modal>
    </>
  );
}

export function OnboardingPage() {
  const [plans, setPlans] = useState([]);
  const [step, setStep] = useState(1);
  const [loading, setLoading] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");
  const [createdCompany, setCreatedCompany] = useState(null);
  const [form, setForm] = useState({
    name: "",
    slug: "",
    plan_id: "",
    timezone: "UTC",
    admin_full_name: "",
    admin_email: "",
    admin_password: "",
    annual_quota: "15",
    sick_quota: "10",
    feature_flags: { attendance: true, leave: true, permissions: true, wellness: true, challenges: true, awards: true, health_connect: true },
  });

  useEffect(() => {
    apiRequest("/platform/plans")
      .then((res) => {
        setPlans(res || []);
        if (res?.length) setForm((f) => ({ ...f, plan_id: res[0].id }));
      })
      .catch((e) => setError(e.message))
      .finally(() => setLoading(false));
  }, []);

  async function submitOnboarding(e) {
    e.preventDefault();
    setError("");
    setSubmitting(true);
    try {
      const res = await apiRequest("/platform/companies", {
        method: "POST",
        body: {
          name: form.name.trim(),
          slug: form.slug.trim().toLowerCase(),
          plan_id: form.plan_id,
          timezone: form.timezone,
          feature_flags: form.feature_flags,
          admin_email: form.admin_email.trim(),
          admin_full_name: form.admin_full_name.trim(),
          admin_password: form.admin_password,
          default_leave_types: [
            { code: "ANNUAL", name: "Annual Leave", annual_quota_days: form.annual_quota },
            { code: "SICK", name: "Sick Leave", annual_quota_days: form.sick_quota },
            { code: "CASUAL", name: "Casual Leave", annual_quota_days: "5.00" },
          ],
        },
      });
      setCreatedCompany(res);
    } catch (err) {
      setError(err.message);
    } finally {
      setSubmitting(false);
    }
  }

  if (loading) return <LoadingSkeleton rows={4} />;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      {createdCompany ? (
        <Banner
          type="success"
          message={`Company "${createdCompany.name}" onboarded! Invitation token: ${createdCompany.onboarding_token}`}
        />
      ) : null}

      <Card
        title="Company Onboarding Wizard (S-04)"
        actions={
          <div style={{ display: "flex", gap: 6 }}>
            {[1, 2, 3].map((n) => (
              <button key={n} type="button" className={`btn btn-sm ${step === n ? "btn-admin" : ""}`} onClick={() => setStep(n)}>
                Step {n}
              </button>
            ))}
          </div>
        }
      >
        <form onSubmit={submitOnboarding}>
          {step === 1 ? (
            <div className="grid-2">
              <FormField label="Company Name">
                <input
                  className="input"
                  required
                  value={form.name}
                  onChange={(e) => {
                    const name = e.target.value;
                    const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "");
                    setForm({ ...form, name, slug });
                  }}
                  placeholder="e.g., Horizon Care Pvt Ltd"
                />
              </FormField>
              <FormField label="Slug (lowercase + hyphens)">
                <input className="input mono" required pattern="^[a-z0-9-]+$" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} />
              </FormField>
              <FormField label="Subscription Plan">
                <select className="select" value={form.plan_id} onChange={(e) => setForm({ ...form, plan_id: e.target.value })}>
                  {plans.map((p) => <option key={p.id} value={p.id}>{p.name} (up to {p.max_employees} employees)</option>)}
                </select>
              </FormField>
              <FormField label="Company Timezone">
                <input className="input" value={form.timezone} onChange={(e) => setForm({ ...form, timezone: e.target.value })} />
              </FormField>
            </div>
          ) : null}

          {step === 2 ? (
            <div className="grid-3">
              <FormField label="Initial Company Admin Name">
                <input className="input" required value={form.admin_full_name} onChange={(e) => setForm({ ...form, admin_full_name: e.target.value })} />
              </FormField>
              <FormField label="Initial Company Admin Email">
                <input className="input" type="email" required value={form.admin_email} onChange={(e) => setForm({ ...form, admin_email: e.target.value })} />
              </FormField>
              <FormField label="Initial Admin Password (min 8 chars)">
                <input className="input" type="password" required minLength={8} value={form.admin_password} onChange={(e) => setForm({ ...form, admin_password: e.target.value })} />
              </FormField>
            </div>
          ) : null}

          {step === 3 ? (
            <>
              <div className="grid-2">
                <FormField label="Default Annual Leave Quota (days)">
                  <input className="input" type="number" min={1} value={form.annual_quota} onChange={(e) => setForm({ ...form, annual_quota: e.target.value })} />
                </FormField>
                <FormField label="Default Sick Leave Quota (days)">
                  <input className="input" type="number" min={1} value={form.sick_quota} onChange={(e) => setForm({ ...form, sick_quota: e.target.value })} />
                </FormField>
              </div>
              <FormField label="Enabled Platform Features">
                <div style={{ display: "flex", gap: 14, flexWrap: "wrap", padding: "6px 0" }}>
                  {FEATURE_KEYS.map((fk) => (
                    <label key={fk} style={{ display: "flex", alignItems: "center", gap: 6 }}>
                      <input
                        type="checkbox"
                        checked={Boolean(form.feature_flags[fk])}
                        onChange={(e) => setForm({ ...form, feature_flags: { ...form.feature_flags, [fk]: e.target.checked } })}
                      />
                      {fk}
                    </label>
                  ))}
                </div>
              </FormField>
            </>
          ) : null}

          <div style={{ display: "flex", gap: 8, marginTop: 12 }}>
            {step > 1 ? <button type="button" className="btn btn-sm" onClick={() => setStep(step - 1)}>Back</button> : null}
            {step < 3 ? (
              <button type="button" className="btn btn-admin btn-sm" onClick={() => setStep(step + 1)}>Next Step</button>
            ) : (
              <button type="submit" className="btn btn-admin btn-sm" disabled={submitting}>
                {submitting ? "Onboarding..." : "Complete Onboarding & Generate Invite"}
              </button>
            )}
          </div>
        </form>
      </Card>
    </>
  );
}

export function PlansFeaturesPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [plans, setPlans] = useState([]);
  const [companies, setCompanies] = useState([]);
  const [planForm, setPlanForm] = useState({ code: "", name: "", max_employees: "100" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [pRes, cRes] = await Promise.all([apiRequest("/platform/plans"), apiRequest("/platform/companies?page_size=100")]);
      setPlans(pRes || []);
      setCompanies(cRes.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) return <LoadingSkeleton rows={4} />;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <Card title="Subscription Plans (S-06)">
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await apiRequest("/platform/plans", {
                method: "POST",
                body: {
                  code: planForm.code.toUpperCase(),
                  name: planForm.name,
                  max_employees: Number(planForm.max_employees),
                  default_features: { attendance: true, leave: true, permissions: true, wellness: true, challenges: true, awards: true },
                },
              });
              setPlanForm({ code: "", name: "", max_employees: "100" });
              setNotice("Subscription plan created.");
              load();
            } catch (err) {
              setError(err.message);
            }
          }}
          style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap" }}
        >
          <input className="input" style={{ maxWidth: 140 }} required placeholder="Code (e.g. SCALE)" value={planForm.code} onChange={(e) => setPlanForm({ ...planForm, code: e.target.value })} />
          <input className="input" style={{ flex: 1, minWidth: 180 }} required placeholder="Plan Name" value={planForm.name} onChange={(e) => setPlanForm({ ...planForm, name: e.target.value })} />
          <input className="input" style={{ maxWidth: 130 }} type="number" min={1} required value={planForm.max_employees} onChange={(e) => setPlanForm({ ...planForm, max_employees: e.target.value })} />
          <button type="submit" className="btn btn-admin btn-sm">Add Plan</button>
        </form>

        <DataTable
          rows={plans}
          columns={[
            { key: "code", label: "Code", render: (r) => <span className="mono">{r.code}</span> },
            { key: "name", label: "Name" },
            { key: "max_employees", label: "Max Employees" },
            { key: "is_active", label: "Status", render: (r) => <StatusBadge status={r.is_active ? "ACTIVE" : "DEACTIVATED"} /> },
          ]}
        />
      </Card>

      <Card title="Per-Company Feature Management Matrix (S-07)">
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Company</th>
                {FEATURE_KEYS.map((fk) => <th key={fk}>{fk}</th>)}
              </tr>
            </thead>
            <tbody>
              {companies.map((c) => (
                <tr key={c.id}>
                  <td><strong>{c.name}</strong></td>
                  {FEATURE_KEYS.map((fk) => (
                    <td key={fk}>
                      <input
                        type="checkbox"
                        checked={Boolean(c.feature_flags?.[fk])}
                        onChange={async (e) => {
                          try {
                            const nextFlags = { ...(c.feature_flags || {}), [fk]: e.target.checked };
                            await apiRequest(`/platform/companies/${c.id}`, { method: "PATCH", body: { feature_flags: nextFlags } });
                            setNotice(`Updated '${fk}' for ${c.name}.`);
                            load();
                          } catch (err) {
                            setError(err.message);
                          }
                        }}
                      />
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}

export function GlobalTemplatesPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [wellnessTemplates, setWellnessTemplates] = useState([]);
  const [awardData, setAwardData] = useState({ tiers: [], rules: [] });
  const [goalForm, setGoalForm] = useState({ metric_type: "STEPS", title: "Global Steps Template", target_value: "6000", unit: "steps" });
  const [ruleForm, setRuleForm] = useState({ tier_id: "", name: "", trigger_source: "WELLNESS_GOAL", points_value: "20" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [wRes, aRes] = await Promise.all([
        apiRequest("/platform/templates/wellness"),
        apiRequest("/platform/templates/awards"),
      ]);
      setWellnessTemplates(wRes || []);
      setAwardData(aRes || { tiers: [], rules: [] });
      if (!ruleForm.tier_id && aRes?.tiers?.length) {
        setRuleForm((f) => ({ ...f, tier_id: aRes.tiers[0].id }));
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  if (loading) return <LoadingSkeleton rows={4} />;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <div className="grid-2">
        <Card title="Global Wellness Goal Templates (S-08)">
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await apiRequest("/platform/templates/wellness", {
                  method: "POST",
                  body: { ...goalForm, scope: "COMPANY", target_value: Number(goalForm.target_value), period: "DAILY" },
                });
                setNotice("Global wellness template created.");
                load();
              } catch (err) {
                setError(err.message);
              }
            }}
            style={{ marginBottom: 14 }}
          >
            <div className="grid-2">
              <FormField label="Metric">
                <select className="select" value={goalForm.metric_type} onChange={(e) => setGoalForm({ ...goalForm, metric_type: e.target.value })}>
                  {["STEPS", "SLEEP_HOURS", "WATER_ML", "WORKOUT_KCAL", "MEAL_BREAKFAST", "MEAL_LUNCH", "MEAL_DINNER"].map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </FormField>
              <FormField label="Title">
                <input className="input" required value={goalForm.title} onChange={(e) => setGoalForm({ ...goalForm, title: e.target.value })} />
              </FormField>
              <FormField label="Target">
                <input className="input" type="number" step="0.1" required value={goalForm.target_value} onChange={(e) => setGoalForm({ ...goalForm, target_value: e.target.value })} />
              </FormField>
              <FormField label="Unit">
                <input className="input" required value={goalForm.unit} onChange={(e) => setGoalForm({ ...goalForm, unit: e.target.value })} />
              </FormField>
            </div>
            <button type="submit" className="btn btn-admin btn-sm">Add Global Goal Template</button>
          </form>

          <DataTable
            rows={wellnessTemplates}
            emptyTitle="No global wellness templates yet"
            columns={[
              { key: "title", label: "Title" },
              { key: "metric_type", label: "Metric" },
              { key: "target_value", label: "Target", render: (r) => `${r.target_value} ${r.unit}` },
            ]}
          />
        </Card>

        <Card title="Global Award Templates (S-08)">
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap", marginBottom: 12 }}>
            {(awardData.tiers || []).map((t) => (
              <span key={t.id} className="badge b-info">{t.name} ({t.min_points_required} pts)</span>
            ))}
          </div>
          <form
            onSubmit={async (e) => {
              e.preventDefault();
              try {
                await apiRequest("/platform/templates/awards", {
                  method: "POST",
                  body: {
                    tier_id: ruleForm.tier_id,
                    name: ruleForm.name,
                    trigger_source: ruleForm.trigger_source,
                    evaluation_period: "DAILY",
                    points_value: Number(ruleForm.points_value),
                    threshold_config: { metric_type: "STEPS", min_ratio: 1.0 },
                  },
                });
                setRuleForm((f) => ({ ...f, name: "" }));
                setNotice("Global award rule template created.");
                load();
              } catch (err) {
                setError(err.message);
              }
            }}
            style={{ marginBottom: 14 }}
          >
            <div className="grid-2">
              <FormField label="Template Tier">
                <select className="select" value={ruleForm.tier_id} onChange={(e) => setRuleForm({ ...ruleForm, tier_id: e.target.value })}>
                  {(awardData.tiers || []).map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                </select>
              </FormField>
              <FormField label="Rule Template Name">
                <input className="input" required placeholder="e.g., Global 6k Steps Rule" value={ruleForm.name} onChange={(e) => setRuleForm({ ...ruleForm, name: e.target.value })} />
              </FormField>
            </div>
            <button type="submit" className="btn btn-admin btn-sm">Add Global Award Rule</button>
          </form>

          <DataTable
            rows={awardData.rules || []}
            emptyTitle="No global award rule templates yet"
            columns={[
              { key: "name", label: "Rule" },
              { key: "trigger_source", label: "Trigger" },
              { key: "points_value", label: "Points" },
            ]}
          />
        </Card>
      </div>
    </>
  );
}

export function PlatformAuditLogsPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [logs, setLogs] = useState([]);
  const [actionFilter, setActionFilter] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "50" });
      if (actionFilter.trim()) qs.set("action", actionFilter.trim());
      const res = await apiRequest(`/platform/audit-logs?${qs.toString()}`);
      setLogs(res.items || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Card title="Platform Audit Logs (S-09)">
        <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <input className="input" style={{ maxWidth: 260 }} placeholder="Exact action (e.g., COMPANY_ONBOARDED)" value={actionFilter} onChange={(e) => setActionFilter(e.target.value)} />
          <button type="button" className="btn btn-sm" onClick={load}>Filter</button>
        </div>
        {loading ? (
          <LoadingSkeleton rows={5} />
        ) : (
          <DataTable
            rows={logs}
            columns={[
              { key: "created_at", label: "Timestamp", render: (r) => <span className="mono">{new Date(r.created_at).toLocaleString()}</span> },
              { key: "actor_role", label: "Actor Role" },
              { key: "action", label: "Action", render: (r) => <span className="mono">{r.action}</span> },
              { key: "entity_type", label: "Entity" },
              { key: "details", label: "Details", render: (r) => <span className="mono muted">{JSON.stringify(r.details)}</span> },
            ]}
          />
        )}
      </Card>
    </>
  );
}
