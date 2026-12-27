CREATE TABLE IF NOT EXISTS clinicaflow.normalization_runs (
    normalization_id uuid PRIMARY KEY,
    ingestion_run_id uuid NOT NULL REFERENCES clinicaflow.ingestion_runs,
    rule_version text NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    UNIQUE (ingestion_run_id, rule_version)
);

CREATE TABLE IF NOT EXISTS clinicaflow.normalization_files (
    normalization_id uuid NOT NULL REFERENCES clinicaflow.normalization_runs,
    source_file text NOT NULL,
    rows_seen bigint NOT NULL,
    rows_kept bigint NOT NULL CHECK (rows_kept >= 0),
    rows_excluded bigint NOT NULL CHECK (rows_excluded >= 0),
    PRIMARY KEY (normalization_id, source_file),
    CHECK (rows_seen = rows_kept + rows_excluded)
);

CREATE TABLE IF NOT EXISTS clinicaflow.normalization_audit (
    normalization_id uuid NOT NULL REFERENCES clinicaflow.normalization_runs,
    source_file text NOT NULL,
    source_record bigint NOT NULL,
    field text NOT NULL,
    rule text NOT NULL,
    PRIMARY KEY (normalization_id, source_file, source_record, field, rule)
);

CREATE OR REPLACE VIEW clinicaflow.normalization_rule_counts AS
SELECT normalization_id, source_file, rule,
       count(DISTINCT source_record) AS rows_affected
FROM clinicaflow.normalization_audit
GROUP BY normalization_id, source_file, rule;

CREATE TABLE IF NOT EXISTS clinicaflow.normalized_patients (
    normalization_id uuid NOT NULL REFERENCES clinicaflow.normalization_runs,
    source_record bigint NOT NULL,
    patient_key bigint NOT NULL,
    birth_date date,
    death_date date,
    PRIMARY KEY (normalization_id, patient_key),
    UNIQUE (normalization_id, source_record)
);

CREATE TABLE IF NOT EXISTS clinicaflow.normalized_conditions (
    normalization_id uuid NOT NULL,
    source_record bigint NOT NULL,
    patient_key bigint NOT NULL,
    start_date date,
    stop_date date,
    encounter_key text,
    code text,
    description text,
    PRIMARY KEY (normalization_id, source_record),
    FOREIGN KEY (normalization_id, patient_key)
        REFERENCES clinicaflow.normalized_patients (normalization_id, patient_key)
);

CREATE TABLE IF NOT EXISTS clinicaflow.normalized_medications (
    normalization_id uuid NOT NULL,
    source_record bigint NOT NULL,
    patient_key bigint NOT NULL,
    start_date date,
    stop_date date,
    payer_key text,
    encounter_key text,
    code text,
    generic_ingredients text[],
    base_cost numeric,
    payer_coverage numeric,
    dispenses bigint,
    total_cost numeric,
    reason_code text,
    reason_description text,
    PRIMARY KEY (normalization_id, source_record),
    FOREIGN KEY (normalization_id, patient_key)
        REFERENCES clinicaflow.normalized_patients (normalization_id, patient_key)
);

CREATE TABLE IF NOT EXISTS clinicaflow.normalized_observations (
    normalization_id uuid NOT NULL,
    source_record bigint NOT NULL,
    patient_key bigint NOT NULL,
    observation_date date,
    encounter_key text,
    code text,
    description text,
    numeric_value numeric,
    text_value text,
    unit text,
    PRIMARY KEY (normalization_id, source_record),
    FOREIGN KEY (normalization_id, patient_key)
        REFERENCES clinicaflow.normalized_patients (normalization_id, patient_key)
);
