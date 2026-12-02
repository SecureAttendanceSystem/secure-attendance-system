"use client";

import type { ReactNode } from "react";
import styles from "@/app/page.module.css";

type Props<T extends string> = {
  name: string;
  role: "Student" | "Professor";
  tabs: readonly { id: T; label: string }[];
  active: T;
  onNavigate: (tab: T) => void;
  onSignOut?: () => void;
  busy?: boolean;
  className?: string;
  contentClassName?: string;
  children: ReactNode;
};

// One visual shell for both roles; each dashboard owns its own content and navigation state.
export default function DashboardShell<T extends string>({
  name, role, tabs, active, onNavigate, onSignOut, busy,
  className = "", contentClassName = "", children,
}: Props<T>) {
  return (
    <section className={`${styles.dashboard} ${className}`} aria-label={`${role} dashboard`}>
      <header className={styles.dashboardHeader}>
        <div className={styles.portalBrand}>
          <span className={styles.portalMark}>SA</span>
          <b>UNIVERSITY <small>ATTENDANCE</small></b>
        </div>
        <div className={styles.userTools}>
          {role === "Student" && <span aria-hidden="true">🔔</span>}
          <span className={styles.avatar} aria-hidden="true">{name.trim().charAt(0).toUpperCase() || role[0]}</span>
          <b>{name}</b>
          {onSignOut && <button type="button" onClick={onSignOut} disabled={busy}>Sign out</button>}
        </div>
      </header>
      <nav className={styles.dashboardNav} aria-label={`${role} dashboard sections`}>
        {tabs.map(tab => <button key={tab.id} type="button"
          className={active === tab.id ? styles.activeNav : ""}
          aria-current={active === tab.id ? "page" : undefined}
          onClick={() => onNavigate(tab.id)}>{tab.label}</button>)}
      </nav>
      <div className={`${styles.dashboardContent} ${contentClassName}`}>{children}</div>
    </section>
  );
}
