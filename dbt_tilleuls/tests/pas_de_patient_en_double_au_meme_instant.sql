select id_patient_fictif, date_heure_rendez_vous
from {{ ref('stg_rdv_propre') }}
where statut not like 'ANNULE%'
group by 1, 2 having count(*) > 1
