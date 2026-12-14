-- Le KPI "hors événements" doit retomber exactement sur les faits non exclus (rendez-vous ET créneaux), et ne jamais dépasser le KPI complet.
-- Sans aucun événement EXCLURE_DES_KPI, les deux KPI doivent être identiques.
with total as (
    select sum(n_rdv) as n_rdv, sum(n_creneaux_ouverts) as n_cren from {{ ref('kpi_mensuel') }}
),
hors as (
    select sum(n_rdv) as n_rdv, sum(n_creneaux_ouverts) as n_cren from {{ ref('kpi_mensuel_hors_evenements') }}
),
faits as (
    select
        (select count(*) from {{ ref('fct_rendez_vous') }} where est_a_exclure_des_kpi = 0) as n_rdv,
        (select count(*) from {{ ref('fct_creneaux') }}    where est_a_exclure_des_kpi = 0) as n_cren
),
excl as (select count(*) as n from {{ ref('dim_evenement') }} where traitement_kpi = 'EXCLURE_DES_KPI')
select 'hors_evenements ne retombe pas sur les faits' as probleme
from hors, faits where hors.n_rdv <> faits.n_rdv or hors.n_cren <> faits.n_cren
union all
select 'hors_evenements depasse le total' from hors, total where hors.n_rdv > total.n_rdv or hors.n_cren > total.n_cren
union all
select 'aucun evenement exclu mais les deux KPI different'
from hors, total, excl where excl.n = 0 and (hors.n_rdv <> total.n_rdv or hors.n_cren <> total.n_cren)
