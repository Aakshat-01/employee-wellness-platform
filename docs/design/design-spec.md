# UI/UX Design Specification: Multi-Company Employee Management & Wellness Platform

**Phase**: Phase A — Mandatory Design Gate (Brief §7, Constitution Principles I & IX)  
**Interactive Prototype**: [prototype/index.html](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/prototype/index.html)  
**Design Tokens**: [tokens.json](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/tokens.json)  
**User Flows & UI States**: [user-flows.md](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/user-flows.md)  
**Figma Status**: External Figma file creation is `BLOCKED-ON-OWNER` (`T006` — no Figma integration/credentials exist in this environment). All tokens, typography specs, grid measurements, component states, wireframes, and interactive flows below are specified completely so a designer can rebuild or import into Figma without guessing.

---

## 1. Unified Design System (Shared Across All 3 Applications)

### 1.1 Aesthetic & Visual Principles
- **Clean, Human-Crafted HR Product**: Crisp white surfaces (`#FFFFFF`) over a neutral cool-slate canvas (`#F6F8F9`) separated by `1px solid #DCE3E6` borders.
- **Strictly Prohibited**: No multi-stop AI neon gradients, no frosted-glass/backdrop-blur glassmorphism, no floating glow shadows.
- **Brand Differentiation**:
  - **Employee Mobile App & Employee React Portal** use **Deep Teal (`#0F766E`)** for primary actions, active progress rings, and selected tabs.
  - **Super Admin Portal** shares the exact typography, surface, border, and component library, using **Executive Slate (`#1E3A4C`)** for its top platform banner so platform admins never confuse tenant vs platform contexts.
- **Wellness Source Attribution Rule (Brief §3.D)**: Every wellness metric value and log row MUST display a source pill:
  - `Auto-Measured` (`#0369A1` on `#E0F2FE`, border `#7DD3FC`, pulse/watch icon) for Health Connect / device sensor records.
  - `Manual Entry` (`#475962` on `#F1F5F7`, border `#CBD5E1`, edit/pencil icon) for manual user logs.

### 1.2 Color Tokens, Typography & Spacing
Exact hex values and scale definitions live in [tokens.json](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/tokens.json):
- **Font Family**: `Plus Jakarta Sans` / `Inter` (UI), `JetBrains Mono` (employee codes, timestamps, audit IDs, invitation tokens).
- **Type Scale**: Display `28/36 (700)`, H1 `22/30 (700)`, H2 `18/26 (600)`, H3 `15/22 (600)`, Body `14/20 (400)`, Body-SM `13/18 (400)`, Caption `12/16 (500)`, Micro `11/14 (600)`.
- **Spacing Scale**: `4, 8, 12, 16, 20, 24, 32, 48` px (`4px` base grid).
- **Radii**: `6px` buttons/inputs/table cells, `10px` cards/dialogs, `12px` mobile bottom sheets, `9999px` badges/pills.

