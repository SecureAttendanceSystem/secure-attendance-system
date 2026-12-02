"use client";

import { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";
import type { ClassSession } from "@/lib/useActiveSession";
import styles from "@/app/page.module.css";

type CheckInResult = {
  session_id: string;
  status: "present" | "flagged" | "failed";
  reason: string | null;
  checked_in_at: string;
};

const time = (iso: string) => new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });

/** Check in to the open session and show the signed-in student's result. The server runs every check. */
export default function CheckIn({ session }: { session: ClassSession }) {
  const path = `/courses/${encodeURIComponent(session.course_id)}/sessions/${encodeURIComponent(session.id)}/check-in`;
  // Keyed by session so a result from an earlier session is never shown for a new one.
  const [result, setResult] = useState<{ sessionId: string; value: CheckInResult | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ sessionId: string; message: string } | null>(null);

  // Load any earlier result, so a reload shows "checked in" instead of the button.
  useEffect(() => {
    let cancelled = false;
    apiFetch<CheckInResult | null>(path, { cache: "no-store" })
      .then(value => { if (!cancelled) setResult({ sessionId: session.id, value }); })
      .catch((cause: unknown) => {
        if (!cancelled) setError({ sessionId: session.id, message: cause instanceof Error ? cause.message : "Could not load your check-in." });
      });
    return () => { cancelled = true; };
  }, [path, session.id]);

  async function checkIn() {
    setBusy(true);
    setError(null);
    try {
      const value = await apiFetch<CheckInResult>(path, { method: "POST" });
      setResult({ sessionId: session.id, value });
    } catch (cause) {
      setError({ sessionId: session.id, message: cause instanceof Error ? cause.message : "Could not check in." });
      // A 409 can mean it was already recorded (another tab, a double tap): show what the server has.
      apiFetch<CheckInResult | null>(path, { cache: "no-store" })
        .then(value => setResult({ sessionId: session.id, value }))
        .catch(() => undefined);
    } finally {
      setBusy(false);
    }
  }

  const current = result?.sessionId === session.id ? result.value : undefined;
  const message = error?.sessionId === session.id ? error.message : "";

  if (current?.status === "present") {
    return <p role="status"><b>You&apos;re checked in.</b> Recorded at {time(current.checked_in_at)}.</p>;
  }
  return <div className={styles.checkIn}>
    {current?.status === "flagged" && <p role="status"><b>Your check-in was flagged for review.</b> {current.reason} You can try again.</p>}
    {current?.status === "failed" && <p role="status"><b>Your check-in didn&apos;t pass.</b> {current.reason} You can try again.</p>}
    {message && <p className={styles.error} role="alert">{message}</p>}
    <button className={styles.checkInButton} disabled={busy || current === undefined && !message} onClick={() => void checkIn()} type="button">
      {busy ? "Checking in…" : current ? "Try again" : "Check in"}
    </button>
  </div>;
}
