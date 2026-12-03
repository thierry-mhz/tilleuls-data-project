{# UNE SEULE définition des indicateurs, utilisée partout (marts, contrôle v1, Power BI plus tard).
   À mettre dans un SELECT. Fonctionne avec ou sans GROUP BY.
   - taux_absence          = ABSENT / (HONORE + ABSENT)
   - taux_creneaux_perdus  = (ABSENT + ANNULE_PATIENT_TARDIF) / (HONORE + ABSENT + ANNULE_PATIENT_TARDIF) #}
{% macro kpi_agg(statut='statut') %}
    count(*)                                                                         as n_rdv,
    count(*) filter (where {{ statut }} = 'HONORE')                                  as n_honore,
    count(*) filter (where {{ statut }} = 'ABSENT')                                  as n_absent,
    count(*) filter (where {{ statut }} = 'ANNULE_PATIENT_TARDIF')                   as n_annule_patient_tardif,
    count(*) filter (where {{ statut }} = 'ANNULE_PATIENT_ANTICIPE')                 as n_annule_patient_anticipe,
    count(*) filter (where {{ statut }} = 'ANNULE_CLINIQUE')                         as n_annule_clinique,
    round(
        count(*) filter (where {{ statut }} = 'ABSENT')::numeric
        / nullif(count(*) filter (where {{ statut }} in ('HONORE', 'ABSENT')), 0), 4) as taux_absence,
    round(
        count(*) filter (where {{ statut }} in ('ABSENT', 'ANNULE_PATIENT_TARDIF'))::numeric
        / nullif(count(*) filter (where {{ statut }} in ('HONORE', 'ABSENT', 'ANNULE_PATIENT_TARDIF')), 0), 4) as taux_creneaux_perdus
{% endmacro %}
