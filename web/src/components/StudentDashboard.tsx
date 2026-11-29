"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import LiveAttendance from "@/components/LiveAttendance";
import { apiFetch } from "@/lib/api";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };
type LiveSession = { id: string; course_id: string; checked_in_at: string | null };
type DashboardProps = { name: string; onSignOut: () => void; busy: boolean };
type Section = "home" | "attendance" | "reports";

// Show a course card with its actual live-session status.
function CourseCard({ course, session, onClick }: { course: Course; session: LiveSession | null; onClick: () => void }) {
  return <button className={styles.courseCard} onClick={onClick} type="button">
    <div className={`${styles.courseArt} ${styles.blue}`}><span>{session ? "LIVE" : "COURSE"}</span></div>
    <div className={styles.courseCardBody}><strong>{course.title}</strong><small>{course.code} · {formatTerm(course.term)}</small><div className={styles.courseRate}><span>Attendance</span><b>{session?.checked_in_at ? "Checked in" : session ? "Open" : "No live session"}</b></div></div>
  </button>;
}

// Format stored values such as 2026FALL as a readable term label.
function formatTerm(term: string) {
  const match = term.match(/^(\d{4})(FALL|WINTER|SUMMER)$/i);
  return match ? `${match[2][0]}${match[2].slice(1).toLowerCase()} ${match[1]}` : term;
}

