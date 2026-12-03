{{ config(severity='warn') }}
-- AVERTISSEMENT (pas d'échec) : montre combien d'identifiants patient du BRUT ont un format invalide.
select id_rendez_vous from {{ source('raw', 'fact_rendez_vous') }}
where id_patient_fictif !~ '^PAT-[0-9]{5}$'
