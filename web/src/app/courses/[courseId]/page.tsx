"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import CheckIn from "@/components/CheckIn";
import { apiFetch } from "@/lib/api";
import { useActiveSession } from "@/lib/useActiveSession";
import { formatTerm } from "@/lib/term";
import { saveThemePreference, useTheme } from "@/lib/theme";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };

// One enrolled course: whether attendance is open, and the student's check-in.
export default function CoursePage() {
  const router = useRouter();
  const { courseId } = useParams<{ courseId: string }>();
  const theme = useTheme();
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState("");
  const { session, connection, error: sessionError } = useActiveSession(courseId);
  const pageClass = `${styles.coursePage} ${theme === "dark" ? styles.dark : ""}`;

  // The API only returns courses enrolled by the signed-in student.
  useEffect(() => {
    apiFetch<Course>(`/courses/${encodeURIComponent(courseId)}`).then(setCourse).catch((loadError: Error) => setError(loadError.message));
  }, [courseId]);

  return <main className={pageClass}>
    <header className={styles.coursePageHeader}>
      <button onClick={() => router.back()}>← Back to dashboard</button>
      <span className={styles.portalBrand}><span className={styles.portalMark}>SA</span><b>UNIVERSITY <small>ATTENDANCE</small></b></span>
      <button aria-pressed={theme === "dark"} onClick={() => saveThemePreference(theme === "dark" ? "light" : "dark")} type="button">{theme === "dark" ? "☀ Light mode" : "☾ Dark mode"}</button>
    </header>
    <div className={styles.coursePageContent}>
      <p className={styles.dashboardEyebrow}>MY COURSE</p>
      {error ? <p className={styles.error} role="alert">{error}</p> : !course ? <p>Loading course…</p> : <>
        <div className={styles.coursePageTitle}><div><h1>{course.code} · {course.title}</h1><p>{formatTerm(course.term)}</p></div></div>
        <section className={styles.coursePagePanel} aria-live="polite"><h2>Attendance</h2>
          {sessionError ? <p className={styles.error} role="alert">{sessionError}</p>
            : session === undefined ? <p>Checking for an open session…</p>
            : session ? <><p><b>Attendance is open</b>{session.actual_start && ` since ${new Date(session.actual_start).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" })}`}.</p><CheckIn key={session.id} session={session} /></>
            : <p>No attendance session is open for this course right now. This page updates when your professor starts one.</p>}
          {connection === "stale" && <p><small>Live updates are disconnected. Reload the page to check again.</small></p>}
        </section>
      </>}
    </div>
  </main>;
}
