select id_patient_fictif, tranche_age, clinique_principale, canal_contact
from {{ ref('stg_patient') }}
