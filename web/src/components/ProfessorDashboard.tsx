"use client";

import { useState } from "react";
import type { ThemeMode } from "@/lib/theme";
import { formatTerm as term } from "@/lib/term";
import DashboardShell from "./DashboardShell";
import shared from "@/app/page.module.css";
import styles from "./ProfessorDashboard.module.css";

export type VerificationChecks = { face: boolean; qr: boolean; gps: boolean };
export type Course = { id: string; code: string; title: string; term: string; enrolled_count: number | null; attendanceRate: number | null };
export type Student = { id: string; name: string; status: "pending" | "present" | "flagged" | "failed"; checkedInAt: string | null; reason?: string };
export type Session = { id: string; status: "open" | "closed"; startedAt: string; endedAt: string | null; checks: VerificationChecks; students: Student[] };
export type RosterEntry = { id: string; name: string };
export type CourseView = { course: Course; draftChecks: VerificationChecks; session: Session | null; roster?: RosterEntry[]; rosterError?: string };
type Section = "courses" | "attendance" | "reports";
type Filter = "all" | Student["status"];
type Props = {
  name: string;
  courses: CourseView[];
  selectedCourseId: string;
  onSelectCourse: (id: string) => void;
  onChangeCheck: (courseId: string, key: keyof VerificationChecks, value: boolean) => void;
  onStartSession?: (courseId: string) => void;
  onEndSession?: (courseId: string) => void;
  onRefresh?: (courseId: string) => void;
  onReload?: () => void;
  theme: ThemeMode;
  preview?: boolean;
  loading?: boolean;
  courseLoadFailed?: boolean;
  onSignOut?: () => void;
  connection: "current" | "stale" | "loading";
  lastUpdated: string | null;
  busy?: boolean;
  error?: string | null;
  // Check-in results for the open session: while loading or failed, statuses are unknown.
  attendanceLoading?: boolean;
  attendanceError?: string | null;
};
const options = [
  { key: "face", label: "Face verification", description: "Match the student’s face to their enrolled profile.", icon: "face" },
  { key: "qr", label: "Rotating QR code", description: "Require the current class QR code.", icon: "qr" },
  { key: "gps", label: "Campus GPS", description: "Check campus location, not classroom location.", icon: "pin" },
] as const;
const labels = { pending: "Not checked in", present: "Present", flagged: "Flagged for review", failed: "Failed" } as const;
function time(value: string | null) { return value ? new Date(value).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" }) : "—"; }
function count(session: Session | null, status: Student["status"]) { return session?.students.filter(s => s.status === status).length ?? 0; }
function Icon({ name }: { name: string }) {
  const paths: Record<string, React.ReactNode> = {
    face: <><path d="M8 3H5a2 2 0 0 0-2 2v3m13-5h3a2 2 0 0 1 2 2v3M3 16v3a2 2 0 0 0 2 2h3m13-5v3a2 2 0 0 1-2 2h-3"/><path d="M9 10h.01M15 10h.01M9 15q3 3 6 0"/></>,
    qr: <><rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><path d="M14 14h3v3h4m-7 4v-4m7-3v1m0 6h-3"/></>,
    pin: <><path d="M20 10c0 6-8 11-8 11S4 16 4 10a8 8 0 1 1 16 0Z"/><circle cx="12" cy="10" r="2.5"/></>,
    users: <><circle cx="9" cy="8" r="3"/><path d="M3 20v-2a6 6 0 0 1 12 0v2m1-15a3 3 0 0 1 0 6m5 9v-2a5 5 0 0 0-4-5"/></>,
    live: <><circle cx="12" cy="12" r="2"/><path d="M6 6a8.5 8.5 0 0 0 0 12M18 6a8.5 8.5 0 0 1 0 12M3 3a13 13 0 0 0 0 18M21 3a13 13 0 0 1 0 18"/></>,
    search: <><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></>,
    sun: <><circle cx="12" cy="12" r="4"/><path d="M12 2v2m0 16v2M2 12h2m16 0h2M5 5l2 2m10 10 2 2M5 19l2-2M17 7l2-2"/></>,
    moon: <path d="M20 15A9 9 0 0 1 9 4a9 9 0 1 0 11 11Z"/>,
    chevron: <path d="m9 18 6-6-6-6"/>,
    check: <path d="m5 12 4 4L19 6"/>,
    refresh: <><path d="M20 7v5h-5M4 17v-5h5M5 9a8 8 0 0 1 13-4l2 3M4 16l2 3a8 8 0 0 0 13-4"/></>,
  };
  return <svg aria-hidden="true" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round">{paths[name]}</svg>;
}

export default function ProfessorDashboard({ name, courses, selectedCourseId, onSelectCourse, onChangeCheck, onStartSession, onEndSession, onRefresh, onSignOut, connection, lastUpdated, busy = false, error, theme, preview = false, loading = false, courseLoadFailed = false, onReload, attendanceLoading = false, attendanceError = null }: Props) {
  const [section, setSection] = useState<Section>("courses");
  const [query, setQuery] = useState("");
  const [selectedTerm, setSelectedTerm] = useState("All courses");
  const [filter, setFilter] = useState<Filter>("all");
  const [confirmEnd, setConfirmEnd] = useState<string | null>(null);
  const terms = [...new Set(courses.map(({ course }) => term(course.term)))];
  const activeTerm = terms.includes(selectedTerm) ? selectedTerm : "All courses";
  const visibleCourses = courses.filter(({ course }) => activeTerm === "All courses" || term(course.term) === activeTerm);
  const selected = (section === "courses" ? visibleCourses : courses).find(c => c.course.id === selectedCourseId);
  const session = selected?.session ?? null;
  const isOpen = session?.status === "open";
  const checks = isOpen ? session.checks : selected?.draftChecks;
  const present = count(session, "present");
  const flagged = count(session, "flagged");
  const failed = count(session, "failed");
  const pending = count(session, "pending");
  const rows = (session?.students ?? []).filter(s => (filter === "all" || filter === s.status) && `${s.name} ${s.id}`.toLowerCase().includes(query.trim().toLowerCase()));
  const regularRows = rows.filter(s => s.status === "present" || s.status === "pending");
  const exceptionRows = rows.filter(s => s.status === "failed" || s.status === "flagged");
  function select(id: string) { setQuery(""); setFilter("all"); setConfirmEnd(null); onSelectCourse(id); }
  function navigate(next: Section) { if (section !== "courses" && next === "courses") setSelectedTerm("All courses"); setSection(next); setConfirmEnd(null); }

  return <DashboardShell<Section> name={name} role="Professor" active={section}
    tabs={[{ id: "courses", label: "My courses" }, { id: "attendance", label: "Attendance" }, { id: "reports", label: "Reports" }]}
    onNavigate={navigate} onSignOut={onSignOut} busy={busy}
    className={`${styles.shell} ${theme === "dark" ? styles.dark : ""}`} contentClassName={styles.content}>
      <div className={shared.dashboardTitle}>
        <div><p className={shared.dashboardEyebrow}>PROFESSOR HOME</p>
          <h1>{section === "courses" ? `Welcome, ${name}.` : section === "attendance" ? "Attendance" : "Reports"}</h1>
          <p>{section === "courses" ? "Manage your assigned courses and attendance settings." : section === "attendance" ? "Monitor attendance and review check-ins." : "Review course summaries and attendance history."}</p>
        </div>
        {onReload && <button type="button" className={styles.secondary} disabled={loading || busy} onClick={onReload}><Icon name="refresh"/> Refresh data</button>}
      </div>
      {error && <div className={styles.error} role="alert">{error}</div>}
      {loading && <p role="status" className={styles.update}>Loading your courses and rosters…</p>}
      {!preview && <p className={styles.note} role="status">The checks you select are saved with the session when you start it.</p>}
      {section === "courses" && <div className={shared.dashboardGrid}>
        <section aria-label="My courses" className={shared.coursesSection}>
          <div className={shared.sectionHeading}><h2>My Courses</h2><span>{loading ? "Loading…" : courseLoadFailed ? "Unavailable" : `${visibleCourses.length} courses`}</span></div>
          <div className={shared.courseTabs} role="group" aria-label="Filter courses by term">
            {["All courses", ...terms].map(value => <button type="button" key={value} aria-pressed={activeTerm === value} className={activeTerm === value ? shared.selectedCourseTab : ""} onClick={() => {
              setSelectedTerm(value);
              const filtered = courses.filter(({ course }) => value === "All courses" || term(course.term) === value);
              if (!filtered.some(({ course }) => course.id === selectedCourseId)) select(filtered[0]?.course.id ?? "");
            }}>{value}</button>)}
          </div>
          {loading ? null : visibleCourses.length === 0 ? <p className={styles.empty}>{courseLoadFailed ? "Course data is unavailable. Try refreshing." : "No courses available for this term."}</p> :
            <div className={shared.courseCards}>{visibleCourses.map(({ course, session: itemSession }) => <button type="button" key={course.id}
              className={`${shared.courseCard} ${course.id === selectedCourseId ? shared.selectedCourse : ""}`}
              aria-pressed={course.id === selectedCourseId} onClick={() => select(course.id)}>
              <div className={`${shared.courseArt} ${shared.blue}`}><span>{itemSession?.status === "open" ? "LIVE" : "COURSE"}</span></div>
              <div className={shared.courseCardBody}><strong>{course.title}</strong><small>{course.code} · {term(course.term)}</small><small>{course.enrolled_count === null ? "Roster unavailable" : `${course.enrolled_count} students`}</small></div>
            </button>)}</div>}
        </section>
        <aside className={shared.dashboardSide}>
          <section className={shared.summaryCard}><div className={shared.sectionHeading}><h2>Course Summary</h2><span>{activeTerm}</span></div>
            <div className={shared.reportCards}><div><strong>{loading || courseLoadFailed ? "—" : visibleCourses.length}</strong><span>Courses</span></div></div>
          </section>
          {selected && <section className={shared.sideCard}><div className={shared.sectionHeading}><h2>Course overview</h2><span>{term(selected.course.term)}</span></div><p><b>Course</b> {selected.course.code}</p><p><b>Title</b> {selected.course.title}</p></section>}
        </aside>
      </div>}
      {selected && section === "attendance" && <div className={styles.courseSelector}><label htmlFor="selected-course">Course</label><select id="selected-course" value={selectedCourseId} onChange={e => select(e.target.value)}>{courses.map(({course}) => <option key={course.id} value={course.id}>{course.code} — {course.title}</option>)}</select></div>}
      {selected && section === "courses" && <section className={`${styles.panel} ${styles.setupPanel}`} aria-labelledby="session-heading">
        <div className={styles.panelHeading}><div><p className={styles.eyebrow}>{selected.course.code} · {term(selected.course.term)}</p><h2 id="session-heading">{selected.course.title}</h2><p>{selected.course.enrolled_count === null ? "Enrollment count unavailable" : `${selected.course.enrolled_count} enrolled students`}</p></div>{isOpen && <span className={`${styles.pill} ${styles.present}`}><span className={styles.liveDot}/> Attendance open</span>}</div>
        <div className={styles.workspace}>
          <div className={styles.settings}><h3>Check-in methods</h3>
            {options.map(option => <div className={styles.settingRow} key={option.key}><span className={styles.iconBox}><Icon name={option.icon}/></span><div className={styles.settingText}><b>{option.label}</b><small>{option.description}</small></div><button type="button" role="switch" aria-label={option.label} aria-checked={checks?.[option.key] ?? false} disabled={isOpen || busy} className={styles.switch} onClick={() => onChangeCheck(selected.course.id, option.key, !checks?.[option.key])}><span/></button><span className={styles.switchLabel}>{checks?.[option.key] ? "On" : "Off"}</span></div>)}
            <div className={styles.note}>{isOpen ? "You can change these settings after the session ends." : "Students must always sign in and have an open attendance session."}</div>
          </div>
          <aside className={styles.sessionSummary} aria-label="Attendance session"><h3>{isOpen ? "Attendance is open" : "Attendance session"}</h3><p>{isOpen ? `Opened at ${time(session.startedAt)}` : preview ? "Students can check in after you start the simulated session." : onStartSession ? "Students see the session as soon as you start it." : "Starting real attendance requires the new session API."}</p>
            {isOpen ? <button type="button" className={styles.primary} onClick={() => navigate("attendance")}>View live attendance <Icon name="chevron"/></button> : <button type="button" className={styles.primary} disabled={busy || !onStartSession} onClick={() => { if (onStartSession) { onStartSession(selected.course.id); navigate("attendance"); } }}>Start attendance <Icon name="chevron"/></button>}
            {!isOpen && session && <button type="button" className={styles.secondary} onClick={() => navigate("attendance")}>View last session</button>}
          </aside>
        </div>
      </section>}
      {!preview && selected && section === "courses" && !loading && <section className={styles.panel} aria-label="Enrolled students">
        <div className={styles.panelHeading}><div><h2>Class roster</h2><p>{selected.course.code} · enrolled students, not attendance records.</p></div></div>
        {selected.rosterError ? <p role="alert" className={styles.error}>{selected.rosterError}</p> : selected.roster?.length ?
          <div className={styles.tableScroll}><table className={styles.table}><thead><tr><th scope="col">Student name</th></tr></thead><tbody>{selected.roster.map(student => <tr key={student.id}><td>{student.name}</td></tr>)}</tbody></table></div> :
          <p className={styles.empty}>{selected.roster ? "No students enrolled." : "Roster unavailable."}</p>}
      </section>}
      {selected && section === "attendance" && <section className={styles.panel} aria-labelledby="attendance-heading">
        <div className={styles.panelHeading}><div><h2 id="attendance-heading">{selected.course.code} · {isOpen ? "Live attendance" : session ? "Last session" : "No session yet"}</h2><p>{isOpen ? `Opened at ${time(session.startedAt)}` : session ? `Ended at ${time(session.endedAt)}` : preview ? "Start attendance from My courses." : "The new session API has not been integrated."}</p></div><div className={styles.refreshGroup}>{isOpen ? <><span role="status" className={`${styles.pill} ${connection === "current" ? styles.present : styles.flagged}`}>{connection === "current" ? "Live" : connection === "stale" ? "Connection lost" : "Refreshing"}</span><button type="button" className={styles.secondary} disabled={busy || connection === "loading"} onClick={() => onRefresh?.(selected.course.id)}><Icon name="refresh"/> Refresh</button><button type="button" className={styles.danger} disabled={busy} onClick={() => setConfirmEnd(selected.course.id)}>End session</button></> : <button type="button" className={styles.primary} onClick={() => navigate("courses")}>{preview ? "Take attendance" : "View course settings"}</button>}</div></div>
        {isOpen && confirmEnd === selected.course.id && <div className={styles.endConfirm} role="group" aria-label="Confirm end session"><p>End this session? Students will no longer be able to check in.</p><button type="button" className={styles.danger} disabled={busy} onClick={() => { onEndSession?.(selected.course.id); setConfirmEnd(null); }}>Confirm end</button><button type="button" className={styles.secondary} onClick={() => setConfirmEnd(null)}>Cancel</button></div>}
        {session && <p className={styles.note}>Required checks: Sign-in, open session{options.filter(option => session.checks[option.key]).map(option => `, ${option.label}`).join("")}.</p>}
        {isOpen && <p className={styles.update}>Last updated: {time(lastUpdated)}</p>}
        {isOpen && connection === "stale" && <p className={styles.warning} role="status">Connection interrupted. These results may be out of date. Refresh after reconnecting.</p>}
        {session && attendanceError ? <div className={styles.error} role="alert"><p>Couldn&apos;t load check-ins: {attendanceError} Student statuses are unknown until they load.</p><button type="button" className={styles.secondary} disabled={busy} onClick={() => onRefresh?.(selected.course.id)}><Icon name="refresh"/> Retry</button></div>
        : session && attendanceLoading ? <p className={styles.update} role="status">Loading check-ins…</p>
        : session ? <>
          <div className={styles.attendanceStats}>{[{key:"present", label:"Present", value:present},{key:"pending", label:isOpen?"Not checked in":"No check-in", value:pending},{key:"flagged",label:"Flagged",value:flagged},{key:"failed",label:"Failed",value:failed}].map(s=><div key={s.key}><b className={styles[s.key as Student["status"]]}>{s.value}</b><small>{s.label}</small></div>)}</div>
          <div className={styles.tableTools}><label className={styles.search}><Icon name="search"/><input aria-label="Search students" placeholder="Search students" value={query} onChange={e=>setQuery(e.target.value)}/></label><select aria-label="Filter by attendance status" value={filter} onChange={e=>setFilter(e.target.value as Filter)}><option value="all">All statuses</option>{Object.entries(labels).map(([value,label])=><option key={value} value={value}>{value === "pending" && !isOpen ? "No successful check-in" : label}</option>)}</select></div>
          <div className={styles.tableScroll}><table className={styles.table}><thead><tr><th scope="col">Student</th><th scope="col">Status</th><th scope="col">Check-in time</th><th scope="col">Details</th></tr></thead>{[{label:"Needs attention",items:exceptionRows},{label:"Class roster",items:regularRows}].filter(group=>group.items.length>0).map(group=><tbody key={group.label}><tr className={styles.groupRow}><th colSpan={4} scope="rowgroup">{group.label} ({group.items.length})</th></tr>{group.items.map(s=><tr key={s.id}><td><b>{s.name}</b><small>{s.id}</small></td><td><span className={`${styles.pill} ${styles[s.status]}`}>{s.status === "pending" && !isOpen ? "No check-in" : labels[s.status]}</span></td><td>{time(s.checkedInAt)}</td><td>{s.reason ?? (s.status === "present" ? "Required checks passed" : "—")}</td></tr>)}</tbody>)}</table>{rows.length===0&&<p className={styles.empty}>No students match your filters.</p>}</div><p className={styles.update}>Showing {rows.length} of {session.students.length} students. Failed and flagged students are not counted as present.</p>
        </> : <p className={styles.empty}>{preview ? "No attendance records yet." : "Attendance records are unavailable until the session API is integrated."}</p>}
      </section>}
      {section === "reports" && <section className={styles.panel}><div className={styles.panelHeading}><div><h2>Course summaries</h2><p>{preview ? "Historical attendance rates and results from the latest session." : "Real enrollment totals. Attendance history is not available yet."}</p></div></div><div className={styles.tableScroll}><table className={styles.table}><thead><tr><th scope="col">Course</th><th scope="col">Enrollments</th><th scope="col">Historical attendance</th><th scope="col">Latest session</th></tr></thead><tbody>{courses.map(({course,session:s})=><tr key={course.id}><td><b>{course.code}</b><small>{course.title}</small></td><td>{course.enrolled_count ?? "—"}</td><td>{course.attendanceRate===null?"—":`${course.attendanceRate}%`}</td><td>{s ? `${count(s,"present")} present · ${s.status === "open" ? "Open" : "Ended"}` : preview ? "No session" : "Unavailable"}</td></tr>)}</tbody></table></div>{courses.length===0 && !loading && <p className={styles.empty}>{courseLoadFailed ? "Course data is unavailable. Try refreshing." : "No courses available."}</p>}</section>}
      {!selected && section === "attendance" && <p className={styles.empty}>No course selected.</p>}
  </DashboardShell>;
}
