-- Un statut TARDIF/ANTICIPE doit toujours correspondre à l'écart réel entre annulation et rendez-vous.
select id_rendez_vous
from {{ ref('stg_rdv_propre') }}
where statut in ('ANNULE_PATIENT_TARDIF', 'ANNULE_PATIENT_ANTICIPE')
  and statut <> case when extract(epoch from (date_heure_rendez_vous - date_heure_annulation)) / 60 < 2880
                     then 'ANNULE_PATIENT_TARDIF' else 'ANNULE_PATIENT_ANTICIPE' end
