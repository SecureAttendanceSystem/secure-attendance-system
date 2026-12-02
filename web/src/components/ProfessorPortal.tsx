"use client";

import { useEffect, useState } from "react";
import ProfessorDashboard, { type CourseView, type VerificationChecks } from "./ProfessorDashboard";
import { apiFetch } from "@/lib/api";
import type { ThemeMode } from "@/lib/theme";

type ApiCourse = { id: string; code: string; title: string; term: string };
type ApiRosterStudent = { id: string; full_name: string; email: string; enrolled_at: string };
type Props = { name: string; theme: ThemeMode; onSignOut: () => void; signingOut: boolean; signOutError: string };

// Match the existing preview defaults. These are local drafts, not server policy.
const defaultChecks: VerificationChecks = { face: true, qr: true, gps: false };

export default function ProfessorPortal({ name, theme, onSignOut, signingOut, signOutError }: Props) {
  const [courses, setCourses] = useState<CourseView[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [drafts, setDrafts] = useState<Record<string, VerificationChecks>>({});
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [revision, setRevision] = useState(0);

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

  const views = courses.map(view => ({ ...view, draftChecks: drafts[view.course.id] ?? view.draftChecks }));
  return <ProfessorDashboard name={name} theme={theme} courses={views} selectedCourseId={selectedId}
    onSelectCourse={setSelectedId} onSignOut={onSignOut} busy={signingOut || loading} loading={loading} courseLoadFailed={Boolean(error)}
    onChangeCheck={(id, key, value) => setDrafts(old => ({ ...old, [id]: { ...(old[id] ?? defaultChecks), [key]: value } }))}
    onReload={() => { setLoading(true); setError(""); setRevision(old => old + 1); }}
    connection="current" lastUpdated={null} error={signOutError || error || null} />;
}
