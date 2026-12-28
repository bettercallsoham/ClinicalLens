import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const tones = {
  good: "bg-verified-tint text-signal-verified ring-signal-verified/25",
  neutral: "bg-clinical-paper text-data-neutral ring-hairline",
  warn: "bg-caution-tint text-caution-ink ring-signal-caution/35",
};

export function Badge({
  className, tone = "neutral", ...props
}: ComponentProps<"span"> & { tone?: keyof typeof tones }) {
  return <span className={cn("inline-flex items-center gap-1.5 rounded-sm px-2.5 py-1 text-xs font-semibold ring-1 ring-inset", tones[tone], className)} {...props} />;
}
