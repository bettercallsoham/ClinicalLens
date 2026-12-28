import {
  Activity, ArrowDownToLine, ChartNoAxesCombined, Check, CheckCircle2, Database,
  FileCheck2, FileWarning, FlaskConical, Layers3, ListChecks, RefreshCw,
  ShieldCheck, Users, type LucideIcon,
} from "lucide-react";

import { CohortChart } from "@/components/cohort-chart";
import { QueryPanel } from "@/components/query-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type DashboardReport, readReport } from "@/lib/report";
import { cn, formatNumber } from "@/lib/utils";

export const dynamic = "force-dynamic";

const navigation = [
  ["Overview", "#overview", Layers3],
  ["Data quality", "#quality", FileCheck2],
  ["Query lab", "#query", FlaskConical],
  ["Verification", "#verification", ListChecks],
] as const;

const ruleNames: Record<string, string> = {
  written_calendar_day: "Calendar dates extracted",
  missing_value: "Blank values handled",
  generic_drug: "Drug ingredients resolved",
  unresolved_unit: "Incompatible lab units cleared",
  exact_duplicate: "Exact duplicates removed",
  reversed_interval: "Reversed intervals cleared",
  converted_unit: "Measurement units converted",
  unknown_patient: "Unknown patients rejected",
};

function Rail() {
  return (
    <aside className="workspace-rail px-4 py-4 md:px-5 md:py-7">
      <div className="flex items-center gap-3 px-1">
        <span className="grid size-9 place-items-center rounded-xl bg-teal-300 text-[#102039]">
          <Activity size={21} strokeWidth={2.7} />
        </span>
        <div><p className="text-base font-bold">ClinicaFlow</p><p className="text-xs text-slate-300">Research workspace</p></div>
      </div>
      <nav className="mt-4 flex flex-wrap gap-1 md:mt-9 md:flex-col" aria-label="Workspace sections">
        {navigation.map(([name, href, Icon], index) => (
          <a key={href} href={href} className={cn(
            "flex min-h-9 items-center gap-2.5 rounded-lg px-2.5 text-sm font-medium text-slate-300 hover:bg-white/10 hover:text-white md:min-h-10",
            index === 0 && "bg-white/10 text-white",
          )}>
            <Icon size={16} className={index === 0 ? "text-teal-300" : ""} /> {name}
          </a>
        ))}
      </nav>
      <div className="absolute inset-x-5 bottom-7 hidden items-center gap-2.5 border-t border-white/15 px-1 pt-4 text-sm text-slate-300 md:flex">
        <ShieldCheck size={17} className="text-teal-300" /> Local research only
      </div>
    </aside>
  );
}

function Stat({
  label, value, icon: Icon, color,
}: { label: string; value: number | null; icon: LucideIcon; color: string }) {
  return (
    <Card className="px-4 py-4 sm:px-5">
      <div className="flex items-start justify-between gap-2">
        <div>
          <p className="text-sm font-medium text-slate-600">{label}</p>
          <p className="mt-1.5 text-2xl font-bold tracking-tight tabular-nums text-slate-950 sm:text-3xl">
            {formatNumber(value)}
          </p>
        </div>
        <span className={cn("grid size-9 shrink-0 place-items-center rounded-lg", color)}><Icon size={18} /></span>
      </div>
    </Card>
  );
}

