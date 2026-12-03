select id_medecin, clinique, specialite
from {{ source('raw', 'dim_medecin') }}
