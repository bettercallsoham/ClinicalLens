CREATE SCHEMA IF NOT EXISTS clinicaflow;

CREATE TABLE IF NOT EXISTS clinicaflow.ingestion_runs (
    run_id uuid PRIMARY KEY,
    started_at timestamptz NOT NULL,
    finished_at timestamptz NOT NULL DEFAULT clock_timestamp(),
    status text NOT NULL CHECK (status IN ('completed', 'failed')),
    failure_file text,
    failure_record bigint CHECK (failure_record > 0),
    failure_reason text
);

CREATE TABLE IF NOT EXISTS clinicaflow.ingestion_files (
    run_id uuid NOT NULL REFERENCES clinicaflow.ingestion_runs (run_id),
    source_file text NOT NULL,
    rows_seen bigint NOT NULL CHECK (rows_seen >= 0),
    rows_loaded bigint NOT NULL CHECK (rows_loaded >= 0),
    rows_rejected bigint NOT NULL CHECK (rows_rejected >= 0),
    PRIMARY KEY (run_id, source_file),
    CHECK (rows_seen = rows_loaded + rows_rejected)
);

CREATE TABLE IF NOT EXISTS clinicaflow.ingestion_rejections (
    run_id uuid NOT NULL,
    source_file text NOT NULL,
    source_record bigint NOT NULL CHECK (source_record > 1),
    reason text NOT NULL,
    PRIMARY KEY (run_id, source_file, source_record),
    FOREIGN KEY (run_id, source_file)
        REFERENCES clinicaflow.ingestion_files (run_id, source_file)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE TABLE IF NOT EXISTS clinicaflow.patients (
    run_id uuid NOT NULL REFERENCES clinicaflow.ingestion_runs (run_id),
    source_record bigint NOT NULL CHECK (source_record > 1),
    patient_key bigint NOT NULL,
    birthdate_raw text NOT NULL,
    deathdate_raw text NOT NULL,
    PRIMARY KEY (run_id, patient_key),
    UNIQUE (run_id, source_record)
);

CREATE TABLE IF NOT EXISTS clinicaflow.conditions (
    run_id uuid NOT NULL,
    source_record bigint NOT NULL CHECK (source_record > 1),
    patient_key bigint NOT NULL,
    start_raw text NOT NULL,
    stop_raw text NOT NULL,
    encounter_key text,
    code_raw text NOT NULL,
    description_raw text NOT NULL,
    PRIMARY KEY (run_id, source_record),
    FOREIGN KEY (run_id, patient_key) REFERENCES clinicaflow.patients (run_id, patient_key)
);

CREATE TABLE IF NOT EXISTS clinicaflow.medications (
    run_id uuid NOT NULL,
    source_record bigint NOT NULL CHECK (source_record > 1),
    patient_key bigint NOT NULL,
    start_raw text NOT NULL,
    stop_raw text NOT NULL,
    payer_key text,
    encounter_key text,
    code_raw text NOT NULL,
    description_raw text NOT NULL,
    base_cost_raw text NOT NULL,
    payer_coverage_raw text NOT NULL,
    dispenses_raw text NOT NULL,
    totalcost_raw text NOT NULL,
    reasoncode_raw text NOT NULL,
    reasondescription_raw text NOT NULL,
    PRIMARY KEY (run_id, source_record),
    FOREIGN KEY (run_id, patient_key) REFERENCES clinicaflow.patients (run_id, patient_key)
);

CREATE TABLE IF NOT EXISTS clinicaflow.observations (
    run_id uuid NOT NULL,
    source_record bigint NOT NULL CHECK (source_record > 1),
    patient_key bigint NOT NULL,
    date_raw text NOT NULL,
    encounter_key text,
    code_raw text NOT NULL,
    description_raw text NOT NULL,
    value_raw text NOT NULL,
    units_raw text NOT NULL,
    type_raw text NOT NULL,
    PRIMARY KEY (run_id, source_record),
    FOREIGN KEY (run_id, patient_key) REFERENCES clinicaflow.patients (run_id, patient_key)
);
