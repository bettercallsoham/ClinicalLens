import type { ComponentProps } from "react";

import { cn } from "@/lib/utils";

const tones = {
  good: "bg-teal-50 text-teal-800 ring-teal-700/15",
  neutral: "bg-slate-100 text-slate-700 ring-slate-600/15",
  warn: "bg-amber-50 text-amber-900 ring-amber-700/20",
};

export function Badge({
  className, tone = "neutral", ...props
}: ComponentProps<"span"> & { tone?: keyof typeof tones }) {
  return <span className={cn("inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-xs font-semibold ring-1 ring-inset", tones[tone], className)} {...props} />;
}
