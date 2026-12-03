-- Le total des KPI mensuels doit retomber exactement sur la table de faits, et les taux doivent être des proportions.
with k as (
    select sum(n_rdv) as n, sum(n_honore) as h, sum(n_absent) as a,
           sum(n_annule_patient_tardif) as t, sum(n_annule_patient_anticipe) as ap, sum(n_annule_clinique) as c
    from {{ ref('kpi_mensuel') }}
),
f as (
    select count(*) as n, sum(est_honore) as h, sum(est_absent) as a,
           sum(est_annule_patient_tardif) as t, sum(est_annule_patient_anticipe) as ap, sum(est_annule_clinique) as c
    from {{ ref('fct_rendez_vous') }}
)
select 'totaux differents' as probleme from k, f
where k.n <> f.n or k.h <> f.h or k.a <> f.a or k.t <> f.t or k.ap <> f.ap or k.c <> f.c
   or k.n <> k.h + k.a + k.t + k.ap + k.c
union all
select 'taux hors 0-1' from {{ ref('kpi_mensuel') }}
where taux_absence not between 0 and 1 or taux_creneaux_perdus not between 0 and 1
