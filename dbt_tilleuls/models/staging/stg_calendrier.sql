select
    date::date                          as date,
    annee::int                          as annee,
    mois::int                           as mois,
    jour_semaine::int                   as jour_semaine,
    nom_jour,
    (est_jour_semaine = '1')            as est_jour_semaine,
    (est_ferie = '1')                   as est_ferie,
    nom_ferie,
    (est_vacances_scolaires = '1')      as est_vacances_scolaires,
    nom_vacances
from {{ source('raw', 'dim_calendrier') }}