### 1.3 Core Component Specifications & Interaction States
Every component supports **Default**, **Hover** (`#F0F4F5` or `#115E59`), **Focus** (`2px solid #0F766E` outer ring with `2px` offset), **Active/Selected**, and **Disabled** (`opacity: 0.5`, `cursor: not-allowed`, muted border):
1. **Cards (`Card`)**: `16px–20px` padding, `10px` radius, `1px solid #DCE3E6`, `0 1px 2px rgba(17,28,33,0.04)` shadow. Header row (`H3` title + optional right action/pill), body, optional footer divider.
2. **Data Tables (`DataTable`)**: Sticky `#F0F4F5` header row (`12px` uppercase muted text, `600` weight), `48px` row height (`13px–14px` body), sortable column arrows, row hover `#F8FAFB`, pagination footer (`1–20 of N`, Prev/Next, page size selector). Collapses to stacked key-value cards on `<768px` mobile web.
3. **Forms (`FormField`)**: Top label (`13px`, `600`), `38px` input height (`6px` radius, `1px solid #BAC6CC`), inline helper text (`12px` `#6E8089`), inline error message (`12px` `#B91C1C` + `#B91C1C` border), disabled fill `#F0F4F5`.
4. **Progress Rings (`ProgressRing`)**: SVG circular track (`#E2E8EA` stroke, `#0F766E` active arc, `stroke-linecap: round`), sizes `40px` (compact metric card ring per Reference Page 9), `64px` (summary card), `108px` (dashboard hero). Centered integer percentage or score (`0–100`).
5. **Status & Award Badges**:
   - Attendance/Workflow Status: `Present / Approved / Active` (`#15803D` on `#ECFDF3`), `Pending / Late` (`#B45309` on `#FEF3C7`), `Rejected / Suspended / Absent` (`#B91C1C` on `#FEF2F2`), `Cancelled / Draft` (`#475962` on `#F1F5F7`).
   - Award Coins/Tiers: SVG coin badges in [assets/](file:///e:/Assignments/Employee-Wellness-Platform/docs/design/assets/) (`silver-coin.svg`, `gold-coin.svg`, `diamond-coin.svg`).
6. **Charts**: Clean horizontal progress bars, 7-day vertical bar charts (steps/attendance hours), and stacked team participation bars using flat solid fills (`#0F766E`, `#1E3A4C`, `#0369A1`, `#D97706`) with crisp axis labels and hover tooltips.

---

## 2. Responsive Layout Specifications

| Target | Breakpoint | Navigation Pattern | Grid & Table Behavior |
| :--- | :--- | :--- | :--- |
| **Desktop Web** | `>= 1280px` | Fixed `240px` left sidebar + `64px` top utility bar (`Company` chip, notifications bell, user avatar) | 12-column grid (`24px` gutters); full multi-column tables + side-by-side detail drawers |
| **Tablet Web** | `768px – 1279px` | Collapsible `72px` icon rail (expandable drawer) + `60px` top bar | 8-column grid (`16px` gutters); 2-column KPI cards; horizontally scrollable compact tables |
| **Mobile Web** | `< 768px` | Top bar (`56px`) with hamburger menu drawer + sticky bottom primary action where appropriate | Single-column stack (`16px` gutters); tables render as stacked summary cards |
| **Flutter Mobile App** | `360px – 430px` | 5-item bottom navigation bar (`Home`, `Attendance`, `Wellness`, `Awards`, `Profile`) matching Reference Page 9 density | Single-column `16px` horizontal padding; `48px` minimum tap targets; bottom sheets for quick logging |

---

## 3. Complete 29-Screen Inventory (Mapped to Brief §7.A–§7.C)

### 3.1 Employee Mobile App — 12 Screens (§7.A)

| ID | Screen Name | Brief Ref | Key Content & Reference UI Alignment |
| :--- | :--- | :--- | :--- |
| **M-01** | Mobile Login | §7.A | Brand mark, Email & Password inputs, show/hide toggle, inline error banner (`401` / suspended company), forgot-password info notice |
| **M-02** | Home Dashboard | §3.F, §7.A, Page 9 | Date header (`Go to Today`), 5-day date strip, **Quick Attendance Check-In/Out Card** (status + timer), **Daily Wellness Score Ring** (`0–100`), active challenge banner (`#rank of N`), leave balance mini-pills, latest announcements |
| **M-03** | Attendance | §3.A, §7.A | Today's Check-In / Check-Out primary action (disabled/locked state once checked out to prevent duplicates), live working-hours counter, daily status badge, filterable monthly history list |
| **M-04** | Leave Management | §3.B, §7.A | Leave balances by type (`Annual`, `Sick`, `Casual`), expandable company policy summary, Apply Leave bottom sheet/form (leave type, `start_date` picker, `end_date` picker with validation, reason), request tracker (`Pending`/`Approved`/`Rejected`/`Cancelled`), Cancel button on eligible requests |
| **M-05** | Permission Requests | §3.C, §7.A | Apply Permission form (`Late Arrival`, `Early Departure`, `Short Absence`, date, start/end time, reason), request list with full approval history timeline (actor, role, timestamp, note) |
| **M-06** | Wellness Tracking | §3.D, §7.A, Page 9 | **Directly mirrors Reference Page 9**: Hero summary card (`Daily Water Intake`, progress ring), active challenge pill, vertical list of server-configured goal cards (`Eat Breakfast/Lunch/Dinner on time` with configured windows `04:00–10:30` / `12:00–14:00` / `18:00–21:00`, `Water Goal`, `Daily Steps`, `Daily Sleep`, `Workout`) each showing `Auto-Measured` or `Manual Entry` pill + circular progress ring + `+ Log` sheet, plus Weekly/Monthly historical trend chart |
| **M-07** | Wellness Goals | §3.D, §4, §7.A | Assigned Daily & Weekly goals grouped by precedence (`Individual`, `Department`, `Company`), target vs actual bars, active meal-reminder windows fetched from API (never hardcoded) |
| **M-08** | Challenges Hub & Detail | §3.D, §7.A, Pages 9–10 | **Directly mirrors Reference Pages 9–10**: Challenge header card (`date range`, `N joined`, `days left`, `overall completion %`), 3 sub-tabs: **`Ranking`** (Top-3 podium with #1 crown + ranked standings list), **`Progress`** (metric cards with streak/point badges, today progress bar, remaining text), **`Goals`** (horizontal Day 1..N selector strip + Day tasks + proof submission modals for Day 4 photo upload, Day 6 plank mins, Day 13 fasting hours, Day 14 appreciation tag) |
| **M-09** | Awards & Achievements | §3.E, §7.A | Current Tier & Next-Tier progress bar, total points & streak counter, Silver/Gold/Diamond/Custom earned badge grid, distribution history list (with optional company-defined reward text), Shareable Achievement Card preview + Share/Export action |
| **M-10** | Employee Profile | §3.F, §7.A | Avatar/initials, Employee Code, Department, Designation, Reporting Manager card, Company info, Leave Balance overview, Holiday Calendar list |
| **M-11** | Notifications | §3.B, §3.E, §7.A | Categorized inbox (`Leave`, `Permission`, `Wellness`, `Award`, `Announcement`) with unread dot, mark-read action, deep-link tap target |
| **M-12** | Settings | §3.D, §3.F, §7.A | Local Meal Reminder toggles (linked to server windows), Android Health Connect sync toggle + connection status (`Connected` / `Unavailable — Manual Fallback Active`), account details, Secure Logout |

### 3.2 Employee React Portal — 8 Modules/Screens (§7.B)

| ID | Screen Name | Brief Ref | Role Visibility & Layout |
| :--- | :--- | :--- | :--- |
| **E-01** | Portal Login & Dashboard | §4, §7.B | Role-gated KPI row: `Employee` sees own attendance/leave/wellness summary only; `Manager` sees team summaries + pending direct-report approvals; `HR`/`Company Admin` see company-wide KPIs, missing attendance watchlist, and announcements |
| **E-02** | Employee & Team Management | §4, §7.B | Hidden from `Employee`. Searchable/filterable Employee DataTable; `+ Add/Edit Employee` (Dept, Designation, Reporting Manager, Role) enabled for `Company Admin` & `HR`, hidden/disabled for `Manager` (read-only direct-report team view) |
| **E-03** | Attendance Management | §4, §7.B | `Employee` sees own check-in/out & history only; `Manager` sees direct-report team attendance; `HR`/`Company Admin` see all company records, **Missing Attendance** tab, and monthly grid |
| **E-04** | Leave & Permissions Approvals | §4, §7.B | `Employee` sees own applications & balances only (no approval queue). `Manager` approves/rejects direct reports only (self-approval disabled); `HR`/`Company Admin` manage full company approval queue, balances & policies |
| **E-05** | Wellness Goal Configuration | §4, §7.B | Visible to `Company Admin` & `HR` only. Dynamic Goal form: **Scope** (`Company` / `Department` / `Individual` + target), **Steps**, **Sleep (hrs)**, **Water (ml)**, **Workout (kcal)**, **Breakfast / Lunch / Dinner time windows**, and **Challenge Duration (days)**, plus day-by-day Challenge Builder |
| **E-06** | Wellness Analytics | §4, §7.B | `Employee` sees own progress & challenge leaderboard; `Manager` sees team analytics; `HR`/`Company Admin` see company participation, `Auto-Measured` vs `Manual Entry` breakdown, and department comparisons |
| **E-07** | Award Configuration & History | §4, §7.B | `Employee` & `Manager` have read-only badge/tier view (`Run Evaluation` & `Manual Grant` hidden/disabled); `HR` & `Company Admin` configure Silver/Gold/Diamond/custom tiers, rules, eligible preview, automatic evaluation, and manual grants |
| **E-08** | Reports & Announcements | §4, §7.B | `Employee` views own summary & company notices only (no org CSV export or publish); `Manager` exports team reports & publishes team notices; `HR`/`Company Admin` export full attendance/leave/wellness/award CSVs & publish company-wide announcements |

### 3.3 Super Admin Portal — 9 Screens (§7.C)

| ID | Screen Name | Brief Ref | Layout & Capabilities |
| :--- | :--- | :--- | :--- |
| **S-01** | Super Admin Login | §5, §7.C | Isolated `Executive Slate` login card; rejects tenant company tokens with explicit boundary message |
| **S-02** | Platform Dashboard | §5.C, §7.C | Cross-tenant summary KPIs (Total Companies, Active/Suspended counts, Total Employees across tenants, Plan Breakdown chart, Recent Platform Audit events) |
| **S-03** | Company Listing | §5.A, §7.C | Searchable, filterable DataTable (`Status`, `Plan`, `Employee Count`, `Onboarding Date`), quick `Activate / Suspend / Deactivate` confirmation actions |
| **S-04** | Company Onboarding | §5.B, §7.C | 3-step clean wizard: (1) Company details, slug, timezone & plan; (2) Initial Company Admin account + invitation link generator; (3) Default Attendance, Leave & Wellness policy templates |
| **S-05** | Company Details | §5.A, §5.C, §7.C | Tenant profile summary, employee count, support status selector (`Normal`, `Priority`, `Onboarding`, `Escalated`), active status toggle, onboarding invitation link copy |
| **S-06** | Subscription Plans | §5.C, §7.C | Plans table (`Starter`, `Growth`, `Enterprise`), max employee limits, default included modules, Create/Edit plan modal |
| **S-07** | Feature Management | §5.C, §7.C | Per-company feature flag matrix (`Attendance`, `Leave`, `Permissions`, `Wellness`, `Challenges`, `Awards`, `Health Connect`) with instant save + audit trail |
| **S-08** | Global Award & Wellness Templates | §5.C, §7.C | Platform-wide starter templates for wellness goals (`6,000 steps`, `7h sleep`, `2,500 ml`, `100 kcal`), 14-day challenge template, and Silver/Gold/Diamond rule templates |
| **S-09** | Platform Audit Logs | §5.C, §7.C | Immutable log viewer filterable by actor, company, action type, and date range with JSON detail drawer |

---

## 4. Key Screen Wireframes

### 4.1 Mobile Wellness Dashboard (`M-06`, Reference Page 9 Layout)
```text
+------------------------------------------+
|  December 2026             [Go to Today] |
|  [SUN 13] [MON 14] [*TUE 15*] [WED 16]   |
+------------------------------------------+
|  (droplet) Daily Water Intake        (0) |
|            0 / 2,500 ml                  |
+------------------------------------------+
|  [Trophy] 14-Day Wellness Challenge  #3> |
+------------------------------------------+
|  DAILY GOALS (From Server Config)        |
|  [Fork] Eat Breakfast on Time       (100)|
|         04:00 - 10:30  [Manual Entry]    |
|  [Fork] Eat Lunch on Time           (  0)|
|         12:00 - 14:00  [Manual Entry]    |
|  [Fork] Eat Dinner on Time          (  0)|
|         18:00 - 21:00  [Manual Entry]    |
|  [Shoe] Daily Steps                 ( 72)|
|         4,320 / 6,000  [Auto-Measured]   |
|  [Moon] Daily Sleep                 ( 97)|
|         6.8 / 7 hours  [Auto-Measured]   |
|  [Bolt] Workout                     (  0)|
|         0 / 100 kcal   [+ Log]           |
+------------------------------------------+
| [Home] [Attend] [Wellness*] [Awards] [Me]|
+------------------------------------------+
```

### 4.2 Mobile Challenge Screen (`M-08`, Reference Pages 9–10 Layout)
```text
+------------------------------------------+
|  <-  14-Day Holistic Challenge           |
|  18 joined  |  8 days left   Overall 44% |
|  [Ranking]   [Progress]   [*Goals*]      |
+------------------------------------------+
|  [Day 3] [*Day 4 Today*] [Day 5] [Day 6] |
+------------------------------------------+
|  Goals for Day 4 (Plate Method)          |
|  50% Fiber/Veg | 25% Protein | 25% Carbs |
|  1 Meal=Silver | 2=Gold | 3=Diamond      |
|  [Upload Meal Photo (2/3)] -> Gold Earned|
+------------------------------------------+
```

### 4.3 Employee Portal Workspace (`E-01`–`E-08`, Desktop `>=1280px`)
```text
+----------------+---------------------------------------------------+
| [Brand] HRMS   | Page Title            [Company Chip] [Bell] [User]|
+----------------+---------------------------------------------------+
| Dashboard      | [KPI 1]      [KPI 2]      [KPI 3]      [KPI 4]    |
| Employees      +---------------------------------------------------+
| Attendance     | Filter Bar: [Search] [Dept v] [Status v] [+ New]  |
| Leave & Perms  +---------------------------------------------------+
| Wellness Goals | DataTable (Sticky Header, Badges, Row Actions)    |
| Analytics      |---------------------------------------------------|
| Awards         | Pagination: Showing 1-20 of 48      [< 1 2 3 >]   |
| Reports        +---------------------------------------------------+
| Announcements  |                                                   |
+----------------+---------------------------------------------------+
```

### 4.4 Super Admin Portal (`S-01`–`S-09`, Isolated Executive Slate)
```text
+----------------+---------------------------------------------------+
| [Shield] ADMIN | Platform Administration   [SUPER ADMIN] [Logout]  |
+----------------+---------------------------------------------------+
| Overview       | [Companies: 12] [Active: 10] [Employees: 1,420]   |
| Companies      +---------------------------------------------------+
| Onboard New    | Company List | Search | Plan Filter | Status      |
| Plans          | Apex Health Corp   | Growth | 48 | ACTIVE | [Edit]|
| Templates      | Vertex Logistics   | Starter| 22 | ACTIVE | [Edit]|
| Audit Logs     | Delta Bio Labs     | Trial  |  8 | SUSP   | [Edit]|
+----------------+---------------------------------------------------+
```

---

## 5. Exact 14-Day Challenge Visual Cards (Reference Page 10)

Every day card in `M-08` and `E-05` renders from database task records with deterministic proof controls and coin tiers:
- **Day 1**: Warm Water & Malasana — *Drink warm water after waking up; Practice Malasana squat* -> Check-off (`Silver Coin`)
- **Day 2**: Healthy Fat Addition — *Add healthy fats (Nuts / Seeds / Ghee)* -> Check-off (`Silver Coin`)
- **Day 3**: Reading Habit — *Read 5 pages from a self-help book* -> Check-off (`Silver Coin`)
- **Day 4**: Plate Method Challenge — *50% Fiber/Vegetables, 25% Protein, 25% Carbohydrates* -> Meal Photo Uploads (`1 Meal = Silver Coin`, `2 Meals = Gold Coin`, `3 Meals = Diamond`)
- **Day 5**: Guided Breathwork — *Complete the Breathwork Session available in the app* -> In-app guided timer (`Silver Coin`)
- **Day 6**: Plank Challenge — *Hold plank duration* -> Duration input (`1 Min = Silver Coin`, `2 Min = Gold Coin`, `3 Min = Diamond`)
- **Day 7**: No Sugar Day — *Avoid added sugar for the entire day* -> Check-off (`Silver Coin`)
- **Day 8**: Gratitude Journaling — *Write 3 things you are grateful for* -> 3 text inputs (`Silver Coin`)
- **Day 9**: Chair Exercise Challenge — *Complete 3 sets of chair exercises* -> Check-off (`Silver Coin`)
- **Day 10**: Post-Meal Walk — *Walk for 10 minutes after every meal* -> Walk confirmation / auto-steps (`Silver Coin`)
- **Day 11**: Raw Vegetable Addition — *Add raw vegetables to at least one meal* -> Check-off (`Silver Coin`)
- **Day 12**: Anulom Vilom Practice — *Complete guided Anulom Vilom breathing session* -> In-app guided timer (`Silver Coin`)
- **Day 13**: Fasting Window Challenge — *16:8 window* -> Fasting hours input (`12h = Silver Coin`, `14h = Gold Coin`, `16h = Diamond`)
- **Day 14**: Positive Impact Day — *Tag another participant and send a positive message or appreciation note* -> Teammate selector + message (`Silver Coin`)
