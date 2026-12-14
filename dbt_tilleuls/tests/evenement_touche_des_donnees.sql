{{ config(severity='warn') }}
-- Un événement qui ne touche AUCUN rendez-vous est probablement une faute de frappe (date ou clinique) : il ne ferait rien en silence.
select e.id_evenement
from {{ ref('dim_evenement') }} e
group by e.id_evenement
having not exists (
    select 1 from {{ ref('fct_rendez_vous') }} f
    where f.evenements like '%' || e.id_evenement || '%'
)
