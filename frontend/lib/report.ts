import { readFile } from "node:fs/promises";
import { resolve } from "node:path";

export type MetricFile = {
  file: string;
  seen: number;
  loaded: number;
  rejected: number;
  kept: number;
  excluded: number;
};

export type CohortStage = {
  label: string;
  count: number | null;
  status: "released" | "suppressed" | "ambiguous";
};

export type RuleMetric = {
  stage: "ingestion" | "normalization";
  rule: string;
  count: number;
};

export type AdversarialCheck = {
  label: string;
  effect: string;
  status: "passed" | "failed" | "skipped" | "not_run";
};

export type DashboardReport = {
  version: 1;
  exported_at: string;
  expected_files: number;
  files: MetricFile[];
  rules: RuleMetric[];
  cohort: CohortStage[];
  question: string;
  privacy: { snapshot_version: string; rules_version: string; minimum_count: number };
  adversarial: AdversarialCheck[];
  date_shift: null | {
    cohort_matches: boolean;
    metrics: number;
    changed_metrics: number;
    before: number | null;
    after: number | null;
  };
};

const artifacts = resolve(process.cwd(), "..", "artifacts");
const bundled = resolve(process.cwd(), "demo");
const reportDirectory = process.env.VERCEL === "1" ? bundled : artifacts;

export function readReport() {
  return readAggregateReport(process.env.CLINICAFLOW_REPORT_PATH ?? resolve(reportDirectory, "dashboard.json"));
}

export async function readVerificationComparison() {
  const [clean, malformed] = await Promise.all([
    readAggregateReport(resolve(reportDirectory, "verification-clean.json")),
    readAggregateReport(resolve(reportDirectory, "verification-malformed.json")),
  ]);
  if (!clean || !malformed) return null;

  function counts(report: DashboardReport) {
    const ruleCount = (stage: RuleMetric["stage"], rule: string) => report.rules
      .filter((entry) => entry.stage === stage && entry.rule === rule)
      .reduce((total, entry) => total + entry.count, 0);
    return [
      ruleCount("ingestion", "unknown_patient"),
      ruleCount("normalization", "unresolved_unit"),
      ruleCount("normalization", "invalid_date"),
      report.cohort.at(-1)?.count ?? null,
    ];
  }
  const before = counts(clean);
  const after = counts(malformed);
  return [
    "Unknown patient rows rejected",
    "Incompatible lab values cleared",
    "Impossible dates cleared",
    "Qualifying patients",
  ].map((label, index) => ({ label, clean: before[index], malformed: after[index] }));
}

async function readAggregateReport(path: string): Promise<DashboardReport | null> {
  try {
    const report = JSON.parse(await readFile(path, "utf8")) as DashboardReport;
    if (report?.version !== 1 || !Array.isArray(report.files) || !Array.isArray(report.rules)
      || !Array.isArray(report.cohort) || report.cohort.length === 0
      || !Array.isArray(report.adversarial) || !report.privacy
      || typeof report.question !== "string" || !Number.isFinite(Date.parse(report.exported_at))) {
      return null;
    }
    return report;
  } catch {
    return null;
  }
}
