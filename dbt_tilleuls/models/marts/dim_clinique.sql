select
    clinique,
    zone_scolaire,
    date_debut_rappels_sms,
    (date_debut_rappels_sms is not null) as a_programme_rappels
from {{ ref('stg_clinique') }}
