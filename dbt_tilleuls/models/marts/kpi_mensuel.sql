{# KPI par mois x clinique x spécialité. Les formules viennent de la macro kpi_agg (définition unique). #}
with rdv as (
    select
        date_trunc('month', date_rdv)::date as mois,
        clinique,
        specialite,
        {{ kpi_agg('statut') }},
        sum(est_reattribue) filter (where est_creneau_perdu = 1)       as n_perdus_reattribues,
        sum(est_creneau_perdu)                                         as n_perdus_bruts,
        sum(est_creneau_perdu_net)                                     as n_perdus_nets,
        sum(recette_perdue_nette_eur)                                  as recette_perdue_nette_eur
    from {{ ref('fct_rendez_vous') }}
    group by 1, 2, 3
),
cap as (
    select
        date_trunc('month', date_creneau)::date as mois,
        clinique,
        specialite,
        count(*)                                             as n_creneaux_ouverts,
        sum(est_reserve_initialement)                        as n_creneaux_reserves_initialement,
        count(*) filter (where issue_finale = 'HONORE')      as n_creneaux_honores
    from {{ ref('fct_creneaux') }}
    group by 1, 2, 3
)

select
    cap.mois,
    cap.clinique,
    cap.specialite,
    cap.n_creneaux_ouverts,
    cap.n_creneaux_reserves_initialement,
    cap.n_creneaux_honores,
    round(cap.n_creneaux_reserves_initialement::numeric / cap.n_creneaux_ouverts, 4) as taux_remplissage_initial,
    round(cap.n_creneaux_honores::numeric / cap.n_creneaux_ouverts, 4)              as taux_utilisation_effective,
    coalesce(rdv.n_rdv, 0)                       as n_rdv,
    coalesce(rdv.n_honore, 0)                    as n_honore,
    coalesce(rdv.n_absent, 0)                    as n_absent,
    coalesce(rdv.n_annule_patient_tardif, 0)     as n_annule_patient_tardif,
    coalesce(rdv.n_annule_patient_anticipe, 0)   as n_annule_patient_anticipe,
    coalesce(rdv.n_annule_clinique, 0)           as n_annule_clinique,
    rdv.taux_absence,
    rdv.taux_creneaux_perdus,
    coalesce(rdv.n_perdus_bruts, 0)              as n_creneaux_perdus_bruts,
    coalesce(rdv.n_perdus_reattribues, 0)        as n_creneaux_perdus_reattribues,
    coalesce(rdv.n_perdus_nets, 0)               as n_creneaux_perdus_nets,
    coalesce(rdv.recette_perdue_nette_eur, 0)    as recette_perdue_nette_hypothese_eur
from cap
left join rdv using (mois, clinique, specialite)
