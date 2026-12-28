"use client";

import { BarChart } from "echarts/charts";
import { GridComponent, TooltipComponent } from "echarts/components";
import { init, use } from "echarts/core";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";

import type { CohortStage } from "@/lib/report";
import { formatNumber } from "@/lib/utils";

use([BarChart, GridComponent, TooltipComponent, CanvasRenderer]);

const stageNames = ["Type 2 diabetes", "Dated metformin", "Age 18+", "Later HbA1c", "Qualified"];

export function CohortChart({ stages }: { stages: CohortStage[] }) {
  const container = useRef<HTMLDivElement>(null);
  const included = stages.slice(1);
  const label = included.map((stage, index) =>
    (stageNames[index] ?? stage.label) + ": " + (stage.count ?? stage.status),
  ).join("; ");

  useEffect(() => {
    if (!container.current) return;
    const host = container.current;
    const chart = init(host, undefined, { renderer: "canvas" });
    chart.setOption({
      animationDuration: 420,
      grid: { left: 111, right: 62, top: 8, bottom: 8 },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, renderMode: "richText" },
      xAxis: { type: "value", show: false, max: "dataMax" },
      yAxis: {
        type: "category", inverse: true,
        data: stages.slice(1).map((stage, index) => stageNames[index] ?? stage.label),
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: "#334155", fontSize: 12, margin: 10 },
      },
      series: [{
        type: "bar", barWidth: 15, showBackground: true,
        backgroundStyle: { color: "#edf2f7", borderRadius: 8 },
        label: {
          show: true, position: "right", color: "#0f172a", fontSize: 12, fontWeight: 600,
          formatter: ({ value }: { value: unknown }) =>
            typeof value === "number" ? formatNumber(value) : "",
        },
        itemStyle: { borderRadius: 8 },
        data: stages.slice(1).map((stage, index) => ({
          value: stage.count,
          itemStyle: { color: index === stages.length - 2 ? "#0f766e" : "#6086be" },
        })),
      }],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(host);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [stages]);

  if (included.every((stage) => stage.count === null)) {
    return <p className="rounded-xl bg-slate-50 p-4 text-sm text-slate-600">Cohort counts are withheld.</p>;
  }
  return (
    <div>
      <div ref={container} role="img" aria-label={label} className="h-52 w-full min-w-0 overflow-hidden" />
      {included.some((stage) => stage.count === null) && (
        <div className="mt-2 text-xs leading-relaxed text-slate-600">
          {included.filter((stage) => stage.count === null).map((stage) => (
            <div key={stage.label}>{stage.label}: {stage.status === "ambiguous" ? "Birthday convention required" : "Suppressed"}</div>
          ))}
        </div>
      )}
    </div>
  );
}
