select
    specialite,
    duree_creneau_min::int as duree_creneau_min,
    tarif_moyen_hypothese_eur::numeric as tarif_moyen_hypothese_eur
from {{ source('raw', 'dim_specialite') }}
