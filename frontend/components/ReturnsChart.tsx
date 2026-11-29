"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { ChartData } from "../lib/workflow";

type ReturnsChartProps = {
  chart: ChartData;
};

export function ReturnsChart({ chart }: ReturnsChartProps) {
  return (
    <section className="mt-4 rounded-xl border border-cyan-500/20 bg-slate-950/70 p-4">
      <h3 className="font-semibold text-cyan-300">
        {chart.title}
      </h3>

      <p className="mt-1 text-sm text-slate-400">
        Gesamt: {chart.total} Rückgaben · Zeitraum: {chart.days} Tage
      </p>

      {chart.points.length === 0 ? (
        <p className="mt-4 text-sm text-slate-400">
          Keine Rückgaben im ausgewählten Zeitraum.
        </p>
      ) : (
        <div className="mt-5 h-64 w-full">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={chart.points}
              margin={{ top: 10, right: 12, left: 0, bottom: 8 }}
            >
              <CartesianGrid
                stroke="#334155"
                strokeDasharray="3 3"
                vertical={false}
              />

              <XAxis
                dataKey="label"
                tick={{ fill: "#cbd5e1", fontSize: 11 }}
                interval={0}
              />

              <YAxis
                allowDecimals={false}
                tick={{ fill: "#cbd5e1", fontSize: 12 }}
              />

              <Tooltip />

              <Bar
                dataKey="value"
                name="Rückgaben"
                fill="#22d3ee"
                radius={[5, 5, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
