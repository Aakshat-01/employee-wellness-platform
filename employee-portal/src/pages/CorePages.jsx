import React, { useEffect, useState } from "react";
import { apiRequest, loginUser } from "../api";
import {
  Banner,
  BrandLogo,
  Card,
  DataTable,
  FormField,
  LoadingSkeleton,
  Modal,
  ProgressRing,
  SourceBadge,
  StatusBadge,
} from "../components";

function formatMinutes(mins) {
  if (mins == null) return "—";
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return `${h}h ${String(m).padStart(2, "0")}m`;
}

export function LoginPage({ onSuccess }) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleSubmit(e) {
    e.preventDefault();
    setError("");
    setLoading(true);
    try {
      const sess = await loginUser(email.trim(), password);
      onSuccess(sess);
    } catch (err) {
      setError(err.message || "Sign-in failed");
    } finally {
      setLoading(false);
    }
  }

  return (
    <div style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", padding: 16 }}>
      <div className="card" style={{ width: "100%", maxWidth: 420, padding: 26 }}>
        <div style={{ display: "flex", alignItems: "center", gap: 12, marginBottom: 18 }}>
          <BrandLogo />
          <div>
            <h2 style={{ margin: 0, fontSize: 18 }}>Employee Wellness Portal</h2>
            <div className="muted">Sign in with your company account</div>
          </div>
        </div>
        <Banner type="error" message={error} onDismiss={() => setError("")} />
        <form onSubmit={handleSubmit} style={{ marginTop: error ? 12 : 0 }}>
          <FormField label="Work Email">
            <input
              className="input"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="name@company.com"
              disabled={loading}
            />
          </FormField>
          <FormField label="Password">
            <input
              className="input"
              type="password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter password"
              disabled={loading}
            />
          </FormField>
          <button type="submit" className="btn btn-primary" style={{ width: "100%", marginTop: 6 }} disabled={loading}>
            {loading ? "Signing in..." : "Sign In"}
          </button>
        </form>
      </div>
    </div>
  );
}

