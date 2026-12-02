
export type AttendanceStatus = "Present" | "Excused" | "Absent";
export type TicketAction = "approve" | "reject" | "correct";
export type Decision = { action: TicketAction; after: AttendanceStatus; reason: string; version: number };
export type AuditEntry = { reviewer: string; time: string; reason: string; before: AttendanceStatus; after: AttendanceStatus; action: TicketAction };
export type Ticket = {
  id: string; courseId: string; student: string; studentId: string; session: string;
  sessionDate: string; reason: string; automaticResult: string; attendance: AttendanceStatus;
  status: "open" | "approved" | "rejected" | "corrected"; version: number;
  absenceCount: number; audit: AuditEntry[];
};
export type TicketService = {
  list: () => Promise<Ticket[]>;
  decide: (ticketId: string, decision: Decision) => Promise<Ticket>;
};

// A future HTTP adapter should translate an already-decided/version-conflict response into this error.
export class TicketConflict extends Error {
  latest: Ticket;
  constructor(latest: Ticket) {
    super("Another reviewer already decided this ticket. The latest decision is shown; your action was not applied.");
    this.latest = latest;
  }
}

//Reject empty reasons and inconsistent actions before sending a decision.
export function decisionError(decision: Decision): string | null {
  if (!decision.reason.trim()) return "Write a reason for this decision.";
  if (decision.reason.trim().length > 1000) return "Keep the reason within 1,000 characters.";
  if (decision.action === "approve" && decision.after === "Absent") return "Approval must mark the student Present or Excused.";
  if (decision.action === "reject" && decision.after !== "Absent") return "Rejection must keep the record Absent.";
  return null;
}

