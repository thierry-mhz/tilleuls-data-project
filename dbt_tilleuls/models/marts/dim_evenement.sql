{# Événements validés, prêts à joindre : "TOUTES" est développé en une ligne par clinique, id_medecin vide = null. #}
select
    e.id_evenement,
    c.clinique,
    nullif(trim(e.id_medecin), '')   as id_medecin,
    e.date_debut,
    e.date_fin,
    e.cause,
    e.traitement_kpi
from {{ ref('evenements_valides') }} e
join {{ ref('dim_clinique') }} c
  on e.clinique = 'TOUTES' or e.clinique = c.clinique
