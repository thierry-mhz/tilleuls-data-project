-- Un rendez-vous (ou créneau) marqué "à exclure" doit avoir au moins un événement ; et pas de ligne dupliquée par la jointure.
select 'rdv exclu sans evenement' as probleme, id_rendez_vous as cle from {{ ref('fct_rendez_vous') }}
where est_a_exclure_des_kpi = 1 and evenements is null
union all
select 'creneau exclu sans evenement', id_creneau from {{ ref('fct_creneaux') }}
where est_a_exclure_des_kpi = 1 and evenements is null
