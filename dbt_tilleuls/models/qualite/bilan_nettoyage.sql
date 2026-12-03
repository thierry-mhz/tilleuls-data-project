{# Le compte doit tomber juste : brut = conservé + corrigé + rejeté + doublons supprimés. #}
select decision, count(*) as nb_lignes,
       round(100.0 * count(*) / sum(count(*)) over (), 2) as pourcentage
from {{ ref('rdv_decisions') }}
group by 1
order by 2 desc
