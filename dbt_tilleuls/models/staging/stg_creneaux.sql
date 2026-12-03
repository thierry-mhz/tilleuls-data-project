select
    id_creneau,
    clinique,
    specialite,
    id_medecin,
    date_heure_creneau::timestamp as date_heure_creneau
from {{ source('raw', 'creneaux_ouverts') }}
