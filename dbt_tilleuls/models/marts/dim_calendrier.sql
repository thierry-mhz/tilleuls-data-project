select
    date,
    annee,
    mois,
    extract(quarter from date)::int         as trimestre,
    date_trunc('month', date)::date         as premier_jour_du_mois,
    to_char(date, 'YYYY-MM')                as annee_mois,
    jour_semaine,
    nom_jour,
    est_jour_semaine,
    est_ferie,
    nom_ferie,
    est_vacances_scolaires,
    nom_vacances
from {{ ref('stg_calendrier') }}
