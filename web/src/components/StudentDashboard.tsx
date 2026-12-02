"use client";

import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useRouter } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { formatTerm } from "@/lib/term";
import DashboardShell from "./DashboardShell";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string; term: string };
type DashboardProps = { name: string; onSignOut: () => void; busy: boolean; faceVerification: ReactNode; onLeaveAttendance: () => void };
type Section = "home" | "attendance" | "reports";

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
export default function StudentDashboard({ name, onSignOut, busy, faceVerification, onLeaveAttendance }: DashboardProps) {
  const [section, setSection] = useState<Section>("home");
  const [selectedTerm, setSelectedTerm] = useState("All courses");
  const [courses, setCourses] = useState<Course[] | null>(null);
  const [error, setError] = useState("");
  const router = useRouter();
  const firstName = name.split(" ")[0] || "Student";

  // Refresh enrolled courses using the existing authenticated course API.
  useEffect(() => {
    let cancelled = false;
    const loadCourses = async () => {
      try {
        const loadedCourses = await apiFetch<Course[]>("/courses");
        if (!cancelled) {
          setCourses(loadedCourses);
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

  const terms = useMemo(() => [...new Set([...(courses ?? []).map((course) => formatTerm(course.term))])], [courses]);
  const visibleCourses = (courses ?? []).filter((course) => selectedTerm === "All courses" || formatTerm(course.term) === selectedTerm);
  const selectedCourse = visibleCourses[0];
  function changeSection(next: Section) {
    if (section === "attendance" && next !== "attendance") onLeaveAttendance();
    setSection(next);
  }

  return <DashboardShell<Section> name={name} role="Student" active={section}
    tabs={[{ id: "home", label: "Home" }, { id: "attendance", label: "Attendance" }, { id: "reports", label: "Reports" }]}
    onNavigate={changeSection} onSignOut={onSignOut} busy={busy}>
      <div className={styles.dashboardTitle}><div><p className={styles.dashboardEyebrow}>STUDENT HOME</p><h1>{greeting()}, {firstName}.</h1><p>{selectedTerm === "All courses" ? "Your enrolled courses and current attendance." : `Your courses for ${selectedTerm}.`}</p></div></div>
      {error && <p className={styles.error} role="alert">{error}</p>}
      {section === "home" && <>
        <section className={styles.checkinBanner}><span className={styles.infoIcon}>i</span><div><b>{selectedCourse ? `${selectedCourse.code} · ${selectedCourse.title}` : "Your attendance"}</b><small>Live attendance is temporarily unavailable.</small></div><button onClick={() => setSection("attendance")}>View attendance</button></section>
        <div className={styles.dashboardGrid}>
          <section className={styles.coursesSection}>
            <div className={styles.sectionHeading}><h2>My Courses</h2><span>{visibleCourses.length} courses</span></div>
            <div className={styles.courseTabs} role="tablist" aria-label="Filter courses by term">
              {["All courses", ...terms].map((term) => <button aria-selected={selectedTerm === term} className={selectedTerm === term ? styles.selectedCourseTab : ""} key={term} onClick={() => setSelectedTerm(term)} role="tab" type="button">{term}</button>)}
            </div>
            {courses === null ? <p className={styles.emptyState}>Loading your enrolled courses…</p> : visibleCourses.length === 0 ? <p className={styles.emptyState}>No courses are available for this term.</p> : <div className={styles.courseCards}>{visibleCourses.map((course) => <CourseCard course={course} onClick={() => router.push(`/courses/${course.id}`)} key={course.id} />)}</div>}
          </section>
          <aside className={styles.dashboardSide}>
            <section className={styles.summaryCard}><div className={styles.sectionHeading}><h2>Course Summary</h2><span>{selectedTerm}</span></div><div className={styles.reportCards}><div><strong>{visibleCourses.length}</strong><span>Courses</span></div></div></section>
            {selectedCourse && <section className={styles.sideCard}><div className={styles.sectionHeading}><h2>Course overview</h2><span>{formatTerm(selectedCourse.term)}</span></div><p><b>Course</b> {selectedCourse.code}</p><p><b>Title</b> {selectedCourse.title}</p></section>}
          </aside>
        </div>
      </>}
      {section === "attendance" && <section className={styles.attendancePanel}><div><p className={styles.dashboardEyebrow}>VERIFICATION DEMO</p><h2>Face verification</h2><p>Live attendance is temporarily unavailable. This face verification test does not record attendance.</p></div><div className={styles.form}>{faceVerification}</div></section>}
      {section === "reports" && <section className={styles.modernPanel}><p className={styles.dashboardEyebrow}>ATTENDANCE OVERVIEW</p><h2>Your current course activity</h2><p>Attendance history will be available when the new session API is integrated.</p><div className={styles.reportCards}><div><strong>{visibleCourses.length}</strong><span>{selectedTerm === "All courses" ? "Courses" : `Courses in ${selectedTerm}`}</span></div></div></section>}
  </DashboardShell>;
}
