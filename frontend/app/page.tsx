import {
  Activity, ArrowDownToLine, Check, FileCheck2, FlaskConical, Layers3, ListChecks, RefreshCw,
} from "lucide-react";

import { CohortChart } from "@/components/cohort-chart";
import { QueryPanel } from "@/components/query-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { type DashboardReport, readReport, readVerificationComparison } from "@/lib/report";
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

function WorkspaceHeader() {
  return (
    <header className="workspace-header">
      <div className="workspace-header-inner">
        <a className="flex items-center gap-2.5 font-semibold" href="#overview">
          <Activity size={21} aria-hidden="true" /> ClinicalLens
        </a>
        <nav className="flex flex-wrap gap-x-5 gap-y-2 text-sm" aria-label="Workspace sections">
          {navigation.map(([name, href, Icon]) => (
            <a key={href} href={href} className="flex items-center gap-1.5 text-white/85 hover:text-white hover:underline">
              <Icon size={14} aria-hidden="true" /> {name}
            </a>
          ))}
        </nav>
      </div>
    </header>
  );
}

function Stat({ label, value, caution = false }: { label: string; value: number | null; caution?: boolean }) {
  return (
    <div className="metric-tile">
      <dt className="text-sm font-medium text-data-neutral">{label}</dt>
      <dd className={cn("display-number mt-1 text-3xl", caution && !!value && "text-caution-ink")}>
        {formatNumber(value)}
      </dd>
    </div>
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
    <Card className="pipeline-panel">
      <CardHeader className="flex flex-wrap items-center justify-between gap-2">
        <CardTitle>Pipeline progress</CardTitle>
        <Badge tone={percent === 100 ? "good" : "warn"}>{percent}% reconciled</Badge>
      </CardHeader>
      <CardContent className="pt-4">
        <progress className="pipeline-progress mb-5 h-2 w-full overflow-hidden rounded-full" max={100} value={percent} aria-label="Source files reconciled" />
        <ol className="pipeline-steps space-y-4">
          {steps.map(([step, note]) => (
            <li className="flex items-start gap-3" key={step}>
              <span className="mt-0.5 grid size-6 shrink-0 place-items-center rounded-full bg-verified-tint text-signal-verified"><Check size={15} strokeWidth={2.7} /></span>
              <div><p className="text-sm font-semibold text-ink">{step}</p><p className="mt-0.5 text-xs leading-relaxed text-data-neutral">{note}</p></div>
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
        <p className="mt-1 text-sm text-data-neutral">File reconciliation and logged changes from normalization rules v{report.privacy.rules_version}.</p>
      </CardHeader>
      <CardContent className="grid min-w-0 grid-cols-1 gap-6 xl:grid-cols-[1.55fr_1fr]">
        <div className="min-w-0 overflow-x-auto border border-hairline">
          <table className="w-full whitespace-nowrap text-left text-sm">
            <thead className="bg-clinical-paper text-xs font-medium text-data-neutral">
              <tr>{["Source file", "Seen", "Loaded", "Rejected", "Kept", "Excluded"].map((item) => (
                <th scope="col" className={cn("px-3 py-3 font-medium", item !== "Source file" && "text-right")} key={item}>{item}</th>
              ))}</tr>
            </thead>
            <tbody className="divide-y divide-hairline">
              {report.files.map((file) => (
                <tr key={file.file}>
                  <th scope="row" className="px-3 py-3 font-medium text-ink">{file.file}</th>
                  {[file.seen, file.loaded, file.rejected, file.kept, file.excluded].map((count, index) => (
                    <td className="px-3 py-3 text-right tabular-nums text-ink" key={index}>{formatNumber(count)}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div>
          <h3 className="text-sm font-semibold text-ink">Top rules by affected rows</h3>
          {report.rules.length > 0 ? (
            <ul className="mt-2 divide-y divide-hairline">
              {report.rules.slice(0, 6).map((rule) => (
                <li className="flex items-center justify-between gap-3 py-2 text-sm" key={rule.stage + rule.rule}>
                  <span className="text-data-neutral">{ruleNames[rule.rule] ?? rule.rule.replaceAll("_", " ")}</span>
                  <span className="font-semibold tabular-nums text-ink">{formatNumber(rule.count)}</span>
                </li>
              ))}
            </ul>
          ) : <p className="mt-2 text-sm text-data-neutral">No rule changes were recorded.</p>}
        </div>
      </CardContent>
    </Card>
  );
}

function Verification({ report, comparison }: {
  report: DashboardReport;
  comparison: Awaited<ReturnType<typeof readVerificationComparison>>;
}) {
  const shift = report.date_shift;
  return (
    <Card id="verification" className="scroll-mt-6">
      <CardHeader><CardTitle>Verification</CardTitle><p className="mt-1 text-sm text-data-neutral">Adversarial checks and date-shift replay.</p></CardHeader>
      <CardContent className="space-y-4">
        <ul className="divide-y divide-hairline">
          {report.adversarial.map((item) => (
            <li key={item.label} className="flex items-start justify-between gap-3 py-2.5 first:pt-0">
              <div><p className="text-sm font-semibold text-ink">{item.label}</p>
                {item.status === "passed" && <p className="mt-0.5 text-xs leading-relaxed text-data-neutral">{item.effect}</p>}
              </div>
              <Badge className="shrink-0" tone={item.status === "passed" ? "good" : item.status === "failed" ? "warn" : "neutral"}>
                {item.status === "passed" && <Check size={12} />} {item.status === "not_run" ? "Not recorded" : item.status}
              </Badge>
            </li>
          ))}
        </ul>
        {comparison && (
          <div className="border-t border-hairline pt-4">
            <h3 className="text-sm font-semibold text-ink">Synthetic fixture comparison</h3>
            <table className="mt-2 w-full text-sm">
              <thead className="border-b border-hairline text-xs text-data-neutral">
                <tr>
                  <th scope="col" className="py-2 pr-2 text-left font-medium">Measure</th>
                  <th scope="col" className="px-2 py-2 text-right font-medium">Clean</th>
                  <th scope="col" className="py-2 pl-2 text-right font-medium">Malformed</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {comparison.map((row) => (
                  <tr key={row.label}>
                    <th scope="row" className="py-2 pr-2 text-left font-medium">{row.label}</th>
                    <td className="px-2 py-2 text-right tabular-nums">{formatNumber(row.clean)}</td>
                    <td className={cn("py-2 pl-2 text-right tabular-nums", row.clean !== row.malformed && "font-semibold text-caution-ink")}>
                      {formatNumber(row.malformed)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="border-t border-hairline pt-4">
          <div className="flex items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-ink">Date-shift verification</h3>
            {shift && <Badge tone={shift.cohort_matches ? "good" : "warn"}>{shift.cohort_matches ? "Matched" : "Mismatch"}</Badge>}
          </div>
          {shift ? (
            <div className="mt-2 space-y-1 text-sm text-ink">
              <p>Qualifying patients: <strong className="tabular-nums">{formatNumber(shift.before)}</strong> before · <strong className="tabular-nums">{formatNumber(shift.after)}</strong> after</p>
              <p>{formatNumber(shift.metrics - shift.changed_metrics)} of {formatNumber(shift.metrics)} quality metrics matched.</p>
            </div>
          ) : <p className="mt-2 text-sm text-ink">Export a paired run to show before-and-after metrics.</p>}
        </div>
      </CardContent>
    </Card>
  );
}

export default async function Page() {
  const [report, comparison] = await Promise.all([readReport(), readVerificationComparison()]);
  const qualified = report?.cohort.at(-1);
  const files = report?.files ?? [];
  const formatTime = new Intl.DateTimeFormat("en-US", {
    dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
  });
  return (
    <>
      <WorkspaceHeader />
      <main className="content-shell" id="overview">
        <header className="mb-5 flex flex-wrap items-end justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold tracking-tight text-ink sm:text-3xl">Clinical research overview</h1>
            {report && <p className="mt-1 text-sm text-data-neutral">Snapshot report updated {formatTime.format(new Date(report.exported_at))} UTC</p>}
          </div>
          <Button asChild variant="outline" size="sm">
            <a href="/"><RefreshCw size={15} /> Refresh report</a>
          </Button>
        </header>
        {!report ? (
          <div className="space-y-5">
            <Card>
              <CardContent className="flex items-start gap-4">
                <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-clinical-paper text-brand-deep"><ArrowDownToLine size={22} /></span>
                <div><CardTitle>Dashboard report unavailable</CardTitle>
                  <p className="mt-1 max-w-xl text-sm leading-relaxed text-data-neutral">Export a report from a protected snapshot with the dashboard command in the project README, then refresh.</p>
                </div>
              </CardContent>
            </Card>
            <QueryPanel minimum={10} />
          </div>
        ) : (
          <div className="space-y-5">
            <section className="cohort-hero flex flex-col justify-between gap-6 px-6 py-7 text-white sm:flex-row sm:items-center sm:px-8 sm:py-9" aria-labelledby="research-question">
              <div className="max-w-2xl">
                <h2 id="research-question" className="display-number text-3xl sm:text-4xl">Metformin and HbA1c</h2>
                <p className="mt-3 max-w-[60ch] text-sm leading-relaxed text-white/85 sm:text-base">{report.question}</p>
              </div>
              <div className="shrink-0 border-t border-white/20 pt-4 sm:min-w-52 sm:border-l sm:border-t-0 sm:pl-6 sm:pt-0">
                <p className="text-sm font-semibold text-white/85">Qualifying patients</p>
                <p className="display-number mt-1 text-6xl leading-none sm:text-7xl">{formatNumber(qualified?.count ?? null)}</p>
                {qualified?.status === "suppressed" && <p className="mt-1 text-xs text-white/90">Below minimum cohort size</p>}
                {qualified?.status === "ambiguous" && <p className="mt-1 text-xs text-white/90">Birthday convention required</p>}
              </div>
            </section>

            <dl className="stat-ledger">
              <Stat label="Patients in snapshot" value={report.cohort[0]?.count ?? null} />
              <Stat label="Records loaded" value={files.reduce((sum, file) => sum + file.loaded, 0)} />
              <Stat label="Ingestion rejections" value={files.reduce((sum, file) => sum + file.rejected, 0)} caution />
              <Stat label="Normalization exclusions" value={files.reduce((sum, file) => sum + file.excluded, 0)} caution />
            </dl>

            <div className="grid min-w-0 gap-5 lg:grid-cols-[2fr_1fr]">
              <Card>
                <CardHeader>
                  <CardTitle>Cohort progression</CardTitle>
                  <p className="mt-1 text-sm text-data-neutral">Distinct patients after each eligibility step.</p>
                </CardHeader>
                <CardContent className="pt-3"><CohortChart stages={report.cohort} /></CardContent>
              </Card>
              <Pipeline report={report} />
            </div>

            <Quality report={report} />

            <div className="grid items-start gap-5 lg:grid-cols-2">
              <QueryPanel minimum={report.privacy.minimum_count} />
              <Verification report={report} comparison={comparison} />
            </div>
          </div>
        )}
      </main>
    </>
  );
}
