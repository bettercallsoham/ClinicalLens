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
    const palette = getComputedStyle(host);
    const ink = palette.getPropertyValue("--ink").trim();
    const neutral = palette.getPropertyValue("--data-neutral").trim();
    const brand = palette.getPropertyValue("--brand-deep").trim();
    const track = palette.getPropertyValue("--clinical-paper").trim();
    const displayFace = palette.getPropertyValue("--display-face").trim();
    const chart = init(host, undefined, { renderer: "canvas" });
    chart.setOption({
      animation: !window.matchMedia("(prefers-reduced-motion: reduce)").matches,
      animationDuration: 360,
      grid: { left: 111, right: 62, top: 8, bottom: 8 },
      tooltip: { trigger: "axis", axisPointer: { type: "shadow" }, renderMode: "richText" },
      xAxis: { type: "value", show: false, max: "dataMax" },
      yAxis: {
        type: "category", inverse: true,
        data: stages.slice(1).map((stage, index) => stageNames[index] ?? stage.label),
        axisLine: { show: false }, axisTick: { show: false },
        axisLabel: { color: neutral, fontSize: 12, margin: 10 },
      },
      series: [{
        type: "bar", barWidth: 15, showBackground: true,
        backgroundStyle: { color: track, borderRadius: 2 },
        label: {
          show: true, position: "right", color: ink, fontFamily: displayFace, fontSize: 14, fontWeight: 600,
          formatter: ({ value }: { value: unknown }) =>
            typeof value === "number" ? formatNumber(value) : "",
        },
        itemStyle: { borderRadius: 2 },
        data: stages.slice(1).map((stage, index) => ({
          value: stage.count,
          itemStyle: { color: index === stages.length - 2 ? brand : neutral },
        })),
      }],
    });
    const observer = new ResizeObserver(() => chart.resize());
    observer.observe(host);
    return () => { observer.disconnect(); chart.dispose(); };
  }, [stages]);

  if (included.every((stage) => stage.count === null)) {
    return <p className="rounded-xl bg-clinical-paper p-4 text-sm text-data-neutral">Cohort counts are withheld.</p>;
  }
  return (
    <div>
      <div ref={container} role="img" aria-label={label} className="h-52 w-full min-w-0 overflow-hidden" />
      {included.some((stage) => stage.count === null) && (
        <div className="mt-2 text-xs leading-relaxed text-data-neutral">
          {included.filter((stage) => stage.count === null).map((stage) => (
            <div key={stage.label}>{stage.label}: {stage.status === "ambiguous" ? "Birthday convention required" : "Suppressed"}</div>
          ))}
        </div>
      )}
    </div>
  );
}
