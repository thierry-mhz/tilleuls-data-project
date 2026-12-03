select
    clinique,
    zone_scolaire,
    date_debut_rappels_sms::date as date_debut_rappels_sms
from {{ source('raw', 'dim_clinique') }}
