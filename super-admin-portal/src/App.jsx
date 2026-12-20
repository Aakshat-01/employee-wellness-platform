import React, { useEffect, useState } from "react";
import { apiRequest, loadSession, logoutSuperAdmin, saveSession } from "./api";
import { AdminShell, LoadingSkeleton } from "./components";
import {
  CompaniesPage,
  GlobalTemplatesPage,
  LoginPage,
  OnboardingPage,
  PlansFeaturesPage,
  PlatformAuditLogsPage,
  PlatformDashboardPage,
} from "./pages/PlatformPages";

const NAV_ITEMS = [
  { id: "dashboard", label: "Platform Dashboard" },
  { id: "companies", label: "Companies" },
  { id: "onboarding", label: "Company Onboarding" },
  { id: "plans", label: "Plans & Feature Flags" },
  { id: "templates", label: "Global Templates" },
  { id: "audit", label: "Audit Logs" },
];

export default function App() {
  const [session, setSession] = useState(() => loadSession());
  const [activeTab, setActiveTab] = useState("dashboard");
  const [booting, setBooting] = useState(Boolean(loadSession()));

  useEffect(() => {
    let active = true;
    async function verifySuperAdmin() {
      if (!session?.access_token) {
        setBooting(false);
        return;
      }
      try {
        const me = await apiRequest("/auth/me");
        if (!active) return;
        if (me.user?.role !== "SUPER_ADMIN") {
          saveSession(null);
          setSession(null);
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
    verifySuperAdmin();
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

  return (
    <AdminShell
      user={session.user}
      navItems={NAV_ITEMS}
      activeTab={activeTab}
      onSelectTab={setActiveTab}
      onLogout={async () => {
        await logoutSuperAdmin();
        setSession(null);
      }}
    >
      {activeTab === "dashboard" && <PlatformDashboardPage onNavigate={setActiveTab} />}
      {activeTab === "companies" && <CompaniesPage onNavigate={setActiveTab} />}
      {activeTab === "onboarding" && <OnboardingPage />}
      {activeTab === "plans" && <PlansFeaturesPage />}
      {activeTab === "templates" && <GlobalTemplatesPage />}
      {activeTab === "audit" && <PlatformAuditLogsPage />}
    </AdminShell>
  );
}
