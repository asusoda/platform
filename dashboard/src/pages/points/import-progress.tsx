// A bar of the CSV rows that an import has done.

// total is null until the import has read the file.
export function ImportProgress({ done, total }: { done: number; total: number | null }) {
  const percent = total ? Math.min(100, Math.round((done / total) * 100)) : 0;
  return (
    <div className="space-y-1.5">
      <div
        className="h-1.5 overflow-hidden rounded-full bg-panel-2"
        role="progressbar"
        aria-label="Import progress"
        aria-valuemin={0}
        aria-valuemax={total ?? 0}
        aria-valuenow={done}
      >
        <div className="h-full rounded-full bg-fg transition-[width] duration-300" style={{ width: `${percent}%` }} />
      </div>
      <p className="text-xs text-muted tabular-nums">{total === null ? 'Waiting to start' : `${done} of ${total} rows`}</p>
    </div>
  );
}
