"use client";

import { useEffect, useState } from "react";
import ProfessorDashboard, { type CourseView, type RosterEntry, type Student, type VerificationChecks } from "./ProfessorDashboard";
import { apiFetch } from "@/lib/api";
import { useActiveSession } from "@/lib/useActiveSession";
import type { ThemeMode } from "@/lib/theme";

type ApiCourse = { id: string; code: string; title: string; term: string };
type ApiRosterStudent = { id: string; full_name: string; email: string; enrolled_at: string };
type ApiAttendanceEntry = { student_id: string; full_name: string; checked_in_at: string; reason: string | null };
type ApiAttendance = { present: ApiAttendanceEntry[]; flagged: ApiAttendanceEntry[]; failed: ApiAttendanceEntry[] };
type Props = { name: string; theme: ThemeMode; onSignOut: () => void; signingOut: boolean; signOutError: string };

// Match the existing preview defaults. These are local drafts, not server policy.
const defaultChecks: VerificationChecks = { face: true, qr: true, gps: false };

// Everyone on the roster, with their check-in result if they have one.
function mergeRoster(roster: RosterEntry[], list: ApiAttendance | null): Student[] {
  const results = new Map<string, Student>();
  for (const status of ["present", "flagged", "failed"] as const) {
    for (const entry of list?.[status] ?? []) {
      results.set(entry.student_id, { id: entry.student_id, name: entry.full_name, status, checkedInAt: entry.checked_in_at, reason: entry.reason ?? undefined });
    }
  }
  const students = roster.map(student => results.get(student.id) ?? { ...student, status: "pending" as const, checkedInAt: null });
  // Keep anyone who checked in but has since left the roster.
  for (const [id, student] of results) if (!roster.some(entry => entry.id === id)) students.push(student);
  return students;
}

export default function ProfessorPortal({ name, theme, onSignOut, signingOut, signOutError }: Props) {
  const [courses, setCourses] = useState<CourseView[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [drafts, setDrafts] = useState<Record<string, VerificationChecks>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);
  const [actionBusy, setActionBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  const active = useActiveSession(selectedId || null);
  const [attendance, setAttendance] = useState<{ sessionId: string; list: ApiAttendance } | null>(null);
  const [attendanceError, setAttendanceError] = useState<{ sessionId: string; message: string } | null>(null);
  const [attendanceRevision, setAttendanceRevision] = useState(0);

  useEffect(() => {
    let cancelled = false;
    const controller = new AbortController();
    async function load() {
      try {
        const assigned = await apiFetch<ApiCourse[]>("/courses", { signal: controller.signal, cache: "no-store" });
        if (cancelled) return;
        const views = await Promise.all(assigned.map(async (course): Promise<CourseView> => {
          try {
            const roster = await apiFetch<ApiRosterStudent[]>(`/courses/${encodeURIComponent(course.id)}/students`, { signal: controller.signal, cache: "no-store" });
            return {
              course: { ...course, enrolled_count: roster.length, attendanceRate: null },
              draftChecks: { ...defaultChecks }, session: null,
              roster: roster.map(student => ({ id: student.id, name: student.full_name })),
            };
          } catch {
            return {
              course: { ...course, enrolled_count: null, attendanceRate: null },
              draftChecks: { ...defaultChecks }, session: null,
              rosterError: "Could not load this class roster. Refresh data to retry.",
            };
          }
        }));
        if (cancelled) return;
        setCourses(views);
        setSelectedId(old => views.some(view => view.course.id === old) ? old : views[0]?.course.id ?? "");
        setError("");
      } catch (cause) {
        if (!cancelled) {
          setCourses([]);
          setSelectedId("");
          setError(cause instanceof Error ? cause.message : "Could not load assigned courses.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => { cancelled = true; controller.abort(); };
  }, [revision]);

  // Load who has checked in to the open session; reloads with the session and on Refresh.
  const openSessionId = active.session?.id ?? "";
  useEffect(() => {
    if (!selectedId || !openSessionId) return;
    let cancelled = false;
    apiFetch<ApiAttendance>(`/courses/${encodeURIComponent(selectedId)}/sessions/${encodeURIComponent(openSessionId)}/attendance`, { cache: "no-store" })
      .then(list => {
        if (cancelled) return;
        setAttendance({ sessionId: openSessionId, list });
        setAttendanceError(null);
      })
      // Don't fall back to an empty list: that would show every student as not checked in.
      .catch((cause: unknown) => {
        if (!cancelled) setAttendanceError({ sessionId: openSessionId, message: cause instanceof Error ? cause.message : "Could not load check-ins." });
      });
    return () => { cancelled = true; };
  }, [selectedId, openSessionId, attendanceRevision]);

  // Start or end through the API; the Realtime broadcast that follows refreshes `active`.
  async function changeSession(path: string, body?: object) {
    setActionBusy(true);
    setActionError("");
    try {
      await apiFetch(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
    } catch (cause) {
      setActionError(cause instanceof Error ? cause.message : "Could not update the attendance session.");
    } finally {
      setActionBusy(false);
      active.refresh();
    }
  }

  function startSession(courseId: string) {
    const checks = drafts[courseId] ?? defaultChecks;
    const requiredChecks = (Object.keys(checks) as (keyof VerificationChecks)[]).filter(key => checks[key]);
    void changeSession(`/courses/${encodeURIComponent(courseId)}/sessions`, { required_checks: requiredChecks });
  }

  const views = courses.map((view): CourseView => {
    const draftChecks = drafts[view.course.id] ?? view.draftChecks;
    const open = view.course.id === selectedId ? active.session : null;
    const list = open && attendance?.sessionId === open.id ? attendance.list : null;
    return {
      ...view, draftChecks,
      session: open ? {
        id: open.id, status: "open", startedAt: open.actual_start ?? new Date().toISOString(), endedAt: null,
        checks: { face: open.required_checks.includes("face"), qr: open.required_checks.includes("qr"), gps: open.required_checks.includes("gps") },
        students: mergeRoster(view.roster ?? [], list),
      } : null,
    };
  });
  const connection = active.connection === "live" ? "current" : active.connection;
  const currentAttendanceError = openSessionId && attendanceError?.sessionId === openSessionId ? attendanceError.message : null;
  const attendanceLoading = Boolean(openSessionId) && !currentAttendanceError && attendance?.sessionId !== openSessionId;
  return <ProfessorDashboard name={name} theme={theme} courses={views} selectedCourseId={selectedId}
    onSelectCourse={setSelectedId} onSignOut={onSignOut} busy={signingOut || loading || actionBusy} loading={loading} courseLoadFailed={Boolean(error)}
    onStartSession={startSession}
    onEndSession={id => { if (active.session) void changeSession(`/courses/${encodeURIComponent(id)}/sessions/${encodeURIComponent(active.session.id)}/end`); }}
    onRefresh={() => { active.refresh(); setAttendanceRevision(old => old + 1); }}
    onChangeCheck={(id, key, value) => setDrafts(old => ({ ...old, [id]: { ...(old[id] ?? defaultChecks), [key]: value } }))}
    onReload={() => { setLoading(true); setError(""); setRevision(old => old + 1); }}
    attendanceLoading={attendanceLoading} attendanceError={currentAttendanceError}
    connection={connection} lastUpdated={null} error={signOutError || error || actionError || active.error || null} />;
}
