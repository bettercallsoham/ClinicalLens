REVOKE ALL ON SCHEMA clinicaflow FROM PUBLIC;

CREATE SCHEMA IF NOT EXISTS clinicaflow_private;
REVOKE ALL ON SCHEMA clinicaflow_private FROM PUBLIC;

CREATE TABLE IF NOT EXISTS clinicaflow_private.identity_runs (
    run_id uuid PRIMARY KEY REFERENCES clinicaflow.ingestion_runs (run_id),
    identity_version text NOT NULL
);

CREATE TABLE IF NOT EXISTS clinicaflow_private.patient_identities (
    run_id uuid NOT NULL REFERENCES clinicaflow_private.identity_runs (run_id),
    patient_key bigint NOT NULL,
    patient_id text NOT NULL CHECK (patient_id ~ '^p_[0123456789abcdef]{64}$'),
    PRIMARY KEY (run_id, patient_key),
    UNIQUE (run_id, patient_id),
    FOREIGN KEY (run_id, patient_key) REFERENCES clinicaflow.patients (run_id, patient_key)
);

REVOKE ALL ON ALL TABLES IN SCHEMA clinicaflow_private FROM PUBLIC;
