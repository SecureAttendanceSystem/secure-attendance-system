"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { localPath, type StudentAttendanceData, type StudentAttendanceService } from "@/lib/studentAttendance";
import styles from "@/app/page.module.css";

type Course = { id: string; code: string; title: string };
type Props = { section: "overview" | "history" | "device"; courses: Course[]; service?: StudentAttendanceService };
const statuses = { present: "Present", late: "Late", absent: "Absent", excused: "Excused", pending: "Pending", flagged: "Needs review", failed: "Verification failed" };
const limits = { unset: "No limit set", within: "Within limit", approaching: "Approaching limit", reached: "Limit reached", exceeded: "Limit exceeded" };

// Missing or invalid timestamps are unavailable, not an invented check-in time.
function date(value: string | null) {
  if (!value) return "—";
  const parsed = new Date(value);
  return Number.isNaN(parsed.getTime()) ? "Unavailable" : parsed.toLocaleString();
}

// Display only the signed-in student's API response; no browser cache or fictional fallback.
export default function StudentActivity({ section, courses, service }: Props) {
  const [data, setData] = useState<StudentAttendanceData | null>(null);
  const [loading, setLoading] = useState(Boolean(service));
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [status, setStatus] = useState("all");

  // Refresh after returning to the page and every 15 seconds, including approved corrections.
  useEffect(() => {
    if (!service) return;
    const controller = new AbortController();
    let cancelled = false;
    let running = false;
    async function load() {
      if (running || cancelled) return;
      running = true;
      try {
        const result = await service!.load(controller.signal);
        if (!cancelled) { setData(result); setError(""); }
      } catch (cause) {
        if (!cancelled) setError(cause instanceof Error ? cause.message : "Could not load your attendance.");
      } finally {
        running = false;
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    const timer = window.setInterval(() => void load(), 15000);
    window.addEventListener("focus", load);
    return () => { cancelled = true; controller.abort(); window.clearInterval(timer); window.removeEventListener("focus", load); };
  }, [service, revision]);

  // Course/term filters apply consistently to sessions, history and absence counts.
  const belongs = (id: string) => courses.some(course => course.id === id);
  const courseName = (id: string) => courses.find(course => course.id === id)?.code ?? "Course";
  const sessions = data?.activeSessions.filter(session => belongs(session.courseId)) ?? [];
  const history = data?.history.filter(record => belongs(record.courseId) && (status === "all" || record.status === status)) ?? [];
  const summaries = data?.summaries.filter(summary => belongs(summary.courseId)) ?? [];
  const ticketUrl = localPath(data?.ticketUrl ?? null);
  const deviceChangeUrl = localPath(data?.deviceChangeUrl ?? null);
  function refresh() { setLoading(true); setRevision(old => old + 1); }

  return <section className={styles.studentActivity} aria-label="Student attendance information">
    <div className={styles.sectionHeading}><h2>{section === "overview" ? "Attendance at a glance" : section === "history" ? "Attendance history" : "Registered device"}</h2>{service && <button type="button" onClick={refresh} disabled={loading}>Refresh attendance</button>}</div>
    {!service ? <>
      <p className={styles.studentNotice} role="status">{section === "device" ? "Approved-device information is not connected yet. Your device status is unavailable." : "Attendance information is not connected yet. Sessions, history and absence counts are unavailable."}</p>
      {section === "overview" && <div className={styles.studentSummaryGrid}>{["Open sessions", "Counted absences", "Absence limit status"].map(label => <article key={label}><strong>{label}</strong><p>Unavailable</p><small>Waiting for attendance information</small></article>)}</div>}
      {section === "history" && <div className={styles.studentTableWrap}><table className={styles.studentHistory}><caption>Your attendance records</caption><thead><tr><th scope="col">Course / session</th><th scope="col">Session date</th><th scope="col">Status</th><th scope="col">Checked in</th><th scope="col">Details</th></tr></thead><tbody><tr><td colSpan={5}>History is unavailable until the attendance API is connected.</td></tr></tbody></table></div>}
    </> : <>
      {loading && <p className={styles.studentNotice} role="status">Loading your attendance information…</p>}
      {error && <div className={styles.error} role="alert">{error} {data && "Previously loaded information below may be out of date."}<button type="button" disabled={loading} onClick={refresh}>Retry</button></div>}
      {data && <>
        {section === "overview" && <>
          <div className={styles.sectionHeading}><h3>Open attendance sessions</h3><span>{sessions.length} open</span></div>
          {sessions.length === 0 ? <p className={styles.studentNotice}>No open sessions for the selected courses.</p> : <div className={styles.studentSessionList}>{sessions.map(session => <article key={session.id}><div><strong>{courseName(session.courseId)} · {session.title}</strong><p>Opened {date(session.openedAt)}</p></div>{localPath(session.attendUrl) ? <Link href={localPath(session.attendUrl)!}>Attend session</Link> : <span>Check-in is not available yet</span>}</article>)}</div>}
          <h3>Absence counts</h3>
          {summaries.length === 0 ? <p className={styles.studentNotice}>No absence summaries available for the selected courses.</p> : <div className={styles.studentSummaryGrid}>{summaries.map(summary => <article key={summary.courseId}><strong>{courseName(summary.courseId)}</strong><p>{summary.countedAbsences} counted absences</p><small>{summary.absenceLimit === null ? "Limit not set" : `Allowed: ${summary.absenceLimit}`}</small><span className={styles.studentStatus} data-status={summary.limitStatus}>{limits[summary.limitStatus]}</span></article>)}</div>}
        </>}
        {section === "history" && <>
          <label className={styles.studentFilter}>Attendance status<select value={status} onChange={event => setStatus(event.target.value)}><option value="all">All statuses</option>{Object.entries(statuses).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
          {history.length === 0 ? <p className={styles.studentNotice}>No attendance records match your filters.</p> : <div className={styles.studentTableWrap}><table className={styles.studentHistory}><caption>Your attendance records for the selected courses</caption><thead><tr><th scope="col">Course / session</th><th scope="col">Session date</th><th scope="col">Status</th><th scope="col">Checked in</th><th scope="col">Details</th></tr></thead><tbody>{[...history].sort((a, b) => b.startsAt.localeCompare(a.startsAt)).map(record => <tr key={record.id}><td><strong>{courseName(record.courseId)}</strong><small>{record.session}</small></td><td>{date(record.startsAt)}</td><td><span className={styles.studentStatus} data-status={record.status}>{statuses[record.status]}</span></td><td>{date(record.checkedInAt)}</td><td>{record.note ?? "—"}{record.correctedAt && <small>Corrected {date(record.correctedAt)}</small>}</td></tr>)}</tbody></table></div>}
        </>}
        {section === "device" && (data.device ? <dl className={styles.studentDevice}><dt>Approved device</dt><dd>{data.device.name}</dd><dt>Approved on</dt><dd>{date(data.device.approvedAt)}</dd><dt>Last used</dt><dd>{date(data.device.lastUsedAt)}</dd></dl> : <p className={styles.studentNotice}>No approved device is registered to your account.</p>)}
      </>}
    </>}
    <div className={styles.studentActions}>{section === "device" ? (deviceChangeUrl ? <Link href={deviceChangeUrl}>Request device change</Link> : <span>Device-change requests are not available yet.</span>) : (ticketUrl ? <Link href={ticketUrl}>Open absence tickets</Link> : <span>Absence-ticket requests are not available yet.</span>)}</div>
  </section>;
}
