-- Un créneau ne porte jamais deux rendez-vous non annulés.
select id_creneau
from {{ ref('stg_rdv_propre') }}
where statut not like 'ANNULE%'
group by 1 having count(*) > 1
