{# Bulletin de notes du nettoyage : pour chaque type d'anomalie, combien on en a trouvé par rapport au catalogue.
   rappel    = part des vraies anomalies retrouvées
   précision = part de nos détections qui sont de vraies anomalies
   (CONFLIT_PATIENT : on signale les deux lignes du conflit, donc la précision est naturellement ~50 %) #}
with cat as (
    select type_anomalie, count(distinct id_rendez_vous) as n_catalogue
    from {{ source('raw', 'catalogue_anomalies') }} group by 1
),
det as (
    select type_anomalie, max(traitement) as traitement, count(distinct id_rendez_vous) as n_detectees
    from {{ ref('rdv_anomalies_detectees') }} group by 1
),
ok as (
    select d.type_anomalie, count(distinct d.id_rendez_vous) as n_correctes
    from {{ ref('rdv_anomalies_detectees') }} d
    join {{ source('raw', 'catalogue_anomalies') }} c using (id_rendez_vous, type_anomalie)
    group by 1
)
select
    coalesce(cat.type_anomalie, det.type_anomalie)                         as type_anomalie,
    det.traitement,
    coalesce(cat.n_catalogue, 0)                                           as n_catalogue,
    coalesce(det.n_detectees, 0)                                           as n_detectees,
    coalesce(ok.n_correctes, 0)                                            as n_correctes,
    round(100.0 * coalesce(ok.n_correctes, 0) / nullif(cat.n_catalogue, 0), 1)   as rappel_pct,
    round(100.0 * coalesce(ok.n_correctes, 0) / nullif(det.n_detectees, 0), 1)   as precision_pct
from cat
full join det using (type_anomalie)
left join ok using (type_anomalie)
order by 1
