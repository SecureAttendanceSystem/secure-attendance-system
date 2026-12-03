// Frontend data contract only. Confirm endpoint names and fields with the API owners before wiring it up.
export type AttendanceRecord = {
  id: string; courseId: string; session: string; startsAt: string;
  status: "present" | "late" | "absent" | "excused" | "pending" | "flagged" | "failed";
  checkedInAt: string | null; note: string | null; correctedAt: string | null;
};
export type StudentAttendanceData = {
  activeSessions: { id: string; courseId: string; title: string; openedAt: string; attendUrl: string | null }[];
  history: AttendanceRecord[];
  // Counts and limit statuses come from the backend, never guessed from a partial history list.
  summaries: { courseId: string; countedAbsences: number; absenceLimit: number | null; limitStatus: "unset" | "within" | "approaching" | "reached" | "exceeded" }[];
  device: { name: string; approvedAt: string; lastUsedAt: string | null } | null;
  ticketUrl: string | null;
  deviceChangeUrl: string | null;
};
export type StudentAttendanceService = { load: (signal: AbortSignal) => Promise<StudentAttendanceData> };

// Accept only local application paths for future API-provided navigation.
export function localPath(value: string | null): string | null {
  if (!value || !value.startsWith("/") || value.startsWith("//") || /[\\\s\u0000-\u001f]/.test(value)) return null;
  return value;
}
