"use client";

import { useEffect, useState } from "react";
import { saveThemePreference, useTheme } from "@/lib/theme";
import shared from "@/app/page.module.css";
import ProfessorDashboard, { type CourseView, type Student, type VerificationChecks } from "@/components/ProfessorDashboard";

const defaultChecks: VerificationChecks = { face: true, qr: true, gps: false };
const initialCourses: CourseView[] = [
  { course: { id: "1", code: "ENGG4000", title: "Engineering Design", term: "2026FALL", enrolled_count: 40, attendanceRate: 82 }, draftChecks: { ...defaultChecks }, session: null },
  { course: { id: "2", code: "CS3413", title: "Operating Systems", term: "2026FALL", enrolled_count: 65, attendanceRate: 76 }, draftChecks: { ...defaultChecks }, session: null },
  { course: { id: "3", code: "CS3873", title: "Net-Centric Computing", term: "2026FALL", enrolled_count: 50, attendanceRate: 88 }, draftChecks: { ...defaultChecks }, session: null },
];
function mockRoster(course: CourseView): Student[] {
  return Array.from({ length: course.course.enrolled_count ?? 0 }, (_, index) => ({ id: `DEMO-${course.course.id}-${String(index + 1).padStart(3,"0")}`, name: `Demo Student ${String(index + 1).padStart(2,"0")}`, status: "pending", checkedInAt: null }));
}
function failureReason(checks: VerificationChecks) {
  return checks.face ? "Face verification unsuccessful" : checks.qr ? "QR token expired" : checks.gps ? "Outside campus location" : "Check-in request rejected";
}
function simulate(courses: CourseView[], courseId: string, status: "present" | "failed" | "flagged", retry: boolean, timestamp: string): CourseView[] {
  return courses.map(view => {
    const s = view.session;
    if (view.course.id !== courseId || !s || s.status !== "open") return view;
    const student = s.students.find(x => retry ? x.status === "failed" || x.status === "flagged" : x.status === "pending");
    if (!student) return view;
    return { ...view, session: { ...s, students: s.students.map(x => x.id === student.id ? { ...x, status, checkedInAt: status === "present" ? timestamp : null, reason: status === "present" ? undefined : failureReason(s.checks) } : x) } };
  });
}
export default function ProfessorPreview() {
  const theme = useTheme();
  const [courses, setCourses] = useState(initialCourses);
  const [selectedCourseId, setSelectedCourseId] = useState(initialCourses[0].course.id);
  const [auto, setAuto] = useState(false);
  const [offline, setOffline] = useState(false);
  const [updatedByCourse, setUpdatedByCourse] = useState<Record<string, string>>({});
  const selected = courses.find(x => x.course.id === selectedCourseId);
  const isOpen = selected?.session?.status === "open";
  const pending = selected?.session?.students.some(x => x.status === "pending") ?? false;
  const hasException = selected?.session?.students.some(x => x.status === "failed" || x.status === "flagged") ?? false;
  useEffect(() => {
    if (!auto || offline || !isOpen || !pending) return;
    const timer = window.setInterval(() => {
      const timestamp = new Date().toISOString();
      setCourses(old => simulate(old, selectedCourseId, "present", false, timestamp));
      setUpdatedByCourse(old => ({ ...old, [selectedCourseId]: timestamp }));
    }, 4000);
    return () => window.clearInterval(timer);
  }, [auto, offline, isOpen, pending, selectedCourseId]);
  function start(courseId: string) {
    if (offline) return;
    const now = new Date().toISOString();
    setCourses(old => old.map(view => view.course.id === courseId && view.session?.status !== "open" ? { ...view, session: { id: `demo-${courseId}-${now}`, status: "open", startedAt: now, endedAt: null, checks: { ...view.draftChecks }, students: mockRoster(view) } } : view));
    setUpdatedByCourse(old => ({ ...old, [courseId]: now }));
  }
  function end(courseId: string) {
    if (offline) return;
    const now = new Date().toISOString();
    setCourses(old => old.map(view => view.course.id === courseId && view.session?.status === "open" ? { ...view, session: { ...view.session, status: "closed", endedAt: now } } : view));
    setUpdatedByCourse(old => ({ ...old, [courseId]: now }));
  }
  function event(status: "present" | "flagged" | "failed", retry = false) {
    if (offline) return;
    const now = new Date().toISOString();
    setCourses(old => simulate(old, selectedCourseId, status, retry, now));
    setUpdatedByCourse(old => ({ ...old, [selectedCourseId]: now }));
  }
  return <main className={`${shared.page} ${theme === "dark" ? shared.dark : ""}`}>
    <details style={{ background:"#fff3cd", color:"#664d03", padding:"10px 20px", fontSize:13 }} aria-label="Development simulation controls">
      <summary style={{cursor:"pointer", textAlign:"center", fontWeight:600}}>Development preview · fictional data · Show simulation controls</summary>
      <div style={{display:"flex", flexWrap:"wrap", alignItems:"center", justifyContent:"center", gap:10, paddingTop:12}}>
      <button type="button" disabled={!isOpen || !pending || offline} onClick={() => event("present")}>Simulate check-in</button>
      <button type="button" disabled={!isOpen || !pending || offline} onClick={() => event("flagged")}>Simulate flag</button>
      <button type="button" disabled={!isOpen || !pending || offline} onClick={() => event("failed")}>Simulate failure</button>
      <button type="button" disabled={!isOpen || !hasException || offline} onClick={() => event("present", true)}>Simulate successful retry</button>
      <label><input type="checkbox" checked={auto} onChange={e => setAuto(e.target.checked)}/> Auto check-ins (4s)</label>
      <label><input type="checkbox" checked={offline} onChange={e => { setOffline(e.target.checked); if (!e.target.checked) { const now = new Date().toISOString(); setUpdatedByCourse(old => ({ ...old, [selectedCourseId]: now })); } }}/> Simulate disconnection</label>
      </div>
    </details>
    <header className={shared.header}>
      <div className={shared.brand}><span className={shared.brandMark}>SA</span><span>Secure Attendance System</span></div>
      <div className={shared.headerActions}><span className={shared.school}>UNB ATTENDANCE PORTAL</span><button type="button" className={shared.themeToggle} onClick={() => saveThemePreference(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? "Light mode" : "Dark mode"}</button></div>
    </header>
    <div className={`${shared.mainLayout} ${shared.dashboardLayout}`}>
    <ProfessorDashboard preview theme={theme} name="Test Professor" courses={courses} selectedCourseId={selectedCourseId} onSelectCourse={setSelectedCourseId} onChangeCheck={(id,key,value) => setCourses(old => old.map(view => view.course.id === id && view.session?.status !== "open" ? {...view,draftChecks:{...view.draftChecks,[key]:value}} : view))} onStartSession={start} onEndSession={end} onRefresh={id => { if (!offline) { const now = new Date().toISOString(); setUpdatedByCourse(old => ({ ...old, [id]: now })); } }} connection={offline?"stale":"current"} lastUpdated={updatedByCourse[selectedCourseId] ?? null} busy={offline} error={offline?"Simulated connection interruption. Session changes are temporarily disabled.":null}/>
    </div>
  </main>;
}
