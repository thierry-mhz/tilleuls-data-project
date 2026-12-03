select id_medecin, clinique, specialite
from {{ ref('stg_medecin') }}
