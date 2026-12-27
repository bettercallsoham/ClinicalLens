WITH diagnosed AS (
    SELECT DISTINCT patient_id
    FROM clinicaflow_research.conditions
    WHERE snapshot_id = %(snapshot)s AND diagnosis_code = '44054006'
),
first_metformin AS (
    SELECT medication.patient_id, min(medication.start_date) AS first_date
    FROM clinicaflow_research.medications AS medication
    JOIN diagnosed USING (patient_id)
    WHERE medication.snapshot_id = %(snapshot)s
      AND medication.has_metformin AND medication.start_date IS NOT NULL
    GROUP BY medication.patient_id
),
birthdays AS (
    SELECT metformin.patient_id, metformin.first_date, patient.birth_date,
           (patient.birth_date + interval '18 years')::date AS birthday_feb28
    FROM first_metformin AS metformin
    JOIN clinicaflow_research.patients AS patient USING (patient_id)
    WHERE patient.snapshot_id = %(snapshot)s
),
adults AS (
    SELECT patient_id, first_date,
           first_date >= birthday_feb28 + CASE
               WHEN extract(month FROM birth_date) = 2
                AND extract(day FROM birth_date) = 29
                AND extract(day FROM birthday_feb28) = 28 THEN 1 ELSE 0
           END AS adult_mar1
    FROM birthdays
    WHERE first_date >= birthday_feb28
),
evidence AS (
    SELECT adults.adult_mar1, lab.later_hba1c, lab.above_threshold
    FROM adults
    CROSS JOIN LATERAL (
        SELECT count(*) > 0 AS later_hba1c,
               coalesce(bool_or(observation.numeric_value > 5.7), false) AS above_threshold
        FROM clinicaflow_research.observations AS observation
        WHERE observation.snapshot_id = %(snapshot)s
          AND observation.patient_id = adults.patient_id
          AND observation.lab_code = '4548-4'
          AND observation.unit = '%%'
          AND observation.numeric_value IS NOT NULL
          AND observation.observation_date > adults.first_date
    ) AS lab
)
SELECT
    (SELECT count(*) FROM clinicaflow_research.patients WHERE snapshot_id = %(snapshot)s),
    (SELECT count(*) FROM diagnosed),
    (SELECT count(*) FROM first_metformin),
    count(*),
    count(*) FILTER (WHERE adult_mar1),
    count(*) FILTER (WHERE later_hba1c),
    count(*) FILTER (WHERE adult_mar1 AND later_hba1c),
    count(*) FILTER (WHERE above_threshold),
    count(*) FILTER (WHERE adult_mar1 AND above_threshold)
FROM evidence;
