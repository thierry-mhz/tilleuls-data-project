select
    clinique,
    date_debut::date as date_debut,
    date_fin::date   as date_fin,
    motif
from {{ source('raw', 'fermetures_cliniques') }}
