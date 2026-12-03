"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { formatTerm } from "@/lib/term";
import DashboardShell from "./DashboardShell";
import StudentActivity from "./StudentActivity";
import type { StudentAttendanceService } from "@/lib/studentAttendance";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };
type DashboardProps = { name: string; onSignOut: () => void; busy: boolean; faceVerification: ReactNode; onLeaveAttendance: () => void; attendanceService?: StudentAttendanceService };
type Section = "home" | "attendance" | "history";

// Show an enrolled course without implying that session data is available.
function CourseCard({ course, onClick }: { course: Course; onClick: () => void }) {
  return <button className={styles.courseCard} onClick={onClick} type="button">
    <div className={`${styles.courseArt} ${styles.blue}`}><span>COURSE</span></div>
    <div className={styles.courseCardBody}><strong>{course.title}</strong><small>{course.code} · {formatTerm(course.term)}</small></div>
  </button>;
}

// Greet by the browser's local time of day.
function greeting() {
  const hour = new Date().getHours();
  return hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

// Load the signed-in student's real courses from the API.
export default function StudentDashboard({ name, onSignOut, busy, faceVerification, onLeaveAttendance, attendanceService }: DashboardProps) {
  const [section, setSection] = useState<Section>("home");
  const [selectedTerm, setSelectedTerm] = useState("All courses");
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const router = useRouter();
  const firstName = name.split(" ")[0] || "Student";

  // Refresh enrolled courses using the existing authenticated course API.
  useEffect(() => {
    let cancelled = false;
    let running = false;
    const controller = new AbortController();
    const loadCourses = async () => {
      if (running || cancelled) return;
      running = true;
      try {
        const loadedCourses = await apiFetch<Course[]>("/courses", { signal: controller.signal, cache: "no-store" });
        if (!cancelled) {
          setCourses(loadedCourses);
          setError("");
        }
      } catch (loadError) {
        if (!cancelled) setError(loadError instanceof Error ? loadError.message : "Could not load your courses.");
      } finally { running = false; }
    };
    void loadCourses();
    const timer = window.setInterval(() => void loadCourses(), 15000);
    window.addEventListener("focus", loadCourses);
    return () => { cancelled = true; controller.abort(); window.clearInterval(timer); window.removeEventListener("focus", loadCourses); };
  }, [revision]);

  const terms = useMemo(() => [...new Set([...(courses ?? []).map((course) => formatTerm(course.term))])], [courses]);
  const activeTerm = terms.includes(selectedTerm) ? selectedTerm : "All courses";
  const visibleCourses = (courses ?? []).filter((course) => activeTerm === "All courses" || formatTerm(course.term) === activeTerm);
  const selectedCourse = visibleCourses[0];
  function changeSection(next: Section) {
    if (section === "attendance" && next !== "attendance") onLeaveAttendance();
    setSection(next);
  }

  return <DashboardShell<Section> name={name} role="Student" active={section}
    tabs={[{ id: "home", label: "Home" }, { id: "attendance", label: "Attendance" }, { id: "history", label: "History" }]}
    onNavigate={changeSection} onSignOut={onSignOut} busy={busy}>
      <div className={styles.dashboardTitle}><div><p className={styles.dashboardEyebrow}>STUDENT PORTAL</p><h1>{section === "home" ? `${greeting()}, ${firstName}.` : section === "history" ? "Your attendance history" : "Attendance"}</h1><p>Your courses and attendance records.</p></div><button className={styles.termPill} type="button" onClick={() => setRevision(old => old + 1)}>Refresh courses</button></div>
      {error && <p className={styles.error} role="alert">{error} {courses && "Previously loaded courses may be out of date."} <button type="button" onClick={() => setRevision(old => old + 1)}>Retry</button></p>}
      <div className={styles.courseTabs} role="group" aria-label="Filter courses by term">{["All courses", ...terms].map(term => <button aria-pressed={activeTerm === term} className={activeTerm === term ? styles.selectedCourseTab : ""} key={term} onClick={() => setSelectedTerm(term)} type="button">{term}</button>)}</div>
      {section === "home" && <>
        <div className={styles.dashboardGrid}>
          <section className={styles.coursesSection}>
            <div className={styles.sectionHeading}><h2>My Courses</h2><span>{courses === null ? "—" : visibleCourses.length} courses</span></div>
            {courses === null ? <p className={styles.emptyState} role="status">{error ? "Course information is unavailable. Retry to load your enrollments." : "Loading your enrolled courses…"}</p> : visibleCourses.length === 0 ? <p className={styles.emptyState}>No courses are available for this term.</p> : <div className={styles.courseCards}>{visibleCourses.map((course) => <CourseCard course={course} onClick={() => router.push(`/courses/${encodeURIComponent(course.id)}`)} key={course.id} />)}</div>}
          </section>
          <aside className={styles.dashboardSide}>
            <section className={styles.summaryCard}><div className={styles.sectionHeading}><h2>Course Summary</h2><span>{activeTerm}</span></div><div className={styles.reportCards}><div><strong>{courses === null ? "—" : visibleCourses.length}</strong><span>Enrolled courses</span></div></div><button type="button" className={styles.termPill} onClick={() => changeSection("history")}>View attendance history</button></section>
            {selectedCourse && <section className={styles.sideCard}><div className={styles.sectionHeading}><h2>Course overview</h2><span>{formatTerm(selectedCourse.term)}</span></div><p><b>Course</b> {selectedCourse.code}</p><p><b>Title</b> {selectedCourse.title}</p></section>}
          </aside>
        </div>
        <StudentActivity section="overview" courses={visibleCourses} service={attendanceService} />
      </>}
      {section === "attendance" && <section className={styles.attendancePanel}><div><p className={styles.dashboardEyebrow}>VERIFICATION DEMO</p><h2>Face verification</h2><p>Live attendance is temporarily unavailable. This face verification test does not record attendance.</p></div><div className={styles.form}>{faceVerification}</div></section>}
      {section === "history" && <StudentActivity section="history" courses={visibleCourses} service={attendanceService} />}
  </DashboardShell>;
}
