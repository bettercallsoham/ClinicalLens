CREATE SCHEMA IF NOT EXISTS clinicaflow_research;
REVOKE ALL ON SCHEMA clinicaflow_research FROM PUBLIC;

CREATE TABLE IF NOT EXISTS clinicaflow_research.snapshots (
    snapshot_id uuid PRIMARY KEY,
    privacy_version text NOT NULL
);

CREATE TABLE IF NOT EXISTS clinicaflow_private.snapshot_sources (
    normalization_id uuid NOT NULL REFERENCES clinicaflow.normalization_runs,
    privacy_version text NOT NULL,
    snapshot_id uuid NOT NULL UNIQUE REFERENCES clinicaflow_research.snapshots,
    PRIMARY KEY (normalization_id, privacy_version)
);

CREATE TABLE IF NOT EXISTS clinicaflow_research.patients (
    snapshot_id uuid NOT NULL REFERENCES clinicaflow_research.snapshots,
    patient_id text NOT NULL,
    birth_date date,
    PRIMARY KEY (snapshot_id, patient_id)
);

CREATE TABLE IF NOT EXISTS clinicaflow_research.conditions (
    row_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id uuid NOT NULL,
    patient_id text NOT NULL,
    diagnosis_code text,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients
);

CREATE TABLE IF NOT EXISTS clinicaflow_research.medications (
    row_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id uuid NOT NULL,
    patient_id text NOT NULL,
    start_date date,
    drug_code text,
    has_metformin boolean NOT NULL,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients
);

CREATE TABLE IF NOT EXISTS clinicaflow_research.observations (
    row_id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    snapshot_id uuid NOT NULL,
    patient_id text NOT NULL,
    observation_date date,
    lab_code text,
    numeric_value numeric,
    unit text,
    FOREIGN KEY (snapshot_id, patient_id)
        REFERENCES clinicaflow_research.patients,
    CHECK ((numeric_value IS NULL) OR (lab_code IS NOT NULL AND unit IS NOT NULL))
);

CREATE INDEX IF NOT EXISTS research_conditions_snapshot_code_patient
    ON clinicaflow_research.conditions (snapshot_id, diagnosis_code, patient_id);
CREATE INDEX IF NOT EXISTS research_medications_snapshot_drug_patient
    ON clinicaflow_research.medications (snapshot_id, drug_code, patient_id);
CREATE INDEX IF NOT EXISTS research_observations_snapshot_lab_patient
    ON clinicaflow_research.observations (snapshot_id, lab_code, patient_id);

REVOKE ALL ON ALL TABLES IN SCHEMA clinicaflow_research FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA clinicaflow_research FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA clinicaflow_private FROM PUBLIC;
