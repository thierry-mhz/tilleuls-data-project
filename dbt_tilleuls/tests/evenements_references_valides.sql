-- Un événement doit pointer vers une clinique (ou TOUTES) et un médecin qui existent, le médecin doit travailler dans cette clinique,
-- et la fin ne peut pas précéder le début. Toute ligne renvoyée = une ligne du seed à corriger.
select e.id_evenement, e.clinique, e.id_medecin, e.date_debut, e.date_fin
from {{ ref('evenements_valides') }} e
left join {{ ref('dim_medecin') }} m on m.id_medecin = nullif(trim(e.id_medecin), '')
where e.date_fin < e.date_debut
   or (e.clinique <> 'TOUTES' and e.clinique not in (select clinique from {{ ref('dim_clinique') }}))
   or (nullif(trim(e.id_medecin), '') is not null and m.id_medecin is null)
   or (nullif(trim(e.id_medecin), '') is not null and e.clinique = 'TOUTES')
   or (m.id_medecin is not null and e.clinique <> m.clinique)
