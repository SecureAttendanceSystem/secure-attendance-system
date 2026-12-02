"use client";

import { useCallback, useEffect, useState } from "react";
import type { RealtimeChannel } from "@supabase/supabase-js";
import { apiFetch } from "@/lib/api";
import { getSupabase } from "@/lib/supabase";

export type ClassSession = {
  id: string;
  course_id: string;
  status: "scheduled" | "active" | "ended" | "cancelled";
  actual_start: string | null;
  actual_end: string | null;
  required_checks: ("face" | "qr" | "gps")[];
};

// "loading" until the first fetch, "live" while subscribed, "stale" if Realtime dropped.
export type SessionConnection = "loading" | "live" | "stale";

type State = { courseId: string; session: ClassSession | null | undefined; connection: SessionConnection; error: string };

const EVENTS = ["session_started", "session_ended"] as const;

/**
 * The open attendance session for a course, kept current through Supabase Realtime.
 *
 * The backend broadcasts on the private channel `course:{id}` whenever a session
 * starts or ends. Events are only a nudge: the hook always reloads from the API,
 * which stays the source of truth, and also reloads after every (re)subscribe so
 * nothing missed while offline is lost.
 */
export function useActiveSession(courseId: string | null | undefined) {
  const [state, setState] = useState<State>({ courseId: "", session: undefined, connection: "loading", error: "" });
  const [revision, setRevision] = useState(0);
  const refresh = useCallback(() => setRevision(old => old + 1), []);

  // Reload from the API whenever asked (initial load, an event, a resubscribe or refresh()).
  useEffect(() => {
    if (!courseId) return;
    let cancelled = false;
    apiFetch<ClassSession | null>(`/courses/${encodeURIComponent(courseId)}/sessions/active`, { cache: "no-store" })
      .then(session => { if (!cancelled) setState(old => ({ ...old, courseId, session, error: "" })); })
      .catch((cause: unknown) => {
        // Clear the session too: what we held may belong to the previously selected course.
        if (!cancelled) setState(old => ({ ...old, courseId, session: undefined, error: cause instanceof Error ? cause.message : "Could not load the attendance session." }));
      });
    return () => { cancelled = true; };
  }, [courseId, revision]);

  // Listen for the backend's broadcasts on this course's private channel.
  useEffect(() => {
    const supabase = getSupabase();
    if (!courseId || !supabase) return;
    let cancelled = false;
    let channel: RealtimeChannel | null = null;

    void (async () => {
      // Private channels are authorised with the signed-in user's token.
      await supabase.realtime.setAuth();
      if (cancelled) return;
      channel = supabase.channel(`course:${courseId}`, { config: { private: true } });
      for (const event of EVENTS) channel.on("broadcast", { event }, refresh);
      channel.subscribe(status => {
        if (cancelled) return;
        if (status === "SUBSCRIBED") {
          setState(old => ({ ...old, connection: "live" }));
          refresh();
        } else if (status === "CHANNEL_ERROR" || status === "TIMED_OUT" || status === "CLOSED") {
          setState(old => ({ ...old, connection: "stale" }));
        }
      });
    })();

    return () => {
      cancelled = true;
      if (channel) void supabase.removeChannel(channel);
    };
  }, [courseId, refresh]);

  // Ignore anything still held from a previously selected course.
  const current = courseId && state.courseId === courseId;
  return {
    session: current ? state.session : undefined,
    connection: current ? state.connection : ("loading" as SessionConnection),
    error: current ? state.error : "",
    refresh,
  };
}
