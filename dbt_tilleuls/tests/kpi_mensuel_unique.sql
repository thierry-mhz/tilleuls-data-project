select mois, clinique, specialite from {{ ref('kpi_mensuel') }}
group by 1, 2, 3 having count(*) > 1
