"use client";

import { ArrowUpRight, FlaskConical, LoaderCircle, LockKeyhole, Search } from "lucide-react";
import { type FormEvent, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { cn, formatNumber } from "@/lib/utils";

const categories = ["diagnosis", "drug", "lab"] as const;
type Kind = typeof categories[number];
type Result = {
  kind: "success" | "suppressed" | "error";
  count?: number;
  message?: string;
};
const names = { diagnosis: "Diagnosis", drug: "Drug", lab: "Lab value" };
const inputClass = "mt-1.5 min-h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm text-slate-900 outline-none transition focus:border-teal-600 focus:ring-2 focus:ring-teal-600/20";

export function QueryPanel({ minimum }: { minimum: number }) {
  const [kind, setKind] = useState<Kind>("diagnosis");
  const [pending, setPending] = useState(false);
  const [result, setResult] = useState<Result>();
  const active = useRef<AbortController>(null);

  function select(next: Kind) {
    active.current?.abort();
    setPending(false);
    setResult(undefined);
    setKind(next);
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const payload = Object.fromEntries([...data].map(([key, value]) => [key, String(value).trim()]));
    const controller = new AbortController();
    active.current?.abort();
    active.current = controller;
    setPending(true);
    setResult(undefined);
    try {
      const response = await fetch("/api/query", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ kind, ...payload }),
        signal: controller.signal,
      });
      const data = await response.json();
      if (response.status === 403) {
        setResult({ kind: "suppressed", message: "This query is below the minimum cohort size." });
      } else if (response.ok && typeof data.count === "number") {
        setResult({ kind: "success", count: data.count });
      } else {
        setResult({ kind: "error", message: data.detail ?? "Could not run the query." });
      }
    } catch {
      if (!controller.signal.aborted) {
        setResult({ kind: "error", message: "Could not reach the local Query API." });
      }
    } finally {
      if (!controller.signal.aborted) setPending(false);
    }
  }

  return (
    <Card id="query" className="scroll-mt-6">
      <CardHeader className="flex items-start justify-between gap-3">
        <div>
          <CardTitle className="flex items-center gap-2"><FlaskConical size={19} className="text-teal-700" /> Query lab</CardTitle>
          <p className="mt-1 text-sm text-slate-600">Count distinct patients in the API’s protected snapshot.</p>
        </div>
        <Badge className="shrink-0"><LockKeyhole size={12} /> Minimum {minimum}</Badge>
      </CardHeader>
      <CardContent>
        <div className="mb-5 inline-flex max-w-full flex-wrap gap-1 rounded-xl bg-slate-100 p-1" aria-label="Query type">
          {categories.map((category) => (
            <button
              key={category} type="button" aria-pressed={kind === category}
              onClick={() => select(category)}
              className={cn("rounded-lg px-3 py-2 text-sm font-medium text-slate-600 focus-visible:outline-teal-700", kind === category && "bg-white text-teal-800 shadow-sm")}
            >
              {names[category]}
            </button>
          ))}
        </div>
        <form onSubmit={submit} className="space-y-4">
          <div key={kind} className={cn("grid gap-3", kind === "lab" && "grid-cols-2")}>
            {kind === "diagnosis" && (
              <label className="text-sm font-semibold text-slate-700">SNOMED code
                <input name="code" defaultValue="44054006" maxLength={18} required className={inputClass} />
              </label>
            )}
            {kind === "drug" && (
              <label className="text-sm font-semibold text-slate-700">RxNorm code or metformin
                <input name="drug" defaultValue="metformin" maxLength={9} required className={inputClass} />
              </label>
            )}
            {kind === "lab" && <>
              <label className="text-sm font-semibold text-slate-700">LOINC code
                <input name="code" defaultValue="4548-4" maxLength={9} required className={inputClass} />
              </label>
              <label className="text-sm font-semibold text-slate-700">Unit
                <input name="unit" defaultValue="%" maxLength={24} required className={inputClass} />
              </label>
              <label className="text-sm font-semibold text-slate-700">Comparison
                <select name="op" defaultValue="gt" className={inputClass}>
                  <option value="gt">Above</option><option value="gte">At least</option>
                  <option value="lt">Below</option><option value="lte">At most</option>
                  <option value="eq">Exactly</option>
                </select>
              </label>
              <label className="text-sm font-semibold text-slate-700">Threshold
                <input name="value" inputMode="decimal" defaultValue="5.7" maxLength={20} required className={inputClass} />
              </label>
            </>}
          </div>
          <Button type="submit" disabled={pending}>
            {pending ? <LoaderCircle size={16} className="animate-spin" /> : <Search size={16} />}
            {pending ? "Running query" : "Run aggregate query"}
          </Button>
        </form>
        <div aria-live="polite" aria-atomic="true">
          {result?.kind === "success" && (
            <div className="mt-5 flex items-center gap-3 rounded-xl bg-teal-50 p-4 text-teal-900">
              <ArrowUpRight size={19} /><strong className="text-2xl tabular-nums">{formatNumber(result.count ?? null)}</strong>
              <span className="text-sm">matching patients</span>
            </div>
          )}
          {result?.kind === "suppressed" && (
            <div className="mt-5 flex items-start gap-3 rounded-xl bg-amber-50 p-4 text-sm text-amber-950">
              <LockKeyhole size={16} className="mt-0.5 shrink-0" />
              <div><strong>Count suppressed</strong><p className="mt-0.5">{result.message}</p></div>
            </div>
          )}
          {result?.kind === "error" && <p className="mt-4 rounded-lg bg-rose-50 p-3 text-sm text-rose-800">{result.message}</p>}
        </div>
      </CardContent>
    </Card>
  );
}
