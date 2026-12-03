select specialite, duree_creneau_min, tarif_moyen_hypothese_eur
from {{ ref('stg_specialite') }}