// Load the signed-in student's real courses and current sessions from the API.
export default function StudentDashboard({ name, onSignOut, busy }: DashboardProps) {
  const [section, setSection] = useState<Section>("home");
  const [selectedTerm, setSelectedTerm] = useState("All courses");
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [sessions, setSessions] = useState<Record<string, LiveSession | null>>({});
  const [error, setError] = useState("");
  const router = useRouter();
  const firstName = name.split(" ")[0] || "Student";

  // Refresh when this dashboard opens so both the course list and stats use account data.
  useEffect(() => {
    let cancelled = false;
    const loadCourses = async () => {
      try {
        const loadedCourses = await apiFetch<Course[]>("/courses");
        const liveSessions = await Promise.all(loadedCourses.map(async (course) => {
          try { return await apiFetch<LiveSession | null>(`/courses/${course.id}/sessions/active`); }
          catch { return null; }
        }));
        if (!cancelled) {
          setCourses(loadedCourses);
          setSessions(Object.fromEntries(loadedCourses.map((course, index) => [course.id, liveSessions[index]])));
          setError("");
        }
      } catch (loadError) {
        if (!cancelled) setError(loadError instanceof Error ? loadError.message : "Could not load your courses.");
      }
    };
    void loadCourses();
    const timer = window.setInterval(() => void loadCourses(), 15000);
    return () => { cancelled = true; window.clearInterval(timer); };
  }, []);

  const terms = useMemo(() => [...new Set(["Fall 2026", "Winter 2027", ...(courses ?? []).map((course) => formatTerm(course.term))])], [courses]);
  const visibleCourses = (courses ?? []).filter((course) => selectedTerm === "All courses" || formatTerm(course.term) === selectedTerm);
  const selectedCourse = visibleCourses[0];
  const visibleSessions = visibleCourses.map((course) => sessions[course.id]).filter((session): session is LiveSession => session != null);
  const checkedIn = visibleSessions.filter((session) => session.checked_in_at).length;

  return <main className={styles.dashboard}>
    <header className={styles.dashboardHeader}><div className={styles.portalBrand}><span className={styles.portalMark}>SA</span><b>UNIVERSITY <small>ATTENDANCE</small></b></div><div className={styles.userTools}><span aria-hidden="true">🔔</span><span className={styles.avatar}>{firstName[0]}</span><b>{name}</b><button onClick={onSignOut} disabled={busy}>Sign out</button></div></header>
    <nav className={styles.dashboardNav} aria-label="Student dashboard sections">
      {(["home", "attendance", "reports"] as Section[]).map((item) => <button className={section === item ? styles.activeNav : ""} key={item} onClick={() => setSection(item)}>{item === "home" ? "Home" : item === "attendance" ? "Attendance" : "Reports"}</button>)}
    </nav>
    <div className={styles.dashboardContent}>
      <div className={styles.dashboardTitle}><div><p className={styles.dashboardEyebrow}>STUDENT HOME</p><h1>Good morning, {firstName}.</h1><p>{selectedTerm === "All courses" ? "Your enrolled courses and current attendance." : `Your courses for ${selectedTerm}.`}</p></div></div>
      {error && <p className={styles.error} role="alert">{error}</p>}
      {section === "home" && <>
        <section className={styles.checkinBanner}><span className={styles.infoIcon}>i</span><div><b>{selectedCourse ? `${selectedCourse.code} · ${selectedCourse.title}` : "Your attendance"}</b><small>{selectedCourse ? (sessions[selectedCourse.id] ? sessions[selectedCourse.id]?.checked_in_at ? "You are checked in to the live session." : "A live check-in session is open." : "No live session is open right now.") : "Choose a term to view your courses."}</small></div><button onClick={() => setSection("attendance")}>View attendance</button></section>
        <div className={styles.dashboardGrid}>
          <section className={styles.coursesSection}>
            <div className={styles.sectionHeading}><h2>My Courses</h2><span>{visibleCourses.length} courses</span></div>
            <div className={styles.courseTabs} role="tablist" aria-label="Filter courses by term">
              {["All courses", ...terms].map((term) => <button aria-selected={selectedTerm === term} className={selectedTerm === term ? styles.selectedCourseTab : ""} key={term} onClick={() => setSelectedTerm(term)} role="tab" type="button">{term}</button>)}
            </div>
            {courses === null ? <p className={styles.emptyState}>Loading your enrolled courses…</p> : visibleCourses.length === 0 ? <p className={styles.emptyState}>No courses are available for this term.</p> : <div className={styles.courseCards}>{visibleCourses.map((course) => <CourseCard course={course} session={sessions[course.id] ?? null} onClick={() => router.push(`/courses/${course.id}`)} key={course.id} />)}</div>}
          </section>
          <aside className={styles.dashboardSide}>
            <section className={styles.summaryCard}><div className={styles.sectionHeading}><h2>Attendance Summary</h2><span>{selectedTerm}</span></div><div className={styles.reportCards}><div><strong>{visibleCourses.length}</strong><span>Courses</span></div><div><strong>{visibleSessions.length}</strong><span>Live sessions</span></div><div><strong>{checkedIn}</strong><span>Checked in</span></div></div></section>
            {selectedCourse && <section className={styles.sideCard}><div className={styles.sectionHeading}><h2>Next course</h2><span>{formatTerm(selectedCourse.term)}</span></div><p><b>Course</b> {selectedCourse.code}</p><p><b>Title</b> {selectedCourse.title}</p><p><b>Status</b> {sessions[selectedCourse.id] ? "Session open" : "No session"}</p></section>}
          </aside>
        </div>
      </>}
      {section === "attendance" && <section className={styles.attendancePanel}><div><p className={styles.dashboardEyebrow}>LIVE ATTENDANCE</p><h2>Check in to class</h2><p>When a professor opens a session, it will appear here.</p></div><LiveAttendance role="student" /></section>}
      {section === "reports" && <section className={styles.modernPanel}><p className={styles.dashboardEyebrow}>ATTENDANCE OVERVIEW</p><h2>Your current course activity</h2><p>These totals update from your enrolled courses and open sessions.</p><div className={styles.reportCards}><div><strong>{visibleCourses.length}</strong><span>Courses in {selectedTerm}</span></div><div><strong>{visibleSessions.length}</strong><span>Open sessions</span></div><div><strong>{checkedIn}</strong><span>Sessions checked into</span></div></div></section>}
    </div>
  </main>;
}
