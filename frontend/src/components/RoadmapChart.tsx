import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import type { RoadmapData } from '@/lib/types';

const pct = (v: number) => `${Math.round(v * 100)}%`;

const tooltipStyle = {
  borderRadius: 14,
  border: '1px solid rgb(255 255 255 / 0.1)',
  background: '#1c1c1f',
  color: '#f3f3ef',
};

/** Body fat over the plan: the likely range (80%), the expected path, and the look's band. */
export function RoadmapChart({ roadmap, height = 240 }: { roadmap: RoadmapData; height?: number }) {
  const data = roadmap.path.map((p) => ({
    week: p.week,
    mid: +(p.body_fat * 100).toFixed(1),
    range: [+(p.body_fat_lo * 100).toFixed(1), +(p.body_fat_hi * 100).toFixed(1)] as [number, number],
    weight: p.weight,
  }));
  const lows = data.map((d) => d.range[0]);
  const highs = data.map((d) => d.range[1]);
  const band = roadmap.band ? roadmap.band.map((v) => v * 100) : null;
  const min = Math.floor(Math.min(...lows, band ? band[0] : 100) - 1);
  const max = Math.ceil(Math.max(...highs, band ? band[1] : 0) + 1);
  return (
    <div
      style={{ height }}
      role="img"
      aria-label={`Body fat from about ${pct(roadmap.path[0].body_fat)} now to about ${pct(roadmap.path[roadmap.path.length - 1].body_fat)} at week ${roadmap.weeks}.`}
    >
      <ResponsiveContainer width="100%" height="100%">
        <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: 0 }}>
          <CartesianGrid vertical={false} stroke="rgb(255 255 255 / 0.06)" />
          {band && (
            <ReferenceArea
              y1={band[0]}
              y2={band[1]}
              fill="#d4ff3a"
              fillOpacity={0.12}
              stroke="#d4ff3a"
              strokeOpacity={0.4}
              strokeDasharray="4 4"
            />
          )}
          <XAxis
            dataKey="week"
            tick={{ fill: '#9aa0a6', fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            tickFormatter={(w) => (w === 0 ? 'now' : `wk ${w}`)}
          />
          <YAxis
            domain={[min, max]}
            tick={{ fill: '#9aa0a6', fontSize: 12 }}
            tickLine={false}
            axisLine={false}
            unit="%"
            width={48}
          />
          <Tooltip
            contentStyle={tooltipStyle}
            itemStyle={{ color: '#f3f3ef', fontWeight: 700 }}
            labelFormatter={(w) => (w === 0 ? 'Now' : `Week ${w}`)}
            formatter={(value, name) =>
              name === 'range'
                ? [`${(value as number[])[0]}–${(value as number[])[1]}%`, 'Likely range']
                : [`${value}%`, 'Expected body fat']
            }
          />
          <Area dataKey="range" stroke="none" fill="#5b84ff" fillOpacity={0.25} isAnimationActive={false} />
          <Line dataKey="mid" stroke="#f3f3ef" strokeWidth={2.5} dot={false} isAnimationActive={false} />
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  );
}
