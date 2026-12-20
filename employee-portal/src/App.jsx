import React, { useEffect, useState } from "react";
import { apiRequest, loadSession, logoutUser, saveSession } from "./api";
import { AppShell, LoadingSkeleton } from "./components";
import { AttendancePage, DashboardPage, EmployeesPage, LeavePermissionsPage, LoginPage } from "./pages/CorePages";
import { AwardsPage, ReportsNoticesPage, WellnessAnalyticsPage, WellnessConfigPage } from "./pages/WellnessAwardsPages";

const NAV_BY_ROLE = {
  EMPLOYEE: ["dashboard", "attendance", "leaves", "analytics", "awards", "reports"],
  MANAGER: ["dashboard", "employees", "attendance", "leaves", "analytics", "awards", "reports"],
  HR: ["dashboard", "employees", "attendance", "leaves", "wellness-config", "analytics", "awards", "reports"],
  COMPANY_ADMIN: ["dashboard", "employees", "attendance", "leaves", "wellness-config", "analytics", "awards", "reports"],
};

const ALL_NAV_ITEMS = [
  { id: "dashboard", label: "Dashboard" },
  { id: "employees", label: "Employees & Teams" },
  { id: "attendance", label: "Attendance" },
  { id: "leaves", label: "Leave & Permissions" },
  { id: "wellness-config", label: "Wellness Config" },
  { id: "analytics", label: "Wellness & Challenges" },
  { id: "awards", label: "Awards & Recognition" },
  { id: "reports", label: "Reports & Notices" },
];

export default function App() {
  const [session, setSession] = useState(() => loadSession());
  const [companyInfo, setCompanyInfo] = useState(null);
  const [activeTab, setActiveTab] = useState("dashboard");
  const [unreadCount, setUnreadCount] = useState(0);
  const [booting, setBooting] = useState(Boolean(loadSession()));

  useEffect(() => {
    let active = true;
    async function verifyMe() {
      if (!session?.access_token) {
        setBooting(false);
        return;
      }
      try {
        const [me, notifs] = await Promise.all([
          apiRequest("/auth/me"),
          apiRequest("/notifications?unread_only=true&page_size=1"),
        ]);
        if (!active) return;
        if (me.user?.role === "SUPER_ADMIN") {
          saveSession(null);
          setSession(null);
        } else {
          setCompanyInfo(me);
          setUnreadCount(notifs.total || 0);
        }
      } catch {
        if (active) {
          saveSession(null);
          setSession(null);
        }
      } finally {
        if (active) setBooting(false);
      }
    }
    verifyMe();
    return () => {
      active = false;
    };
  }, [session?.access_token]);

  if (booting) {
    return (
      <div style={{ maxWidth: 680, margin: "60px auto", padding: 16 }}>
        <LoadingSkeleton rows={4} />
      </div>
    );
  }

  if (!session?.user) {
    return (
      <LoginPage
        onSuccess={(newSess) => {
          setSession(newSess);
          setActiveTab("dashboard");
        }}
      />
    );
  }

  const user = session.user;
  const allowedIds = NAV_BY_ROLE[user.role] || NAV_BY_ROLE.EMPLOYEE;
  const navItems = ALL_NAV_ITEMS.filter((item) => allowedIds.includes(item.id));
  const safeTab = allowedIds.includes(activeTab) ? activeTab : "dashboard";

  return (
    <AppShell
      companyName={companyInfo?.company_name || "Employee Portal"}
      user={user}
      navItems={navItems}
      activeTab={safeTab}
      onSelectTab={setActiveTab}
      unreadCount={unreadCount}
      onLogout={async () => {
        await logoutUser();
        setSession(null);
        setCompanyInfo(null);
      }}
    >
      {safeTab === "dashboard" && <DashboardPage user={user} onNavigate={setActiveTab} />}
      {safeTab === "employees" && <EmployeesPage user={user} />}
      {safeTab === "attendance" && <AttendancePage user={user} />}
      {safeTab === "leaves" && <LeavePermissionsPage user={user} />}
      {safeTab === "wellness-config" && <WellnessConfigPage />}
      {safeTab === "analytics" && <WellnessAnalyticsPage user={user} />}
      {safeTab === "awards" && <AwardsPage user={user} />}
      {safeTab === "reports" && <ReportsNoticesPage user={user} onUnreadUpdated={setUnreadCount} />}
    </AppShell>
  );
}
