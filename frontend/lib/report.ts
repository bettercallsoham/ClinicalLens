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

export async function readReport(): Promise<DashboardReport | null> {
  const path = process.env.CLINICAFLOW_REPORT_PATH
    ?? resolve(process.cwd(), "..", "artifacts", "dashboard.json");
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