export function DashboardPage({ user, onNavigate }) {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [data, setData] = useState(null);
  const [busyAction, setBusyAction] = useState(false);

  async function load() {
    setLoading(true);
    setError("");
    try {
      const today = new Date().toISOString().slice(0, 10);
      const [summary, wellness, awards, announcements, att] = await Promise.all([
        apiRequest("/dashboard/summary"),
        apiRequest(`/wellness/entries?target_date=${today}`),
        apiRequest("/awards/grants?page=1&page_size=5"),
        apiRequest("/announcements"),
        apiRequest(`/attendance?date_from=${today}&date_to=${today}`),
      ]);
      setData({ summary, wellness, awards, announcements, todayRecord: att.items?.[0] || null });
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function handleAttendance(type) {
    setBusyAction(true);
    setError("");
    setNotice("");
    try {
      await apiRequest(`/attendance/${type}`, { method: "POST", body: {} });
      setNotice(type === "check-in" ? "Checked in successfully." : "Checked out and working hours saved.");
      await load();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusyAction(false);
    }
  }

  if (loading) return <LoadingSkeleton rows={5} />;

  const isEmployee = user.role === "EMPLOYEE";
  const todayRec = data?.todayRecord;
  const score = data?.wellness?.summary?.wellness_score ?? 0;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <div className="kpi-grid">
        {!isEmployee ? (
          <>
            <Card>
              <div className="muted">Active Employees</div>
              <div className="kpi-val">{data?.summary?.active_employees ?? 0}</div>
              <div className="muted">{data?.summary?.company_name}</div>
            </Card>
            <Card>
              <div className="muted">Present Today</div>
              <div className="kpi-val">{data?.summary?.present_today ?? 0}</div>
              <div className="muted">Checked in today</div>
            </Card>
            <Card>
              <div className="muted">Pending Leave / Perms</div>
              <div className="kpi-val">
                {(data?.summary?.pending_leave_requests ?? 0) + (data?.summary?.pending_permission_requests ?? 0)}
              </div>
              <div className="muted">Awaiting review</div>
            </Card>
          </>
        ) : (
          <>
            <Card>
              <div className="muted">Today Attendance</div>
              <div className="kpi-val">{todayRec?.check_out_at ? "Checked Out" : todayRec ? "Checked In" : "Not In"}</div>
              <div className="muted">{todayRec ? formatMinutes(todayRec.working_minutes) : "Tap Check In below"}</div>
            </Card>
            <Card>
              <div className="muted">Pending Requests</div>
              <div className="kpi-val">
                {(data?.summary?.pending_leave_requests ?? 0) + (data?.summary?.pending_permission_requests ?? 0)}
              </div>
              <div className="muted">My leave & permissions</div>
            </Card>
            <Card>
              <div className="muted">My Award Points</div>
              <div className="kpi-val">{data?.awards?.my_points ?? 0}</div>
              <div className="muted">{data?.awards?.current_tier?.name || "No tier yet"}</div>
            </Card>
          </>
        )}

        <Card>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
            <div>
              <div className="muted">My Wellness Score</div>
              <div className="kpi-val">{score}%</div>
              <div className="muted">Today goals</div>
            </div>
            <ProgressRing pct={score} size={56} />
          </div>
        </Card>
      </div>

      <div className="grid-2">
        <Card
          title="My Quick Attendance"
          actions={
            <button type="button" className="btn btn-sm" onClick={() => onNavigate("attendance")}>
              Full History
            </button>
          }
        >
          <div className="sec-text" style={{ marginBottom: 12 }}>
            Status: {todayRec ? <StatusBadge status={todayRec.status} /> : <StatusBadge status="NOT CHECKED IN" />}
            {todayRec?.check_in_at ? ` · In: ${new Date(todayRec.check_in_at).toLocaleTimeString()}` : ""}
            {todayRec?.check_out_at ? ` · Out: ${new Date(todayRec.check_out_at).toLocaleTimeString()}` : ""}
          </div>
          <div style={{ display: "flex", gap: 8 }}>
            <button
              type="button"
              className="btn btn-primary btn-sm"
              disabled={busyAction || Boolean(todayRec)}
              onClick={() => handleAttendance("check-in")}
            >
              Check In
            </button>
            <button
              type="button"
              className="btn btn-sm"
              disabled={busyAction || !todayRec || Boolean(todayRec?.check_out_at)}
              onClick={() => handleAttendance("check-out")}
            >
              Check Out
            </button>
          </div>
        </Card>

        <Card
          title="Company Announcements"
          actions={
            <button type="button" className="btn btn-sm" onClick={() => onNavigate("reports")}>
              View All
            </button>
          }
        >
          {data?.announcements?.length ? (
            data.announcements.slice(0, 3).map((a) => (
              <div key={a.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
                <div style={{ fontWeight: 600 }}>{a.title}</div>
                <div className="muted">{a.body}</div>
              </div>
            ))
          ) : (
            <div className="muted">No announcements yet.</div>
          )}
        </Card>
      </div>

      <Card title="My Daily Wellness Snapshot">
        <div className="grid-3">
          {(data?.wellness?.summary?.daily_goals || []).map((g) => (
            <div key={g.goal_id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: 12, display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
              <div>
                <div style={{ fontWeight: 600 }}>{g.title}</div>
                <div className="muted">
                  {g.logged_value} / {g.target_value} {g.unit}
                </div>
                <div style={{ marginTop: 4, display: "flex", gap: 4, flexWrap: "wrap" }}>
                  {g.sources?.length ? g.sources.map((src) => <SourceBadge key={src} source={src} />) : <span className="muted">Not logged</span>}
                </div>
              </div>
              <ProgressRing pct={g.completion_pct} size={44} />
            </div>
          ))}
        </div>
      </Card>
    </>
  );
}

export function EmployeesPage({ user }) {
  const canEdit = user.role === "COMPANY_ADMIN" || user.role === "HR";
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [designations, setDesignations] = useState([]);
  const [search, setSearch] = useState("");
  const [deptFilter, setDeptFilter] = useState("");
  const [showEmpModal, setShowEmpModal] = useState(false);
  const [editingEmp, setEditingEmp] = useState(null);
  const [empForm, setEmpForm] = useState({ email: "", full_name: "", password: "", role: "EMPLOYEE", employee_code: "", department_id: "", designation_id: "", manager_id: "" });
  const [deptForm, setDeptForm] = useState({ name: "", code: "" });
  const [desigTitle, setDesigTitle] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "100" });
      if (search.trim()) qs.set("search", search.trim());
      if (deptFilter) qs.set("department_id", deptFilter);
      const [empRes, deptRes, desigRes] = await Promise.all([
        apiRequest(`/employees?${qs.toString()}`),
        apiRequest("/departments"),
        apiRequest("/designations"),
      ]);
      setEmployees(empRes.items || []);
      setDepartments(deptRes || []);
      setDesignations(desigRes || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [deptFilter]);

  const deptMap = Object.fromEntries(departments.map((d) => [d.id, d.name]));
  const desigMap = Object.fromEntries(designations.map((d) => [d.id, d.title]));
  const mgrMap = Object.fromEntries(employees.map((e) => [e.id, e.full_name]));

  function openCreate() {
    setEditingEmp(null);
    setEmpForm({ email: "", full_name: "", password: "", role: "EMPLOYEE", employee_code: "", department_id: departments[0]?.id || "", designation_id: designations[0]?.id || "", manager_id: "" });
    setShowEmpModal(true);
  }

  function openEdit(emp) {
    setEditingEmp(emp);
    setEmpForm({
      email: emp.email,
      full_name: emp.full_name,
      password: "",
      role: emp.role,
      employee_code: emp.employee_code || "",
      department_id: emp.department_id || "",
      designation_id: emp.designation_id || "",
      manager_id: emp.manager_id || "",
    });
    setShowEmpModal(true);
  }

  async function saveEmployee(e) {
    e.preventDefault();
    setError("");
    try {
      const payload = {
        full_name: empForm.full_name,
        role: empForm.role,
        employee_code: empForm.employee_code || null,
        department_id: empForm.department_id || null,
        designation_id: empForm.designation_id || null,
        manager_id: empForm.manager_id || null,
      };
      if (editingEmp) {
        await apiRequest(`/employees/${editingEmp.id}`, { method: "PATCH", body: payload });
        setNotice("Employee updated.");
      } else {
        await apiRequest("/employees", { method: "POST", body: { ...payload, email: empForm.email, password: empForm.password } });
        setNotice("Employee created and leave balances initialized.");
      }
      setShowEmpModal(false);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function createDept(e) {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/departments", { method: "POST", body: deptForm });
      setDeptForm({ name: "", code: "" });
      setNotice("Department created.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function createDesig(e) {
    e.preventDefault();
    setError("");
    try {
      await apiRequest("/designations", { method: "POST", body: { title: desigTitle } });
      setDesigTitle("");
      setNotice("Designation created.");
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
        title={canEdit ? "Employee Directory" : "Team Directory (Direct Reports)"}
        actions={
          canEdit ? (
            <button type="button" className="btn btn-primary btn-sm" onClick={openCreate}>
              + Add Employee
            </button>
          ) : (
            <span className="badge b-neutral">Read-Only</span>
          )
        }
      >
        <div style={{ display: "flex", gap: 10, marginBottom: 14, flexWrap: "wrap" }}>
          <input className="input" style={{ maxWidth: 260 }} placeholder="Search name, email, code..." value={search} onChange={(e) => setSearch(e.target.value)} />
          <select className="select" style={{ maxWidth: 200 }} value={deptFilter} onChange={(e) => setDeptFilter(e.target.value)}>
            <option value="">All Departments</option>
            {departments.map((d) => (
              <option key={d.id} value={d.id}>{d.name}</option>
            ))}
          </select>
          <button type="button" className="btn btn-sm" onClick={load}>Apply Filter</button>
        </div>

        {loading ? (
          <LoadingSkeleton rows={4} />
        ) : (
          <DataTable
            rows={employees}
            columns={[
              { key: "full_name", label: "Name", render: (r) => <div><strong>{r.full_name}</strong><div className="muted">{r.email}</div></div> },
              { key: "employee_code", label: "Code", render: (r) => <span className="mono">{r.employee_code || "—"}</span> },
              { key: "department_id", label: "Department", render: (r) => deptMap[r.department_id] || "—" },
              { key: "designation_id", label: "Designation", render: (r) => desigMap[r.designation_id] || "—" },
              { key: "manager_id", label: "Manager", render: (r) => mgrMap[r.manager_id] || "—" },
              { key: "role", label: "Role", render: (r) => <span className="badge b-neutral">{r.role}</span> },
              ...(canEdit
                ? [{ key: "actions", label: "Action", render: (r) => <button type="button" className="btn btn-sm" onClick={() => openEdit(r)}>Edit</button> }]
                : []),
            ]}
          />
        )}
      </Card>

      {canEdit ? (
        <div className="grid-2">
          <Card title="Departments">
            <form onSubmit={createDept} style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
              <input className="input" style={{ flex: 2, minWidth: 140 }} required placeholder="Department Name" value={deptForm.name} onChange={(e) => setDeptForm({ ...deptForm, name: e.target.value })} />
              <input className="input" style={{ flex: 1, minWidth: 80 }} required placeholder="Code" value={deptForm.code} onChange={(e) => setDeptForm({ ...deptForm, code: e.target.value })} />
              <button type="submit" className="btn btn-primary btn-sm">Add</button>
            </form>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {departments.map((d) => <span key={d.id} className="badge b-neutral">{d.name} ({d.code})</span>)}
            </div>
          </Card>
          <Card title="Designations">
            <form onSubmit={createDesig} style={{ display: "flex", gap: 8, marginBottom: 12 }}>
              <input className="input" required placeholder="Designation Title" value={desigTitle} onChange={(e) => setDesigTitle(e.target.value)} />
              <button type="submit" className="btn btn-primary btn-sm">Add</button>
            </form>
            <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
              {designations.map((d) => <span key={d.id} className="badge b-neutral">{d.title}</span>)}
            </div>
          </Card>
        </div>
      ) : null}

      <Modal open={showEmpModal} title={editingEmp ? "Edit Employee" : "Create Employee"} onClose={() => setShowEmpModal(false)}>
        <form onSubmit={saveEmployee}>
          {!editingEmp ? (
            <>
              <FormField label="Work Email">
                <input className="input" type="email" required value={empForm.email} onChange={(e) => setEmpForm({ ...empForm, email: e.target.value })} />
              </FormField>
              <FormField label="Temporary Password">
                <input className="input" type="password" required minLength={8} value={empForm.password} onChange={(e) => setEmpForm({ ...empForm, password: e.target.value })} />
              </FormField>
            </>
          ) : null}
          <FormField label="Full Name">
            <input className="input" required value={empForm.full_name} onChange={(e) => setEmpForm({ ...empForm, full_name: e.target.value })} />
          </FormField>
          <div className="grid-2">
            <FormField label="Role">
              <select className="select" value={empForm.role} onChange={(e) => setEmpForm({ ...empForm, role: e.target.value })}>
                <option value="EMPLOYEE">EMPLOYEE</option>
                <option value="MANAGER">MANAGER</option>
                <option value="HR">HR</option>
                {user.role === "COMPANY_ADMIN" ? <option value="COMPANY_ADMIN">COMPANY_ADMIN</option> : null}
              </select>
            </FormField>
            <FormField label="Employee Code">
              <input className="input" value={empForm.employee_code} onChange={(e) => setEmpForm({ ...empForm, employee_code: e.target.value })} />
            </FormField>
            <FormField label="Department">
              <select className="select" value={empForm.department_id} onChange={(e) => setEmpForm({ ...empForm, department_id: e.target.value })}>
                <option value="">None</option>
                {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
              </select>
            </FormField>
            <FormField label="Designation">
              <select className="select" value={empForm.designation_id} onChange={(e) => setEmpForm({ ...empForm, designation_id: e.target.value })}>
                <option value="">None</option>
                {designations.map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}
              </select>
            </FormField>
          </div>
          <FormField label="Reporting Manager">
            <select className="select" value={empForm.manager_id} onChange={(e) => setEmpForm({ ...empForm, manager_id: e.target.value })}>
              <option value="">None</option>
              {employees.filter((e) => !editingEmp || e.id !== editingEmp.id).map((e) => <option key={e.id} value={e.id}>{e.full_name} ({e.role})</option>)}
            </select>
          </FormField>
          <button type="submit" className="btn btn-primary">Save Employee</button>
        </form>
      </Modal>
    </>
  );
}

export function AttendancePage({ user }) {
  const canSeeMissing = user.role !== "EMPLOYEE";
  const today = new Date().toISOString().slice(0, 10);
  const monthStart = `${today.slice(0, 7)}-01`;
  const [tab, setTab] = useState("records");
  const [dateFrom, setDateFrom] = useState(monthStart);
  const [dateTo, setDateTo] = useState(today);
  const [missingDate, setMissingDate] = useState(today);
  const [records, setRecords] = useState([]);
  const [missingRows, setMissingRows] = useState([]);
  const [empMap, setEmpMap] = useState({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [attRes, empRes] = await Promise.all([
        apiRequest(`/attendance?date_from=${dateFrom}&date_to=${dateTo}&page_size=100`),
        apiRequest("/employees?page_size=100"),
      ]);
      setRecords(attRes.items || []);
      setEmpMap(Object.fromEntries((empRes.items || []).map((e) => [e.id, e.full_name])));
      if (canSeeMissing) {
        const missRes = await apiRequest(`/attendance?missing_for_date=${missingDate}&page_size=100`);
        setMissingRows(missRes.items || []);
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [tab]);

  async function triggerClock(type) {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/attendance/${type}`, { method: "POST", body: {} });
      setNotice(type === "check-in" ? "Checked in for today." : "Checked out successfully.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  const totalMinutes = records.reduce((acc, r) => acc + (r.working_minutes || 0), 0);

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <Card
        title="Attendance Tracking & Monthly Summary"
        actions={
          <>
            <button type="button" className="btn btn-primary btn-sm" onClick={() => triggerClock("check-in")}>Check In</button>
            <button type="button" className="btn btn-sm" onClick={() => triggerClock("check-out")}>Check Out</button>
          </>
        }
      >
        <div style={{ display: "flex", gap: 8, marginBottom: 14, flexWrap: "wrap", alignItems: "center" }}>
          <button type="button" className={`btn btn-sm ${tab === "records" ? "btn-primary" : ""}`} onClick={() => setTab("records")}>
            Check-In / Check-Out Records
          </button>
          {canSeeMissing ? (
            <button type="button" className={`btn btn-sm ${tab === "missing" ? "btn-primary" : ""}`} onClick={() => setTab("missing")}>
              Missing Attendance ({missingRows.length})
            </button>
          ) : null}
          <span className="badge b-neutral">Total Worked (Range): {formatMinutes(totalMinutes)}</span>
        </div>

        {tab === "records" ? (
          <>
            <div style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}>
              <input className="input" style={{ maxWidth: 160 }} type="date" value={dateFrom} onChange={(e) => setDateFrom(e.target.value)} />
              <input className="input" style={{ maxWidth: 160 }} type="date" value={dateTo} onChange={(e) => setDateTo(e.target.value)} />
              <button type="button" className="btn btn-sm" onClick={load}>Filter</button>
            </div>
            {loading ? (
              <LoadingSkeleton rows={4} />
            ) : (
              <DataTable
                rows={records}
                columns={[
                  { key: "employee_id", label: "Employee", render: (r) => empMap[r.employee_id] || r.employee_id },
                  { key: "attendance_date", label: "Date", render: (r) => <span className="mono">{r.attendance_date}</span> },
                  { key: "check_in_at", label: "Check-In", render: (r) => <span className="mono">{new Date(r.check_in_at).toLocaleTimeString()}</span> },
                  { key: "check_out_at", label: "Check-Out", render: (r) => <span className="mono">{r.check_out_at ? new Date(r.check_out_at).toLocaleTimeString() : "Open"}</span> },
                  { key: "working_minutes", label: "Working Hours", render: (r) => formatMinutes(r.working_minutes) },
                  { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
                ]}
              />
            )}
          </>
        ) : (
          <>
            <div style={{ display: "flex", gap: 8, marginBottom: 12, alignItems: "center" }}>
              <input className="input" style={{ maxWidth: 170 }} type="date" value={missingDate} onChange={(e) => setMissingDate(e.target.value)} />
              <button type="button" className="btn btn-sm" onClick={load}>Check Date</button>
            </div>
            <DataTable
              keyField="employee_id"
              rows={missingRows}
              emptyTitle="Zero missing attendance for selected date"
              columns={[
                { key: "full_name", label: "Employee" },
                { key: "email", label: "Email" },
                { key: "date", label: "Date", render: (r) => <span className="mono">{r.date}</span> },
                { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
              ]}
            />
          </>
        )}
      </Card>
    </>
  );
}

export function LeavePermissionsPage({ user }) {
  const canApprove = user.role !== "EMPLOYEE";
  const canManagePolicy = user.role === "COMPANY_ADMIN" || user.role === "HR";
  const [subTab, setSubTab] = useState("apply");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [policies, setPolicies] = useState([]);
  const [balances, setBalances] = useState([]);
  const [leaves, setLeaves] = useState([]);
  const [perms, setPerms] = useState([]);
  const [holidays, setHolidays] = useState([]);
  const [empMap, setEmpMap] = useState({});
  const [leaveForm, setLeaveForm] = useState({ leave_type_id: "", start_date: "", end_date: "", reason: "" });
  const [permForm, setPermForm] = useState({ request_type: "LATE_ARRIVAL", request_date: "", start_time: "09:00", end_time: "10:00", reason: "" });
  const [policyForm, setPolicyForm] = useState({ code: "", name: "", annual_quota_days: "12" });
  const [holidayForm, setHolidayForm] = useState({ holiday_date: "", name: "" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [pol, bal, lr, pr, hol, emps] = await Promise.all([
        apiRequest("/leaves/policies"),
        apiRequest("/leaves/balances"),
        apiRequest("/leaves/requests?page_size=50"),
        apiRequest("/permissions/requests?page_size=50"),
        apiRequest("/holidays"),
        apiRequest("/employees?page_size=100"),
      ]);
      setPolicies(pol || []);
      setBalances(bal || []);
      setLeaves(lr.items || []);
      setPerms(pr.items || []);
      setHolidays(hol || []);
      setEmpMap(Object.fromEntries((emps.items || []).map((e) => [e.id, e.full_name])));
      if (!leaveForm.leave_type_id && pol?.length) {
        setLeaveForm((f) => ({ ...f, leave_type_id: pol[0].id }));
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

  async function submitLeave(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/leaves/requests", { method: "POST", body: leaveForm });
      setLeaveForm((f) => ({ ...f, start_date: "", end_date: "", reason: "" }));
      setNotice("Leave request submitted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function submitPerm(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/permissions/requests", {
        method: "POST",
        body: { ...permForm, start_time: `${permForm.start_time}:00`, end_time: `${permForm.end_time}:00` },
      });
      setPermForm((f) => ({ ...f, request_date: "", reason: "" }));
      setNotice("Permission request submitted.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function decide(kind, id, action) {
    setError("");
    setNotice("");
    try {
      await apiRequest(`/${kind}/requests/${id}/decision`, { method: "POST", body: { action } });
      setNotice(`Request ${action === "APPROVE" ? "approved" : "rejected"}.`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function cancelLeave(id) {
    setError("");
    try {
      await apiRequest(`/leaves/requests/${id}/cancel`, { method: "POST" });
      setNotice("Leave request cancelled.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <LoadingSkeleton rows={5} />;

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <button type="button" className={`btn btn-sm ${subTab === "apply" ? "btn-primary" : ""}`} onClick={() => setSubTab("apply")}>
          My Balances & Applications
        </button>
        {canApprove ? (
          <button type="button" className={`btn btn-sm ${subTab === "approvals" ? "btn-primary" : ""}`} onClick={() => setSubTab("approvals")}>
            Approvals Queue
          </button>
        ) : null}
        <button type="button" className={`btn btn-sm ${subTab === "policies" ? "btn-primary" : ""}`} onClick={() => setSubTab("policies")}>
          Leave Policies & Holidays
        </button>
      </div>

      {subTab === "apply" ? (
        <>
          <Card title="My Leave Balances">
            <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
              {balances.map((b) => (
                <div key={b.id} style={{ border: "1px solid var(--border)", borderRadius: 8, padding: "10px 14px", minWidth: 160 }}>
                  <div style={{ fontWeight: 600 }}>{b.leave_type_name}</div>
                  <div className="kpi-val" style={{ fontSize: 20 }}>{b.remaining_days}d left</div>
                  <div className="muted">{b.used_days} used / {b.allocated_days} total</div>
                </div>
              ))}
            </div>
          </Card>

          <div className="grid-2">
            <Card title="Apply for Leave">
              <form onSubmit={submitLeave}>
                <FormField label="Leave Type">
                  <select className="select" value={leaveForm.leave_type_id} onChange={(e) => setLeaveForm({ ...leaveForm, leave_type_id: e.target.value })}>
                    {policies.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
                  </select>
                </FormField>
                <div className="grid-2">
                  <FormField label="Start Date">
                    <input className="input" type="date" required value={leaveForm.start_date} onChange={(e) => setLeaveForm({ ...leaveForm, start_date: e.target.value })} />
                  </FormField>
                  <FormField label="End Date">
                    <input className="input" type="date" required value={leaveForm.end_date} onChange={(e) => setLeaveForm({ ...leaveForm, end_date: e.target.value })} />
                  </FormField>
                </div>
                <FormField label="Reason">
                  <input className="input" required minLength={2} value={leaveForm.reason} onChange={(e) => setLeaveForm({ ...leaveForm, reason: e.target.value })} />
                </FormField>
                <button type="submit" className="btn btn-primary btn-sm">Submit Leave</button>
              </form>
            </Card>

            <Card title="Apply for Permission">
              <form onSubmit={submitPerm}>
                <FormField label="Permission Type">
                  <select className="select" value={permForm.request_type} onChange={(e) => setPermForm({ ...permForm, request_type: e.target.value })}>
                    <option value="LATE_ARRIVAL">Late Arrival</option>
                    <option value="EARLY_DEPARTURE">Early Departure</option>
                    <option value="SHORT_ABSENCE">Short-Duration Absence</option>
                  </select>
                </FormField>
                <div className="grid-3">
                  <FormField label="Date">
                    <input className="input" type="date" required value={permForm.request_date} onChange={(e) => setPermForm({ ...permForm, request_date: e.target.value })} />
                  </FormField>
                  <FormField label="Start Time">
                    <input className="input" type="time" required value={permForm.start_time} onChange={(e) => setPermForm({ ...permForm, start_time: e.target.value })} />
                  </FormField>
                  <FormField label="End Time">
                    <input className="input" type="time" required value={permForm.end_time} onChange={(e) => setPermForm({ ...permForm, end_time: e.target.value })} />
                  </FormField>
                </div>
                <FormField label="Reason">
                  <input className="input" required minLength={2} value={permForm.reason} onChange={(e) => setPermForm({ ...permForm, reason: e.target.value })} />
                </FormField>
                <button type="submit" className="btn btn-primary btn-sm">Submit Permission</button>
              </form>
            </Card>
          </div>

          <Card title="My Leave & Permission Requests">
            <DataTable
              rows={leaves.filter((l) => l.employee_id === user.id)}
              emptyTitle="No leave requests submitted"
              columns={[
                { key: "start_date", label: "Dates", render: (r) => <span className="mono">{r.start_date} to {r.end_date}</span> },
                { key: "days_count", label: "Days" },
                { key: "reason", label: "Reason" },
                { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
                {
                  key: "cancel",
                  label: "Action",
                  render: (r) =>
                    r.status === "PENDING" || r.status === "APPROVED" ? (
                      <button type="button" className="btn btn-sm" onClick={() => cancelLeave(r.id)}>Cancel</button>
                    ) : "—",
                },
              ]}
            />
          </Card>
        </>
      ) : null}

      {subTab === "approvals" && canApprove ? (
        <div className="grid-2">
          <Card title="Leave Approval Queue">
            <DataTable
              rows={leaves}
              columns={[
                { key: "employee_id", label: "Employee", render: (r) => empMap[r.employee_id] || r.employee_id },
                { key: "dates", label: "Dates", render: (r) => <span className="mono">{r.start_date} - {r.end_date}</span> },
                { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
                {
                  key: "action",
                  label: "Decision",
                  render: (r) => {
                    if (r.status !== "PENDING") return <span className="muted">Processed</span>;
                    if (r.employee_id === user.id) return <span className="muted">Self-approval blocked</span>;
                    return (
                      <div style={{ display: "flex", gap: 6 }}>
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => decide("leaves", r.id, "APPROVE")}>Approve</button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => decide("leaves", r.id, "REJECT")}>Reject</button>
                      </div>
                    );
                  },
                },
              ]}
            />
          </Card>

          <Card title="Permission Approval Queue">
            <DataTable
              rows={perms}
              columns={[
                { key: "employee_id", label: "Employee", render: (r) => empMap[r.employee_id] || r.employee_id },
                { key: "request_type", label: "Type" },
                { key: "when", label: "Window", render: (r) => <span className="mono">{r.request_date} ({r.duration_minutes}m)</span> },
                { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
                {
                  key: "action",
                  label: "Decision",
                  render: (r) => {
                    if (r.status !== "PENDING") return <span className="muted">Processed</span>;
                    if (r.employee_id === user.id) return <span className="muted">Self-approval blocked</span>;
                    return (
                      <div style={{ display: "flex", gap: 6 }}>
                        <button type="button" className="btn btn-primary btn-sm" onClick={() => decide("permissions", r.id, "APPROVE")}>Approve</button>
                        <button type="button" className="btn btn-danger btn-sm" onClick={() => decide("permissions", r.id, "REJECT")}>Reject</button>
                      </div>
                    );
                  },
                },
              ]}
            />
          </Card>
        </div>
      ) : null}

      {subTab === "policies" ? (
        <div className="grid-2">
          <Card title="Company Leave Policies">
            {canManagePolicy ? (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await apiRequest("/leaves/policies", { method: "POST", body: policyForm });
                    setPolicyForm({ code: "", name: "", annual_quota_days: "12" });
                    setNotice("Leave policy added.");
                    load();
                  } catch (err) {
                    setError(err.message);
                  }
                }}
                style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}
              >
                <input className="input" style={{ maxWidth: 90 }} required placeholder="Code" value={policyForm.code} onChange={(e) => setPolicyForm({ ...policyForm, code: e.target.value })} />
                <input className="input" style={{ flex: 1 }} required placeholder="Policy Name" value={policyForm.name} onChange={(e) => setPolicyForm({ ...policyForm, name: e.target.value })} />
                <input className="input" style={{ maxWidth: 80 }} type="number" required placeholder="Days" value={policyForm.annual_quota_days} onChange={(e) => setPolicyForm({ ...policyForm, annual_quota_days: e.target.value })} />
                <button type="submit" className="btn btn-primary btn-sm">Add Policy</button>
              </form>
            ) : null}
            <DataTable
              rows={policies}
              columns={[
                { key: "code", label: "Code", render: (r) => <span className="mono">{r.code}</span> },
                { key: "name", label: "Name" },
                { key: "annual_quota_days", label: "Annual Quota" },
              ]}
            />
          </Card>

          <Card title="Holiday Calendar">
            {canManagePolicy ? (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  try {
                    await apiRequest("/holidays", { method: "POST", body: holidayForm });
                    setHolidayForm({ holiday_date: "", name: "" });
                    setNotice("Holiday added.");
                    load();
                  } catch (err) {
                    setError(err.message);
                  }
                }}
                style={{ display: "flex", gap: 8, marginBottom: 12, flexWrap: "wrap" }}
              >
                <input className="input" style={{ maxWidth: 150 }} type="date" required value={holidayForm.holiday_date} onChange={(e) => setHolidayForm({ ...holidayForm, holiday_date: e.target.value })} />
                <input className="input" style={{ flex: 1 }} required placeholder="Holiday Name" value={holidayForm.name} onChange={(e) => setHolidayForm({ ...holidayForm, name: e.target.value })} />
                <button type="submit" className="btn btn-primary btn-sm">Add Holiday</button>
              </form>
            ) : null}
            <DataTable
              rows={holidays}
              columns={[
                { key: "holiday_date", label: "Date", render: (r) => <span className="mono">{r.holiday_date}</span> },
                { key: "name", label: "Holiday" },
              ]}
            />
          </Card>
        </div>
      ) : null}
    </>
  );
}
