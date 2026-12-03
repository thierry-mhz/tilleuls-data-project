select id_patient_fictif, tranche_age, clinique_principale, canal_contact
from {{ source('raw', 'dim_patient') }}
