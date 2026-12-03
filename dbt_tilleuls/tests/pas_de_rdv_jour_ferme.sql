select r.id_rendez_vous
from {{ ref('stg_rdv_propre') }} r
join {{ ref('stg_calendrier') }} c on c.date = r.date_heure_rendez_vous::date
where c.est_ferie or not c.est_jour_semaine
union
select r.id_rendez_vous
from {{ ref('stg_rdv_propre') }} r
join {{ ref('stg_fermetures') }} f
  on r.date_heure_rendez_vous::date between f.date_debut and f.date_fin
 and (f.clinique = 'TOUTES' or f.clinique = r.clinique)
