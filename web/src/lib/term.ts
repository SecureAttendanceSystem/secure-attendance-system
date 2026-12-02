// Format stored values such as 2026FALL as a readable term label, e.g. "Fall 2026".
export function formatTerm(term: string) {
  const match = /^(\d{4})(FALL|WINTER|SUMMER)$/i.exec(term);
  return match ? `${match[2][0].toUpperCase()}${match[2].slice(1).toLowerCase()} ${match[1]}` : term;
}
