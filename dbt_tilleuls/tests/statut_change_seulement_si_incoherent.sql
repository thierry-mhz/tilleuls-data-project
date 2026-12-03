-- Le statut ne doit être modifié QUE pour corriger une incohérence TARDIF/ANTICIPE avec les dates.
-- (Ce test aurait attrapé le bug où ANNULE_CLINIQUE était écrasé par la règle des 48 h.)
select p.id_rendez_vous
from {{ ref('stg_rdv_propre') }} p
join {{ ref('rdv_decisions') }} d using (id_rendez_vous)
where d.rang_doublon = 1
  and p.statut <> d.statut_brut
  and not d.f_statut_incoherent_dates
