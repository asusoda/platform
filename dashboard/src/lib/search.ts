// The search box of a page: which rows match the text.

// Whether the texts of a row hold the search text, in any case. An empty search matches every row.
export function matchesSearch(search: string, texts: (string | null | undefined)[]): boolean {
  const wanted = search.trim().toLowerCase();
  return !wanted || texts.filter(Boolean).join(' ').toLowerCase().includes(wanted);
}
