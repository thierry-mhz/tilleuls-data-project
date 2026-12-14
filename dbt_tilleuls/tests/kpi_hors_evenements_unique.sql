select mois, clinique, specialite, count(*) from {{ ref('kpi_mensuel_hors_evenements') }} group by 1, 2, 3 having count(*) > 1
