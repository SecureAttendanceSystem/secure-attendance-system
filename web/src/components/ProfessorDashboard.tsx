"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { apiFetch } from "@/lib/api";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };
type Props = { name: string; onSignOut: () => void; busy: boolean };

// Display stored terms such as 2026FALL as Fall 2026.
function termLabel(term: string) {
  const match = term.match(/^(\d{4})(FALL|WINTER|SUMMER)$/i);
  return match ? `${match[2][0].toUpperCase()}${match[2].slice(1).toLowerCase()} ${match[1]}` : term;
}

// Display the professor's assigned courses using the existing authenticated API.
export default function ProfessorDashboard({ name, onSignOut, busy }: Props) {
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [term, setTerm] = useState("");
  const [error, setError] = useState("");

  // Load courses and ignore late responses after leaving this screen.
  useEffect(() => {
    let cancelled = false;
    apiFetch<Course[]>("/courses").then((data) => {
      if (!cancelled) setCourses(data);
    }).catch((cause: unknown) => {
      if (!cancelled) setError(cause instanceof Error ? cause.message : "Could not load your courses.");
    });
    return () => { cancelled = true; };
  }, []);

  const terms = [...new Set((courses ?? []).map((course) => course.term))];
  const visibleCourses = (courses ?? []).filter((course) => !term || course.term === term);

  // Reuse the portal layout so the professor dashboard also follows dark mode.
  return <section className={styles.dashboard} aria-label="Professor dashboard">
    <header className={styles.dashboardHeader}>
      <div className={styles.portalBrand}><span className={styles.portalMark}>SA</span><b>UNIVERSITY <small>ATTENDANCE</small></b></div>
      <div className={styles.userTools}><b>{name}</b><button disabled={busy} onClick={onSignOut} type="button">{busy ? "Signing out…" : "Sign out"}</button></div>
    </header>
    <div className={styles.dashboardContent}>
      <div className={styles.dashboardTitle}><div><p className={styles.dashboardEyebrow}>PROFESSOR HOME</p><h1>Welcome, {name}.</h1><p>Your teaching courses, in one place.</p></div></div>
      <section className={styles.coursesSection}>
        <div className={styles.sectionHeading}><h2>My teaching courses</h2>{courses !== null && <span>{visibleCourses.length} courses</span>}</div>
        <label>Term <select className={styles.termPill} value={term} onChange={(event) => setTerm(event.target.value)}><option value="">All terms</option>{terms.map((value) => <option key={value} value={value}>{termLabel(value)}</option>)}</select></label>
        {error ? <p className={styles.error} role="alert">{error}</p> : courses === null ? <p className={styles.emptyState} role="status">Loading your courses…</p> : visibleCourses.length === 0 ? <p className={styles.emptyState}>No teaching courses are assigned for this term.</p> : <div className={styles.courseCards}>
          {visibleCourses.map((course) => <Link className={styles.courseCard} href={`/courses/${course.id}`} key={course.id}>
            <div className={`${styles.courseArt} ${styles.blue}`}><span>{course.code}</span></div>
            <div className={styles.courseCardBody}><strong>{course.title}</strong><small>{termLabel(course.term)}</small><span>Open course →</span></div>
          </Link>)}
        </div>}
      </section>
    </div>
  </section>;
}
