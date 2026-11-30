import { notFound } from "next/navigation";
import ProfessorPreview from "@/mocks/ProfessorPreview";

export default function ProfessorPreviewPage() {
  if (process.env.NODE_ENV !== "development") notFound();
  return <ProfessorPreview />;
}
