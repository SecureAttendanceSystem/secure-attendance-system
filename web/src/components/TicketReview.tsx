"use client";

import { useEffect, useState, type FormEvent } from "react";
import { decisionError, TicketConflict, type AttendanceStatus, type Ticket, type TicketAction, type TicketService } from "@/lib/tickets";
import styles from "./ProfessorDashboard.module.css";

type Course = { id: string; code: string; title: string };
const date = (value: string) => new Date(value).toLocaleString();

// A missing service means the API is not connected; never substitute fictional tickets.
export default function TicketReview({ courses, service }: { courses: Course[]; service?: TicketService }) {
  const [tickets, setTickets] = useState<Ticket[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [courseId, setCourseId] = useState("");
  const [filter, setFilter] = useState("open");
  const [loading, setLoading] = useState(Boolean(service));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

  // Refresh the ticket list and ignore responses after leaving the screen.
  useEffect(() => {
    if (!service) return;
    let cancelled = false;
    service.list().then(data => { if (!cancelled) { setTickets(data); setError(""); } })
      .catch((cause: unknown) => { if (!cancelled) setError(cause instanceof Error ? cause.message : "Could not load tickets."); })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [service, revision]);

  // UI ownership filtering is an extra safeguard, not a replacement for server authorization.
  const owned = tickets.filter(ticket => courses.some(course => course.id === ticket.courseId));
  const filtered = owned.filter(ticket => (!courseId || ticket.courseId === courseId) && (filter === "all" || (filter === "open" ? ticket.status === "open" : ticket.status !== "open")));
  const selected = owned.find(ticket => ticket.id === selectedId && (!courseId || ticket.courseId === courseId));
  const courseName = (id: string) => courses.find(course => course.id === id)?.code ?? "Course";
  function refresh() { setLoading(true); setError(""); setRevision(old => old + 1); }
  function replace(updated: Ticket) { setTickets(old => old.map(ticket => ticket.id === updated.id ? updated : ticket)); }

  return <section className={styles.panel} aria-labelledby="ticket-heading">
    <div className={styles.panelHeading}><div><h2 id="ticket-heading">Absence tickets</h2><p>Review absence requests and check-in exceptions for your courses.</p></div>{service && <button type="button" className={styles.secondary} onClick={refresh} disabled={loading || busy}>Refresh tickets</button>}</div>
    {!service ? <p className={styles.note} role="status">Ticket review is not connected yet. Requests and decision actions will be available when the ticket API is integrated.</p> : <>
      <div className={styles.ticketFilters}><label>Course<select disabled={busy} value={courseId} onChange={event => { setCourseId(event.target.value); setSelectedId(""); }}><option value="">All assigned courses</option>{courses.map(course => <option key={course.id} value={course.id}>{course.code} — {course.title}</option>)}</select></label><label>Ticket status<select disabled={busy} value={filter} onChange={event => setFilter(event.target.value)}><option value="open">Open</option><option value="decided">Decided</option><option value="all">All tickets</option></select></label></div>
      {loading && <p role="status" className={styles.note}>Loading tickets…</p>}
      {error && <div role="alert" className={styles.error}>{error} <button className={styles.secondary} type="button" onClick={refresh}>Retry</button></div>}
      {!loading && !error && <div className={styles.ticketWorkspace}>
        <div><p className={styles.update}>{filtered.length} matching tickets · {owned.filter(ticket => ticket.status === "open").length} open</p>
          {filtered.length === 0 ? <p className={styles.empty}>No tickets match these filters.</p> : <ul className={styles.ticketList}>{filtered.map(ticket => <li key={ticket.id}><button type="button" disabled={busy} aria-pressed={ticket.id === selectedId} onClick={() => setSelectedId(ticket.id)}><strong>{ticket.student}</strong><span>{courseName(ticket.courseId)} · {ticket.session}</span><small>{ticket.id} · {ticket.status}</small></button></li>)}</ul>}
        </div>
        {selected ? <TicketDetails key={selected.id} ticket={selected} course={courseName(selected.courseId)} service={service} onUpdate={replace} busy={busy} setBusy={setBusy} /> : <p className={styles.empty}>Select a ticket to review its details.</p>}
      </div>}
    </>}
  </section>;
}

// Each ticket gets its own decision form; decided records are read-only.
function TicketDetails({ ticket, course, service, onUpdate, busy, setBusy }: { ticket: Ticket; course: string; service: TicketService; onUpdate: (ticket: Ticket) => void; busy: boolean; setBusy: (busy: boolean) => void }) {
  const [action, setAction] = useState<TicketAction>("approve");
  const [after, setAfter] = useState<AttendanceStatus>("Excused");
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  // Use the adapter's returned record, count and history; do not invent an optimistic success.
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || ticket.status !== "open") return;
    const decision = { action, after, reason: reason.trim(), version: ticket.version };
    const invalid = decisionError(decision);
    if (invalid) { setError(invalid); return; }
    setBusy(true); setError(""); setMessage("");
    try {
      onUpdate(await service.decide(ticket.id, decision));
      setMessage("Decision applied. The record, count and ticket status below reflect the returned result.");
    } catch (cause) {
      if (cause instanceof TicketConflict) { onUpdate(cause.latest); setError(cause.message); }
      else setError(cause instanceof Error ? cause.message : "Could not submit the decision. Retry.");
    } finally { setBusy(false); }
  }

  return <article className={styles.ticketDetails} aria-label={`Ticket ${ticket.id}`}>
    <h3>{ticket.student} <span className={styles.pill}>{ticket.status}</span></h3>
    <dl className={styles.ticketFacts}><dt>Student ID</dt><dd>{ticket.studentId}</dd><dt>Session</dt><dd>{course} · {ticket.session}<br />{date(ticket.sessionDate)}</dd><dt>Student reason</dt><dd>{ticket.reason}</dd><dt>Automatic result</dt><dd>{ticket.automaticResult}</dd><dt>Current attendance</dt><dd>{ticket.attendance}</dd><dt>Counted absences</dt><dd>{ticket.absenceCount}</dd></dl>
    {error && <p role="alert" className={styles.error}>{error}</p>}
    {message && <p role="status" className={styles.note}>{message}</p>}
    {ticket.status === "open" ? <form onSubmit={submit} className={styles.ticketForm}>
      <fieldset disabled={busy}><legend>Review decision</legend>
        <label htmlFor="ticket-action">Action</label><select id="ticket-action" value={action} onChange={event => { const value = event.target.value as TicketAction; setAction(value); setAfter(value === "reject" ? "Absent" : "Excused"); setError(""); }}><option value="approve">Approve request</option><option value="reject">Reject request — keep Absent</option><option value="correct">Correct attendance record</option></select>
        <label htmlFor="ticket-result">Attendance after decision</label><select id="ticket-result" disabled={action === "reject"} value={after} onChange={event => setAfter(event.target.value as AttendanceStatus)}><option value="Present">Present</option><option value="Excused">Excused</option>{action !== "approve" && <option value="Absent">Absent</option>}</select>
        <label htmlFor="ticket-reason">Written reason (required)</label><textarea id="ticket-reason" rows={4} required maxLength={1000} value={reason} onChange={event => { setReason(event.target.value); setError(""); }} placeholder="Explain the evidence and why this decision is appropriate." />
        <small>{reason.length}/1,000 characters</small><p className={styles.note}>Before: {ticket.attendance} → After: {after}. The reviewer, time and reason must be recorded with the decision.</p>
        <button type="submit" className={styles.primary}>{busy ? "Submitting…" : "Confirm decision"}</button>
      </fieldset>
    </form> : <p role="status" className={styles.note}>This ticket has been decided and cannot be overwritten.</p>}
    <h4>Decision history</h4>
    {ticket.audit.length === 0 ? <p className={styles.note}>No decisions recorded.</p> : <ol className={styles.ticketHistory}>{ticket.audit.map((entry, index) => <li key={index}><strong>{entry.reviewer} · {entry.action}</strong><p>{date(entry.time)} · {entry.before} → {entry.after}</p><p>{entry.reason}</p></li>)}</ol>}
  </article>;
}