function Pipeline({ report }: { report: DashboardReport }) {
  const complete = report.files.length;
  const percent = report.expected_files > 0
    ? Math.min(100, Math.round(complete / report.expected_files * 100))
    : 0;
  const kept = report.files.reduce((sum, file) => sum + file.kept, 0);
  const steps = [
    ["Ingested", complete + " of " + report.expected_files + " source files reconciled"],
    ["Normalized", formatNumber(kept) + " usable records after exclusions"],
    ["Protected", "Pseudonymized snapshot · policy v" + report.privacy.snapshot_version],
    ["Cohort queried", "Distinct patients counted on the protected snapshot"],
  ];
  return (
    <Card>
      <CardHeader className="flex items-center justify-between gap-3">
        <CardTitle>Pipeline progress</CardTitle>
        <Badge tone={percent === 100 ? "good" : "warn"}>{percent}% reconciled</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        <progress className="pipeline-progress mb-5 h-2 w-full overflow-hidden rounded-full" max={100} value={percent} aria-label="Source files reconciled" />
        <ol className="space-y-3.5">
          {steps.map(([step, note]) => (
            <li className="flex items-start gap-3" key={step}>
              <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-teal-50 text-teal-800"><Check size={15} strokeWidth={2.7} /></span>
              <div><p className="text-sm font-semibold text-slate-900">{step}</p><p className="mt-0.5 text-xs leading-relaxed text-slate-600">{note}</p></div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}

function Quality({ report }: { report: DashboardReport }) {
  return (
    <Card id="quality" className="scroll-mt-6">
      <CardHeader>
        <CardTitle>Data quality</CardTitle>
        <p className="mt-1 text-sm text-slate-600">File reconciliation and logged changes from normalization rules v{report.privacy.rules_version}.</p>
      </CardHeader>
      <CardContent className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-[1.55fr_1fr]">
        <div className="min-w-0 overflow-x-auto rounded-xl border border-slate-200">
          <table className="w-full whitespace-nowrap text-left text-sm">
            <thead className="bg-slate-50 text-xs font-medium text-slate-600">
              <tr>{["Source file", "Seen", "Loaded", "Rejected", "Kept", "Excluded"].map((item) => (
                <th scope="col" className={cn("px-3 py-3 font-medium", item !== "Source file" && "text-right")} key={item}>{item}</th>
              ))}</tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {report.files.map((file) => (
                <tr key={file.file}>
                  <th scope="row" className="px-3 py-3 font-medium text-slate-900">{file.file}</th>
                  {[file.seen, file.loaded, file.rejected, file.kept, file.excluded].map((count, index) => (
                    <td className="px-3 py-3 text-right tabular-nums text-slate-700" key={index}>{formatNumber(count)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-slate-900">Top rules by affected rows</h3>
          {report.rules.length > 0 ? (
            <ul className="mt-2 divide-y divide-slate-100">
              {report.rules.slice(0, 6).map((rule) => (
                <li className="flex items-center justify-between gap-3 py-2 text-sm" key={rule.stage + rule.rule}>
                  <span className="text-slate-600">{ruleNames[rule.rule] ?? rule.rule.replaceAll("_", " ")}</span>
                  <span className="font-semibold tabular-nums text-slate-900">{formatNumber(rule.count)}</span>
                </li>
              ))}
            </ul>
          ) : <p className="mt-2 text-sm text-slate-600">No rule changes were recorded.</p>}
        </div>
      </CardContent>
    </Card>
  );
}

function Verification({ report }: { report: DashboardReport }) {
  const shift = report.date_shift;
  return (
    <Card id="verification" className="scroll-mt-6">
      <CardHeader><CardTitle>Verification</CardTitle><p className="mt-1 text-sm text-slate-600">Adversarial checks and date-shift replay.</p></CardHeader>
      <CardContent className="space-y-4">
        <ul className="divide-y divide-slate-100">
          {report.adversarial.map((item) => (
            <li key={item.label} className="flex items-start justify-between gap-3 py-2.5 first:pt-0">
              <div><p className="text-sm font-semibold text-slate-900">{item.label}</p>
                {item.status === "passed" && <p className="mt-0.5 text-xs leading-relaxed text-slate-600">{item.effect}</p>}
              </div>
              <Badge className="shrink-0" tone={item.status === "passed" ? "good" : item.status === "failed" ? "warn" : "neutral"}>
                {item.status === "passed" && <Check size={12} />} {item.status === "not_run" ? "Not recorded" : item.status}
              </Badge>
            </li>
          ))}
        </ul>
        <div className="rounded-xl border border-teal-100 bg-teal-50/70 p-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-teal-950">Date-shift verification</h3>
            {shift && <Badge tone={shift.cohort_matches ? "good" : "warn"}>{shift.cohort_matches ? "Matched" : "Mismatch"}</Badge>}
          </div>
          {shift ? (
            <div className="mt-2 space-y-1 text-sm text-slate-700">
              <p>Qualifying patients: <strong className="tabular-nums">{formatNumber(shift.before)}</strong> before · <strong className="tabular-nums">{formatNumber(shift.after)}</strong> after</p>
              <p>{formatNumber(shift.metrics - shift.changed_metrics)} of {formatNumber(shift.metrics)} quality metrics matched.</p>
            </div>
          ) : <p className="mt-2 text-sm text-slate-700">Export a paired run to show before-and-after metrics.</p>}
        </div>
      </CardContent>
    </Card>
  );
}

export default async function Page() {
  const report = await readReport();
  const qualified = report?.cohort.at(-1);
  const files = report?.files ?? [];
  const formatTime = new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
  });
  return (
    <div className="workspace">
      <Rail />
      <main className="content-shell" id="overview">
        <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-slate-950 sm:text-3xl">Clinical research overview</h1>
            {report && <p className="mt-1 text-sm text-slate-600">Snapshot report updated {formatTime.format(new Date(report.exported_at))} UTC</p>}
          </div>
          <Button asChild variant="outline" size="sm">
            <a href="/"><RefreshCw size={15} /> Refresh report</a>
          </Button>
        </header>
        {!report ? (
          <div className="space-y-5">
            <Card>
              <CardContent className="flex items-start gap-4">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-teal-50 text-teal-800"><ArrowDownToLine size={22} /></span>
                <div><CardTitle>Dashboard report unavailable</CardTitle>
                  <p className="mt-1 max-w-xl text-sm leading-relaxed text-slate-600">Export a report from a protected snapshot with the dashboard command in the project README, then refresh.</p>
                </div>
              </CardContent>
            </Card>
            <QueryPanel minimum={10} />
          </div>
        ) : (
          <div className="space-y-5">
            <section className="cohort-hero flex flex-col justify-between gap-5 rounded-2xl px-5 py-6 text-white sm:flex-row sm:items-center sm:px-7" aria-labelledby="research-question">
              <div className="max-w-2xl">
                <span className="inline-flex items-center gap-1.5 rounded-full border border-teal-200/25 bg-teal-300/10 px-2.5 py-1 text-xs font-semibold text-teal-100"><ShieldCheck size={14} /> Protected snapshot</span>
                <h2 id="research-question" className="mt-3 text-2xl font-bold tracking-tight sm:text-3xl">Metformin and HbA1c</h2>
                <p className="mt-2 max-w-[58ch] text-sm leading-relaxed text-slate-200 sm:text-base">{report.question}</p>
              </div>
              <div className="shrink-0 border-t border-white/20 pt-4 sm:min-w-52 sm:border-l sm:border-t-0 sm:pl-6 sm:pt-0">
                <p className="text-sm font-semibold text-teal-100">Qualifying patients</p>
                <p className="mt-0.5 text-5xl font-bold tracking-tight tabular-nums sm:text-6xl">{formatNumber(qualified?.count ?? null)}</p>
                {qualified?.status === "suppressed" && <p className="mt-1 text-xs text-teal-50">Below minimum cohort size</p>}
                {qualified?.status === "ambiguous" && <p className="mt-1 text-xs text-teal-50">Birthday convention required</p>}
              </div>
            </section>

            <div className="grid grid-cols-2 gap-3.5 xl:grid-cols-4">
              <Stat label="Patients in snapshot" value={report.cohort[0]?.count ?? null} icon={Users} color="bg-blue-50 text-blue-700" />
              <Stat label="Records loaded" value={files.reduce((sum, f) => sum + f.loaded, 0)} icon={Database} color="bg-indigo-50 text-indigo-700" />
              <Stat label="Ingestion rejections" value={files.reduce((sum, f) => sum + f.rejected, 0)} icon={FileWarning} color="bg-amber-50 text-amber-800" />
              <Stat label="Normalization exclusions" value={files.reduce((sum, f) => sum + f.excluded, 0)} icon={FileCheck2} color="bg-teal-50 text-teal-800" />
            </div>

            <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
              <Card>
                <CardHeader className="flex items-start justify-between gap-3">
                  <div><CardTitle className="flex items-center gap-2"><ChartNoAxesCombined size={19} className="text-blue-700" /> Cohort progression</CardTitle>
                    <p className="mt-1 text-sm text-slate-600">Distinct patients after each eligibility step.</p></div>
                  <Badge tone="good" className="shrink-0"><CheckCircle2 size={13} /> Aggregate</Badge>
                </CardHeader>
                <CardContent className="pt-3"><CohortChart stages={report.cohort} /></CardContent>
              </Card>
              <Pipeline report={report} />
            </div>

            <Quality report={report} />

            <div className="grid items-start gap-5 lg:grid-cols-2">
              <QueryPanel minimum={report.privacy.minimum_count} />
              <Verification report={report} />
            </div>
          </div>
        )}
      </main>
    </div>
  );
}
