import type { Rating, Severity } from "../api/types";
import { ragWord, word } from "../text";

export function RagBadge({ rating, large }: { rating: Rating | null; large?: boolean }) {
  if (!rating) return <span className="rag none">Not rated</span>;
  return <span className={`rag ${rating.toLowerCase()}${large ? " large" : ""}`}>{ragWord[rating]}</span>;
}

export function SeverityTag({ severity }: { severity: Severity }) {
  return <span className={`sev ${severity.toLowerCase()}`}>{word(severity)}</span>;
}
