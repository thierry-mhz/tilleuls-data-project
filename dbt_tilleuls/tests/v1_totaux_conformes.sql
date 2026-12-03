{{ config(tags=['v1']) }}
-- Totaux de contrôle validés avec le client : 27 010 / 2 770 / 2 353 / 1 413 / 339 ; absence 9,30 % ; créneaux perdus 15,94 %.
select *
from {{ ref('v1_non_regression') }}
where not (
        n_honore = 27010 and n_absent = 2770 and n_annule_patient_tardif = 2353
    and n_annule_patient_anticipe = 1413 and n_annule_clinique = 339
    and taux_absence = 0.0930 and taux_creneaux_perdus = 0.1594
)
