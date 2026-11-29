"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import LiveAttendance from "@/components/LiveAttendance";
import { apiFetch } from "@/lib/api";
import { saveThemePreference, useTheme } from "@/lib/theme";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };

// Load one enrolled course and show its real live attendance controls.
export default function CoursePage() {
  const router = useRouter();
  const { courseId } = useParams<{ courseId: string }>();
  const theme = useTheme();
  const [course, setCourse] = useState<Course | null>(null);
  const [error, setError] = useState("");
  const pageClass = `${styles.coursePage} ${theme === "dark" ? styles.dark : ""}`;

  // The API only returns courses enrolled by the signed-in student.
  useEffect(() => {
    apiFetch<Course>(`/courses/${courseId}`).then(setCourse).catch((loadError: Error) => setError(loadError.message));
  }, [courseId]);

  return <main className={pageClass}>
    <header className={styles.coursePageHeader}>
      <button onClick={() => router.back()}>← Back to dashboard</button>
      <span className={styles.portalBrand}><span className={styles.portalMark}>SA</span><b>UNIVERSITY <small>ATTENDANCE</small></b></span>
      <button aria-pressed={theme === "dark"} onClick={() => saveThemePreference(theme === "dark" ? "light" : "dark")} type="button">{theme === "dark" ? "☀ Light mode" : "☾ Night mode"}</button>
    </header>
    <div className={styles.coursePageContent}>
      <p className={styles.dashboardEyebrow}>MY COURSE</p>
      {error ? <p className={styles.error} role="alert">{error}</p> : !course ? <p>Loading course…</p> : <>
        <div className={styles.coursePageTitle}><div><h1>{course.code} · {course.title}</h1><p>{course.term}</p></div></div>
        <section className={styles.coursePagePanel}><h2>Attendance</h2><p>When your professor opens a session, it will appear here.</p><LiveAttendance role="student" courseId={course.id} /></section>
      </>}
    </div>
  </main>;
}
