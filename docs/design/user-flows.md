# User Flow Diagrams & UI State Matrix (§7.D)

**Phase**: Phase A — Mandatory Design Gate  
**Related Spec**: [design-spec.md](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/design-spec.md) | [prototype/index.html](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/prototype/index.html)

---

## 1. User Flow Diagrams (6 Mandatory Flows)

### Flow 1: Attendance (Check-In / Check-Out & Duplicate Prevention)
```mermaid
flowchart TD
  A["Employee opens Attendance (M-03 / E-01)"] --> B{"Checked in today?"}
  B -- "No" --> C["Show primary Check-In button"]
  C --> D["Tap Check-In -> POST /attendance/check-in"]
  D --> E{"DB unique constraint OK?"}
  E -- "Yes (201)" --> F["Record date, timestamp, status; show active shift timer"]
  E -- "Duplicate (409)" --> G["Show conflict banner; sync current record"]
  B -- "Yes, open shift" --> H["Check-In disabled; show active Check-Out button"]
  H --> I["Tap Check-Out -> POST /attendance/check-out"]
  I --> J["Compute working_minutes; lock today actions; trigger Award Engine"]
  B -- "Yes, checked out" --> K["Both buttons disabled; display Total Working Hours + History"]
```

### Flow 2: Leave Application, Cancellation & Approval
```mermaid
flowchart TD
  A["Employee opens Leave (M-04)"] --> B["Fetch balances & company leave policies"]
  B --> C["Submit Leave Form (type, start/end dates, reason)"]
  C --> D{"Valid dates & balance?"}
  D -- "No" --> E["Show inline validation error (overlap or insufficient balance)"]
  D -- "Yes" --> F["Create Pending request; notify reporting Manager & HR"]
  F --> G{"Employee cancels while Pending?"}
  G -- "Yes" --> H["Mark Cancelled; restore pending state"]
  G -- "No" --> I["Manager (direct report) or HR reviews in Portal (E-04)"]
  I --> J{"Approve or Reject?"}
  J -- "Approve" --> K["Update status=Approved, deduct leave_balances, write AuditLog, notify Employee"]
  J -- "Reject" --> L["Update status=Rejected with review_note, write AuditLog, notify Employee"]
```

### Flow 3: Permission Request (Late Arrival / Early Departure / Short Absence)
```mermaid
flowchart TD
  A["Employee opens Permissions (M-05)"] --> B["Select Type (Late Arrival / Early Departure / Short Absence)"]
  B --> C["Pick date, start/end time, reason -> Submit"]
  C --> D["Save Pending request + initial history entry; notify Manager & HR"]
  D --> E["Manager or HR reviews in Portal (E-04) (Self-approval blocked)"]
  E --> F{"Decision"}
  F -- "Approve" --> G["Status=Approved; append approval history (actor, role, timestamp, note); notify Employee"]
  F -- "Reject" --> H["Status=Rejected; append rejection note; notify Employee"]
```

### Flow 4: Dynamic Wellness Goal Configuration -> Mobile Sync
```mermaid
flowchart TD
  A["HR / Company Admin opens Wellness Config (E-05)"] --> B["Create/Edit Goal (Company / Dept / Individual) & Meal Windows"]
  B --> C["Save to PostgreSQL; log AuditLog"]
  C --> D["Mobile App fetches /wellness/goals on open/refresh (no app update)"]
  D --> E["Resolve precedence: Individual > Department > Company"]
  E --> F["Schedule local meal reminders & render progress rings on M-06"]
  F --> G{"Source available?"}
  G -- "Health Connect / Sensor" --> H["Sync with external_sync_id; tag Auto-Measured"]
  G -- "Unavailable / Manual" --> I["Employee logs via Manual Entry fallback; tag Manual Entry"]
  H --> J["Recalculate daily completion % & Wellness Score (0-100); trigger Award Engine"]
  I --> J
```

