import React, { useEffect, useState } from "react";
import { apiRequest, downloadCsvReport } from "../api";
import {
  AwardBadge,
  Banner,
  Card,
  DataTable,
  FormField,
  LoadingSkeleton,
  ProgressRing,
  SourceBadge,
  StatusBadge,
} from "../components";

const METRIC_UNIT_DEFAULT = {
  STEPS: "steps",
  SLEEP_HOURS: "hours",
  WATER_ML: "ml",
  WORKOUT_KCAL: "kcal",
  MEAL_BREAKFAST: "check-in",
  MEAL_LUNCH: "check-in",
  MEAL_DINNER: "check-in",
};

export function WellnessConfigPage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [goals, setGoals] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [challenges, setChallenges] = useState([]);
  const [goalForm, setGoalForm] = useState({
    scope: "COMPANY",
    target_department_id: "",
    target_employee_id: "",
    metric_type: "STEPS",
    title: "Daily Steps",
    target_value: "6000",
    unit: "steps",
    period: "DAILY",
    window_start: "",
    window_end: "",
  });
  const [chForm, setChForm] = useState({
    title: "",
    description: "",
    duration_days: "25",
    start_date: new Date().toISOString().slice(0, 10),
    end_date: new Date(Date.now() + 24 * 86400000).toISOString().slice(0, 10),
  });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const [gRes, dRes, eRes, cRes] = await Promise.all([
        apiRequest("/wellness/goals?include_all_company=true"),
        apiRequest("/departments"),
        apiRequest("/employees?page_size=100"),
        apiRequest("/challenges"),
      ]);
      setGoals(gRes.goals || []);
      setDepartments(dRes || []);
      setEmployees(eRes.items || []);
      setChallenges(cRes || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  async function createGoal(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/wellness/goals", {
        method: "POST",
        body: {
          scope: goalForm.scope,
          target_department_id: goalForm.scope === "DEPARTMENT" ? goalForm.target_department_id || null : null,
          target_employee_id: goalForm.scope === "INDIVIDUAL" ? goalForm.target_employee_id || null : null,
          metric_type: goalForm.metric_type,
          title: goalForm.title,
          target_value: Number(goalForm.target_value),
          unit: goalForm.unit,
          period: goalForm.period,
          window_start: goalForm.window_start ? `${goalForm.window_start}:00` : null,
          window_end: goalForm.window_end ? `${goalForm.window_end}:00` : null,
        },
      });
      setNotice("Wellness goal saved and active immediately for mobile & portal clients.");
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function quickUpdateGoalTarget(goal) {
    const nextVal = window.prompt(`New target value for "${goal.title}" (${goal.unit}):`, String(goal.target_value));
    if (!nextVal || Number.isNaN(Number(nextVal))) return;
    setError("");
    try {
      await apiRequest(`/wellness/goals/${goal.id}`, {
        method: "PATCH",
        body: { target_value: Number(nextVal) },
      });
      setNotice(`Updated "${goal.title}" target to ${nextVal} ${goal.unit}.`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function createChallenge(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/challenges", {
        method: "POST",
        body: {
          ...chForm,
          duration_days: Number(chForm.duration_days),
          tasks: [],
        },
      });
      setChForm((f) => ({ ...f, title: "", description: "" }));
      setNotice("Configurable challenge created.");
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

      <div className="grid-2">
        <Card title="Configure Dynamic Wellness Goal">
          <form onSubmit={createGoal}>
            <div className="grid-2">
              <FormField label="Scope">
                <select
                  className="select"
                  value={goalForm.scope}
                  onChange={(e) => setGoalForm({ ...goalForm, scope: e.target.value })}
                >
                  <option value="COMPANY">Company-Wide</option>
                  <option value="DEPARTMENT">Department-Specific</option>
                  <option value="INDIVIDUAL">Individual Employee</option>
                </select>
              </FormField>
              {goalForm.scope === "DEPARTMENT" ? (
                <FormField label="Target Department">
                  <select className="select" required value={goalForm.target_department_id} onChange={(e) => setGoalForm({ ...goalForm, target_department_id: e.target.value })}>
                    <option value="">Select department</option>
                    {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </FormField>
              ) : goalForm.scope === "INDIVIDUAL" ? (
                <FormField label="Target Employee">
                  <select className="select" required value={goalForm.target_employee_id} onChange={(e) => setGoalForm({ ...goalForm, target_employee_id: e.target.value })}>
                    <option value="">Select employee</option>
                    {employees.map((emp) => <option key={emp.id} value={emp.id}>{emp.full_name}</option>)}
                  </select>
                </FormField>
              ) : (
                <FormField label="Period">
                  <select className="select" value={goalForm.period} onChange={(e) => setGoalForm({ ...goalForm, period: e.target.value })}>
                    <option value="DAILY">DAILY</option>
                    <option value="WEEKLY">WEEKLY</option>
                  </select>
                </FormField>
              )}
            </div>

            <div className="grid-2">
              <FormField label="Metric Type">
                <select
                  className="select"
                  value={goalForm.metric_type}
                  onChange={(e) =>
                    setGoalForm({
                      ...goalForm,
                      metric_type: e.target.value,
                      unit: METRIC_UNIT_DEFAULT[e.target.value] || "units",
                    })
                  }
                >
                  {Object.keys(METRIC_UNIT_DEFAULT).map((m) => (
                    <option key={m} value={m}>{m}</option>
                  ))}
                </select>
              </FormField>
              <FormField label="Goal Title">
                <input className="input" required value={goalForm.title} onChange={(e) => setGoalForm({ ...goalForm, title: e.target.value })} />
              </FormField>
              <FormField label="Target Value">
                <input className="input" type="number" step="0.1" required value={goalForm.target_value} onChange={(e) => setGoalForm({ ...goalForm, target_value: e.target.value })} />
              </FormField>
              <FormField label="Unit">
                <input className="input" required value={goalForm.unit} onChange={(e) => setGoalForm({ ...goalForm, unit: e.target.value })} />
              </FormField>
              <FormField label="Meal Window Start (Optional)">
                <input className="input" type="time" value={goalForm.window_start} onChange={(e) => setGoalForm({ ...goalForm, window_start: e.target.value })} />
              </FormField>
              <FormField label="Meal Window End (Optional)">
                <input className="input" type="time" value={goalForm.window_end} onChange={(e) => setGoalForm({ ...goalForm, window_end: e.target.value })} />
              </FormField>
            </div>
            <button type="submit" className="btn btn-primary btn-sm">Save Goal Definition</button>
          </form>
        </Card>

        <Card title="Create Configurable Challenge">
          <form onSubmit={createChallenge}>
            <FormField label="Challenge Title">
              <input className="input" required placeholder="e.g., 25-Day Active Workplace Challenge" value={chForm.title} onChange={(e) => setChForm({ ...chForm, title: e.target.value })} />
            </FormField>
            <FormField label="Description">
              <textarea className="textarea" rows={2} value={chForm.description} onChange={(e) => setChForm({ ...chForm, description: e.target.value })} />
            </FormField>
            <div className="grid-3">
              <FormField label="Duration (Days)">
                <input className="input" type="number" min={1} required value={chForm.duration_days} onChange={(e) => setChForm({ ...chForm, duration_days: e.target.value })} />
              </FormField>
              <FormField label="Start Date">
                <input className="input" type="date" required value={chForm.start_date} onChange={(e) => setChForm({ ...chForm, start_date: e.target.value })} />
              </FormField>
              <FormField label="End Date">
                <input className="input" type="date" required value={chForm.end_date} onChange={(e) => setChForm({ ...chForm, end_date: e.target.value })} />
              </FormField>
            </div>
            <button type="submit" className="btn btn-primary btn-sm">Create Challenge</button>
          </form>
        </Card>
      </div>

      <Card title="Active Company / Department / Individual Goals">
        <DataTable
          rows={goals}
          columns={[
            { key: "title", label: "Title" },
            { key: "scope", label: "Scope", render: (r) => <span className="badge b-neutral">{r.scope}</span> },
            { key: "metric_type", label: "Metric", render: (r) => <span className="mono">{r.metric_type}</span> },
            { key: "target_value", label: "Target", render: (r) => <strong>{r.target_value} {r.unit}</strong> },
            { key: "period", label: "Period" },
            {
              key: "window",
              label: "Meal Window",
              render: (r) => (r.window_start && r.window_end ? <span className="mono">{r.window_start.slice(0, 5)} - {r.window_end.slice(0, 5)}</span> : "—"),
            },
            {
              key: "edit",
              label: "Action",
              render: (r) => <button type="button" className="btn btn-sm" onClick={() => quickUpdateGoalTarget(r)}>Edit Target</button>,
            },
          ]}
        />
      </Card>

      <Card title="Configured Challenges">
        <DataTable
          rows={challenges}
          columns={[
            { key: "title", label: "Challenge" },
            { key: "duration_days", label: "Duration", render: (r) => `${r.duration_days} days` },
            { key: "dates", label: "Dates", render: (r) => <span className="mono">{r.start_date} to {r.end_date}</span> },
            { key: "status", label: "Status", render: (r) => <StatusBadge status={r.status} /> },
          ]}
        />
      </Card>
    </>
  );
}

export function WellnessAnalyticsPage({ user }) {
  const isOrgViewer = user.role !== "EMPLOYEE";
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [myWellness, setMyWellness] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [challengeDetail, setChallengeDetail] = useState(null);
  const [entryForm, setEntryForm] = useState({ metric_type: "WATER_ML", value: "500", unit: "ml" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const today = new Date().toISOString().slice(0, 10);
      const reqs = [
        apiRequest(`/wellness/entries?target_date=${today}&page_size=20`),
        apiRequest("/challenges"),
      ];
      if (isOrgViewer) reqs.push(apiRequest(`/wellness/analytics?target_date=${today}`));
      const [wRes, chRes, aRes] = await Promise.all(reqs);
      setMyWellness(wRes);
      setAnalytics(aRes || null);
      if (chRes?.length) {
        const detail = await apiRequest(`/challenges/${chRes[0].id}`);
        setChallengeDetail(detail);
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

  async function logManual(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await apiRequest("/wellness/entries", {
        method: "POST",
        body: {
          metric_type: entryForm.metric_type,
          value: Number(entryForm.value),
          unit: entryForm.unit,
          data_source: "MANUAL",
        },
      });
      setNotice("Manual wellness entry recorded.");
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

      {analytics ? (
        <div className="kpi-grid">
          <Card>
            <div className="muted">Team / Company Average Score</div>
            <div className="kpi-val">{analytics.average_wellness_score}%</div>
            <div className="muted">{analytics.employee_count} active employees</div>
          </Card>
          <Card>
            <div className="muted">Auto-Measured Entries Today</div>
            <div className="kpi-val">
              {(analytics.source_breakdown?.AUTO_HEALTH_CONNECT || 0) + (analytics.source_breakdown?.AUTO_DEVICE_SENSOR || 0)}
            </div>
            <SourceBadge source="AUTO_HEALTH_CONNECT" />
          </Card>
          <Card>
            <div className="muted">Manual Entries Today</div>
            <div className="kpi-val">{analytics.source_breakdown?.MANUAL || 0}</div>
            <SourceBadge source="MANUAL" />
          </Card>
          <Card>
            <div className="muted">Challenge Participants</div>
            <div className="kpi-val">{challengeDetail?.participants_count ?? 0}</div>
            <div className="muted">{challengeDetail?.challenge?.title || "Active challenge"}</div>
          </Card>
        </div>
      ) : null}

      <div className="grid-2">
        <Card title="Log Manual Wellness Entry">
          <form onSubmit={logManual}>
            <div className="grid-3">
              <FormField label="Metric">
                <select
                  className="select"
                  value={entryForm.metric_type}
                  onChange={(e) => setEntryForm({ ...entryForm, metric_type: e.target.value, unit: METRIC_UNIT_DEFAULT[e.target.value] || "units" })}
                >
                  {Object.keys(METRIC_UNIT_DEFAULT).map((m) => <option key={m} value={m}>{m}</option>)}
                </select>
              </FormField>
              <FormField label="Value">
                <input className="input" type="number" step="0.1" required value={entryForm.value} onChange={(e) => setEntryForm({ ...entryForm, value: e.target.value })} />
              </FormField>
              <FormField label="Unit">
                <input className="input" required value={entryForm.unit} onChange={(e) => setEntryForm({ ...entryForm, unit: e.target.value })} />
              </FormField>
            </div>
            <button type="submit" className="btn btn-primary btn-sm">Log Manual Entry</button>
          </form>
        </Card>

        <Card title="My Wellness Score & Weekly Progress">
          <div style={{ display: "flex", alignItems: "center", gap: 16 }}>
            <ProgressRing pct={myWellness?.summary?.wellness_score ?? 0} size={64} />
            <div>
              <div style={{ fontWeight: 600 }}>Today Wellness Score: {myWellness?.summary?.wellness_score ?? 0}%</div>
              {(myWellness?.summary?.weekly_goals || []).map((wg) => (
                <div key={wg.goal_id} className="muted">
                  Weekly {wg.title}: {wg.logged_value} / {wg.target_value} {wg.unit} ({wg.completion_pct}%)
                </div>
              ))}
            </div>
          </div>
        </Card>
      </div>

      {analytics ? (
        <Card title="Team Wellness Scores">
          <DataTable
            keyField="employee_id"
            rows={analytics.team_scores || []}
            columns={[
              { key: "full_name", label: "Employee" },
              { key: "wellness_score", label: "Score", render: (r) => <strong>{r.wellness_score}%</strong> },
            ]}
          />
        </Card>
      ) : null}

      {challengeDetail ? (
        <Card title={`Challenge Leaderboard: ${challengeDetail.challenge.title}`}>
          <DataTable
            keyField="employee_id"
            rows={challengeDetail.ranking || []}
            columns={[
              { key: "rank", label: "Rank", render: (r) => `#${r.rank}` },
              { key: "full_name", label: "Participant" },
              { key: "total_points", label: "Points" },
              { key: "current_streak", label: "Streak (days)" },
              { key: "completion_pct", label: "Completion", render: (r) => `${r.completion_pct}%` },
            ]}
          />
        </Card>
      ) : null}

      <Card title="My Historical Wellness Logs (Source Attributed)">
        <DataTable
          rows={myWellness?.entries?.items || []}
          emptyTitle="No wellness entries logged yet"
          columns={[
            { key: "entry_date", label: "Date", render: (r) => <span className="mono">{r.entry_date}</span> },
            { key: "metric_type", label: "Metric" },
            { key: "value", label: "Value", render: (r) => <strong>{r.value} {r.unit}</strong> },
            { key: "data_source", label: "Source", render: (r) => <SourceBadge source={r.data_source} /> },
          ]}
        />
      </Card>
    </>
  );
}

export function AwardsPage({ user }) {
  const canConfig = user.role === "COMPANY_ADMIN" || user.role === "HR";
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [tiers, setTiers] = useState([]);
  const [rules, setRules] = useState([]);
  const [grantsData, setGrantsData] = useState(null);
  const [eligible, setEligible] = useState([]);
  const [employees, setEmployees] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [tierForm, setTierForm] = useState({ code: "", name: "", rank_order: "4", min_points_required: "500" });
  const [manualForm, setManualForm] = useState({ tier_id: "", target_scope: "INDIVIDUAL", employee_id: "", department_id: "", points_awarded: "25", reward_benefit_snapshot: "", reason: "" });

  async function load() {
    setLoading(true);
    setError("");
    try {
      const reqs = [
        apiRequest("/awards/tiers"),
        apiRequest("/awards/rules"),
        apiRequest("/awards/grants?page_size=50"),
      ];
      if (canConfig) {
        reqs.push(apiRequest("/awards/eligible"));
        reqs.push(apiRequest("/employees?page_size=100"));
        reqs.push(apiRequest("/departments"));
      }
      const [tRes, rRes, gRes, elRes, eRes, dRes] = await Promise.all(reqs);
      setTiers(tRes || []);
      setRules(rRes || []);
      setGrantsData(gRes);
      setEligible(elRes?.eligible || []);
      setEmployees(eRes?.items || []);
      setDepartments(dRes || []);
      if (!manualForm.tier_id && tRes?.length) {
        setManualForm((f) => ({ ...f, tier_id: tRes[0].id }));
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

  async function runEvaluation() {
    setError("");
    setNotice("");
    try {
      const res = await apiRequest("/awards/evaluate", { method: "POST" });
      setNotice(`Idempotent evaluation finished: ${res.newly_granted_count} new award(s) granted.`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  async function issueManual(e) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const res = await apiRequest("/awards/grants", {
        method: "POST",
        body: {
          tier_id: manualForm.tier_id,
          target_scope: manualForm.target_scope,
          employee_id: manualForm.target_scope === "INDIVIDUAL" ? manualForm.employee_id : null,
          department_id: manualForm.target_scope === "DEPARTMENT" ? manualForm.department_id : null,
          points_awarded: Number(manualForm.points_awarded),
          reward_benefit_snapshot: manualForm.reward_benefit_snapshot || null,
          reason: manualForm.reason,
        },
      });
      setManualForm((f) => ({ ...f, reason: "", reward_benefit_snapshot: "" }));
      setNotice(`Manual award granted to ${res.granted_count} employee(s).`);
      await load();
    } catch (err) {
      setError(err.message);
    }
  }

  if (loading) return <LoadingSkeleton rows={5} />;

  const empMap = Object.fromEntries(employees.map((e) => [e.id, e.full_name]));
  const tierMap = Object.fromEntries(tiers.map((t) => [t.id, t]));

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <div className="kpi-grid">
        <Card>
          <div className="muted">My Total Points</div>
          <div className="kpi-val">{grantsData?.my_points ?? 0}</div>
          <div className="muted">Current: {grantsData?.current_tier?.name || "None"}</div>
        </Card>
        <Card>
          <div className="muted">Next Tier Target</div>
          <div className="kpi-val">{grantsData?.next_tier?.name || "Max Reached"}</div>
          <div className="muted">{grantsData?.next_tier ? `${grantsData.next_tier.min_points_required} pts required` : "All tiers unlocked"}</div>
        </Card>
        <Card>
          <div className="muted">Configured Tiers</div>
          <div className="kpi-val">{tiers.length}</div>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap", marginTop: 4 }}>
            {tiers.map((t) => <AwardBadge key={t.id} code={t.code} name={t.name} />)}
          </div>
        </Card>
        <Card>
          <div className="muted">Issued Awards</div>
          <div className="kpi-val">{grantsData?.grants?.total ?? 0}</div>
          {canConfig ? (
            <button type="button" className="btn btn-primary btn-sm" style={{ marginTop: 6 }} onClick={runEvaluation}>
              Run Auto Evaluation
            </button>
          ) : null}
        </Card>
      </div>

      {canConfig ? (
        <div className="grid-2">
          <Card title="Issue Manual Award">
            <form onSubmit={issueManual}>
              <div className="grid-2">
                <FormField label="Tier">
                  <select className="select" value={manualForm.tier_id} onChange={(e) => setManualForm({ ...manualForm, tier_id: e.target.value })}>
                    {tiers.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
                  </select>
                </FormField>
                <FormField label="Scope">
                  <select className="select" value={manualForm.target_scope} onChange={(e) => setManualForm({ ...manualForm, target_scope: e.target.value })}>
                    <option value="INDIVIDUAL">Individual</option>
                    <option value="DEPARTMENT">Department</option>
                    <option value="COMPANY">Entire Company</option>
                  </select>
                </FormField>
              </div>
              {manualForm.target_scope === "INDIVIDUAL" ? (
                <FormField label="Employee">
                  <select className="select" required value={manualForm.employee_id} onChange={(e) => setManualForm({ ...manualForm, employee_id: e.target.value })}>
                    <option value="">Select employee</option>
                    {employees.map((emp) => <option key={emp.id} value={emp.id}>{emp.full_name}</option>)}
                  </select>
                </FormField>
              ) : manualForm.target_scope === "DEPARTMENT" ? (
                <FormField label="Department">
                  <select className="select" required value={manualForm.department_id} onChange={(e) => setManualForm({ ...manualForm, department_id: e.target.value })}>
                    <option value="">Select department</option>
                    {departments.map((d) => <option key={d.id} value={d.id}>{d.name}</option>)}
                  </select>
                </FormField>
              ) : null}
              <div className="grid-2">
                <FormField label="Points">
                  <input className="input" type="number" min={0} value={manualForm.points_awarded} onChange={(e) => setManualForm({ ...manualForm, points_awarded: e.target.value })} />
                </FormField>
                <FormField label="Optional Company Benefit">
                  <input className="input" placeholder="e.g., Wellness Gift Voucher" value={manualForm.reward_benefit_snapshot} onChange={(e) => setManualForm({ ...manualForm, reward_benefit_snapshot: e.target.value })} />
                </FormField>
              </div>
              <FormField label="Reason">
                <input className="input" required minLength={2} value={manualForm.reason} onChange={(e) => setManualForm({ ...manualForm, reason: e.target.value })} />
              </FormField>
              <button type="submit" className="btn btn-primary btn-sm">Grant Award</button>
            </form>
          </Card>

          <Card title="Create Custom Award Tier">
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await apiRequest("/awards/tiers", {
                    method: "POST",
                    body: {
                      code: tierForm.code,
                      name: tierForm.name,
                      rank_order: Number(tierForm.rank_order),
                      min_points_required: Number(tierForm.min_points_required),
                    },
                  });
                  setTierForm({ code: "", name: "", rank_order: "4", min_points_required: "500" });
                  setNotice("Custom tier added.");
                  load();
                } catch (err) {
                  setError(err.message);
                }
              }}
            >
              <div className="grid-2">
                <FormField label="Code">
                  <input className="input" required placeholder="PLATINUM" value={tierForm.code} onChange={(e) => setTierForm({ ...tierForm, code: e.target.value })} />
                </FormField>
                <FormField label="Display Name">
                  <input className="input" required placeholder="Platinum" value={tierForm.name} onChange={(e) => setTierForm({ ...tierForm, name: e.target.value })} />
                </FormField>
                <FormField label="Rank Order">
                  <input className="input" type="number" min={1} value={tierForm.rank_order} onChange={(e) => setTierForm({ ...tierForm, rank_order: e.target.value })} />
                </FormField>
                <FormField label="Min Points">
                  <input className="input" type="number" min={0} value={tierForm.min_points_required} onChange={(e) => setTierForm({ ...tierForm, min_points_required: e.target.value })} />
                </FormField>
              </div>
              <button type="submit" className="btn btn-primary btn-sm">Create Custom Tier</button>
            </form>
          </Card>
        </div>
      ) : null}

      <Card title="Award Qualification Rules">
        <DataTable
          rows={rules}
          columns={[
            { key: "name", label: "Rule" },
            { key: "tier_id", label: "Tier", render: (r) => <AwardBadge code={tierMap[r.tier_id]?.code} name={tierMap[r.tier_id]?.name} /> },
            { key: "trigger_source", label: "Trigger" },
            { key: "evaluation_period", label: "Period" },
            { key: "points_value", label: "Points" },
            { key: "reward_benefit_text", label: "Benefit" },
          ]}
        />
      </Card>

      {canConfig ? (
        <Card title="Currently Eligible Employees">
          <DataTable
            keyField="rule_id"
            rows={eligible}
            emptyTitle="No pending eligible employees right now"
            columns={[
              { key: "full_name", label: "Employee" },
              { key: "rule_name", label: "Rule" },
              { key: "evaluation_period_key", label: "Period Key", render: (r) => <span className="mono">{r.evaluation_period_key}</span> },
              { key: "already_granted", label: "Granted?", render: (r) => (r.already_granted ? <span className="badge b-success">Granted</span> : <span className="badge b-warn">Pending Eval</span>) },
            ]}
          />
        </Card>
      ) : null}

      <Card title="Award Distribution History">
        <DataTable
          rows={grantsData?.grants?.items || []}
          emptyTitle="No awards issued yet"
          columns={[
            { key: "employee_id", label: "Employee", render: (r) => empMap[r.employee_id] || r.employee_id },
            { key: "tier_id", label: "Tier", render: (r) => <AwardBadge code={tierMap[r.tier_id]?.code} name={tierMap[r.tier_id]?.name} /> },
            { key: "grant_mode", label: "Mode" },
            { key: "points_awarded", label: "Points" },
            { key: "reason", label: "Reason" },
            { key: "reward_benefit_snapshot", label: "Benefit" },
          ]}
        />
      </Card>
    </>
  );
}

export function ReportsNoticesPage({ user, onUnreadUpdated }) {
  const canPublish = user.role !== "EMPLOYEE";
  const isAdmin = user.role === "COMPANY_ADMIN";
  const [reportType, setReportType] = useState("attendance");
  const [reportRows, setReportRows] = useState([]);
  const [announcements, setAnnouncements] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [annForm, setAnnForm] = useState({ title: "", body: "" });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function load(selectedType = reportType) {
    setLoading(true);
    setError("");
    try {
      const reqs = [
        apiRequest(`/reports/${selectedType}?format=json`),
        apiRequest("/announcements"),
        apiRequest("/notifications?page_size=30"),
      ];
      if (isAdmin) reqs.push(apiRequest("/audit-logs?page_size=30"));
      const [rep, ann, notifs, aud] = await Promise.all(reqs);
      setReportRows(rep.items || []);
      setAnnouncements(ann || []);
      setNotifications(notifs.items || []);
      setAuditLogs(aud?.items || []);
      onUnreadUpdated?.((notifs.items || []).filter((n) => !n.is_read).length);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, [reportType]);

  if (loading) return <LoadingSkeleton rows={5} />;

  const repCols = reportRows.length
    ? Object.keys(reportRows[0]).map((k) => ({ key: k, label: k.replace(/_/g, " ").toUpperCase() }))
    : [{ key: "empty", label: "Report" }];

  return (
    <>
      <Banner type="error" message={error} onDismiss={() => setError("")} />
      <Banner type="success" message={notice} onDismiss={() => setNotice("")} />

      <Card
        title="Reports & Export"
        actions={
          <>
            <select className="select" style={{ width: "auto" }} value={reportType} onChange={(e) => setReportType(e.target.value)}>
              <option value="attendance">Attendance Report</option>
              <option value="leave">Leave Report</option>
              <option value="wellness">Wellness Report</option>
              <option value="awards">Awards Report</option>
            </select>
            {canPublish ? (
              <button
                type="button"
                className="btn btn-primary btn-sm"
                onClick={() => downloadCsvReport(reportType).catch((e) => setError(e.message))}
              >
                Export CSV
              </button>
            ) : null}
          </>
        }
      >
        <DataTable keyField="granted_at" rows={reportRows} columns={repCols} emptyTitle={`No ${reportType} records`} />
      </Card>

      <div className="grid-2">
        <Card title="Company Announcements">
          {canPublish ? (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                try {
                  await apiRequest("/announcements", { method: "POST", body: annForm });
                  setAnnForm({ title: "", body: "" });
                  setNotice("Announcement published.");
                  load();
                } catch (err) {
                  setError(err.message);
                }
              }}
              style={{ marginBottom: 14 }}
            >
              <FormField label="Announcement Title">
                <input className="input" required value={annForm.title} onChange={(e) => setAnnForm({ ...annForm, title: e.target.value })} />
              </FormField>
              <FormField label="Message">
                <textarea className="textarea" rows={2} required value={annForm.body} onChange={(e) => setAnnForm({ ...annForm, body: e.target.value })} />
              </FormField>
              <button type="submit" className="btn btn-primary btn-sm">Publish Announcement</button>
            </form>
          ) : null}
          {announcements.map((a) => (
            <div key={a.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
              <strong>{a.title}</strong>
              <div className="muted">{a.body}</div>
            </div>
          ))}
        </Card>

        <Card title="My Notifications">
          {notifications.length === 0 ? (
            <div className="muted">No notifications yet.</div>
          ) : (
            notifications.map((n) => (
              <div key={n.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)", display: "flex", justifyContent: "space-between", gap: 8 }}>
                <div>
                  <div style={{ fontWeight: n.is_read ? 400 : 600 }}>{n.title}</div>
                  <div className="muted">{n.body}</div>
                </div>
                {!n.is_read ? (
                  <button
                    type="button"
                    className="btn btn-sm"
                    onClick={async () => {
                      await apiRequest(`/notifications/${n.id}/read`, { method: "PATCH" });
                      load();
                    }}
                  >
                    Mark Read
                  </button>
                ) : (
                  <span className="badge b-neutral">Read</span>
                )}
              </div>
            ))
          )}
        </Card>
      </div>

      {isAdmin ? (
        <Card title="Company Audit Logs (Company Admin Only)">
          <DataTable
            rows={auditLogs}
            columns={[
              { key: "created_at", label: "Time", render: (r) => <span className="mono">{new Date(r.created_at).toLocaleString()}</span> },
              { key: "actor_role", label: "Role" },
              { key: "action", label: "Action", render: (r) => <span className="mono">{r.action}</span> },
              { key: "entity_type", label: "Entity" },
            ]}
          />
        </Card>
      ) : null}
    </>
  );
}
