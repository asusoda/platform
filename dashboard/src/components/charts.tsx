// Small charts drawn as SVG.
import { useId, useState } from 'react';
import { compact } from '../lib/format';
import type { TrendDay } from '../lib/types';

const WIDTH = 300;
const HEIGHT = 72;
const GAP = 2;

// Bars of one value per day. The failed part of a day is drawn in red.
// Hover or focus shows the day and its value in place of the axis labels.
export function DailyBars({ days, unit, label }: { days: TrendDay[]; unit: string; label: string }) {
  const [active, setActive] = useState<number | null>(null);
  const id = useId();
  const max = Math.max(1, ...days.map((day) => day.value));
  const step = WIDTH / Math.max(1, days.length);
  const shown = active === null ? null : days[active];
  const total = days.reduce((sum, day) => sum + day.value, 0);

  return (
    <div>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        preserveAspectRatio="none"
        className="block h-18 w-full"
        role="img"
        aria-labelledby={`${id}-label`}
        onMouseLeave={() => setActive(null)}
      >
        <title id={`${id}-label`}>{`${label}: ${compact(total)} ${unit} in ${days.length} days`}</title>
        <line x1="0" x2={WIDTH} y1={HEIGHT - 0.5} y2={HEIGHT - 0.5} className="stroke-line" strokeWidth="1" />
        {days.map((day, index) => (
          <g
            key={day.date}
            onMouseEnter={() => setActive(index)}
            className={active !== null && active !== index ? 'opacity-40' : undefined}
          >
            {/* the see-through box takes the mouse over the whole column, also above a short bar */}
            <rect x={index * step} y="0" width={step} height={HEIGHT} fill="transparent" />
            <Bar day={day} max={max} left={index * step + GAP / 2} width={Math.max(1, step - GAP)} />
          </g>
        ))}
      </svg>
      <div className="mt-1.5 flex h-4 items-center justify-between text-[11px] text-muted tabular-nums">
        {shown ? (
          <span className="text-fg">
            {dayLabel(shown.date)}: {compact(shown.value)} {unit}
            {shown.failed ? <span className="text-bad"> ({compact(shown.failed)} failed)</span> : null}
          </span>
        ) : (
          <>
            <span>{days.length ? dayLabel(days[0].date) : ''}</span>
            <span>Today</span>
          </>
        )}
      </div>
    </div>
  );
}

// The failed part stands at the bottom, the rest of the day on top of it. A day with a value is at least 2 high.
function Bar({ day, max, left, width }: { day: TrendDay; max: number; left: number; width: number }) {
  if (!day.value) return null;
  const height = Math.max(2, (day.value / max) * (HEIGHT - 4));
  const failedHeight = (day.failed / day.value) * height;
  return (
    <>
      <rect x={left} y={HEIGHT - height} width={width} height={height - failedHeight} rx="1" className="fill-accent" />
      {failedHeight ? <rect x={left} y={HEIGHT - failedHeight} width={width} height={failedHeight} rx="1" className="fill-bad" /> : null}
    </>
  );
}

function dayLabel(date: string): string {
  return new Date(`${date}T00:00:00Z`).toLocaleDateString(undefined, { month: 'short', day: 'numeric', timeZone: 'UTC' });
}