### Flow 5: Awards Configuration, Evaluation & Idempotent Distribution
```mermaid
flowchart TD
  A["HR / Admin configures Silver, Gold, Diamond or Custom Rule (E-07)"] --> B["Set trigger_source, threshold, evaluation_period, points, optional benefit"]
  B --> C{"Distribution Mode"}
  C -- "Automatic Event / Batch" --> D["Attendance/Wellness/Challenge event triggers Award Engine"]
  D --> E["Compute deterministic evaluation_period_key"]
  E --> F["INSERT award_grants ON CONFLICT DO NOTHING"]
  F -- "Inserted new row" --> G["Credit points ledger, update streak, notify Employee, render on M-09"]
  F -- "Conflict (Already granted)" --> H["No-op: prevent duplicate badge & double points"]
  C -- "Manual Grant" --> I["HR/Admin picks Individual/Dept/Company in E-07 -> Grant + AuditLog"]
```

### Flow 6: Super Admin Company Onboarding & Isolation
```mermaid
flowchart TD
  A["Super Admin signs into isolated Super Admin Portal (S-01)"] --> B{"JWT role=SUPER_ADMIN & company_id=NULL?"}
  B -- "No" --> C["Reject access (403); block tenant tokens"]
  B -- "Yes" --> D["Open Onboarding Wizard (S-04)"]
  D --> E["Step 1: Company details, slug, timezone, subscription plan"]
  E --> F["Step 2: Create initial Company Admin + onboarding invite link"]
  F --> G["Step 3: Seed default attendance, leave & wellness policies + feature flags"]
  G --> H["Persist Company (ACTIVE) + AuditLog; Company Admin signs into Employee Portal scoped to own company_id"]
```

---

## 2. Mandatory UI State Matrix (5 Required States per §7.D)

Every critical screen in `M-01..M-12`, `E-01..E-08`, and `S-01..S-09` implements all five states consistently:

| Screen / Module | Loading State | Empty State | Success State | Error State | Disabled State |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Login (`M-01`, `E-01`, `S-01`)** | Button inline spinner + locked inputs | N/A (clean form) | Redirect to role home + session stored | Red `#FEF2F2` alert banner (`Invalid credentials` or `Company suspended`) | Submit disabled while submitting or required fields blank |
| **Attendance (`M-03`, `E-03`)** | Skeleton KPI row + table/history shimmer rows | `"No attendance logs for this range"` + calendar hint | Green toast (`"Checked in at 09:02 AM"`) + live working-hours readout | Conflict banner (`409 Already checked in today`) + Retry button | Check-In disabled once checked in; both Check-In/Out disabled after Check-Out |
| **Leave & Permissions (`M-04`, `M-05`, `E-04`)** | Balance cards + approval queue skeleton rows | `"No pending requests"` / `"No leave history yet"` + Apply CTA | Toast confirmation + status chip updates (`Approved` / `Cancelled`) | Inline validation (`Overlap detected` / `Insufficient balance`) | Cancel disabled on past/processed leaves; Approve/Reject disabled on self-requests |
| **Wellness & Challenges (`M-06`, `M-08`, `E-05`, `E-06`)** | Progress ring & metric card skeletons | `"No active challenges yet"` / `"Not logged yet today"` + `+ Log` CTA | Updated ring %, `Auto-Measured` or `Manual Entry` pill, coin earned banner (`Gold Coin Earned!`) | Proof upload error (`File exceeds 5 MB` or `Use JPG/PNG/WEBP`) | Join button disabled once enrolled; past/locked challenge tasks disabled |
| **Awards (`M-09`, `E-07`)** | Badge grid & eligible table skeletons | `"Complete your first goal to earn Silver!"` + Goals link | Award badge card + points/streak increment + shareable card ready | Duplicate/ineligible notice (`Already awarded for this period`) | Auto-rule manual trigger disabled if rule is inactive |
| **Super Admin Companies & Audit (`S-03`, `S-04`, `S-09`)** | Table row skeletons + KPI placeholders | `"No companies match your filter"` + Clear Filters / Onboard CTA | Onboarding invite link modal + company status pill updated | Validation error (`Company slug already exists`) | Suspend action disabled when company is already `Suspended` |
