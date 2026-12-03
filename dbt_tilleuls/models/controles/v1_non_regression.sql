{{ config(tags=['v1']) }}
{# Mêmes formules (macro kpi_agg) appliquées au jeu d'essai v1 : doit redonner les totaux de contrôle validés.
   Pour l'activer : copier le CSV v1 dans data/v1_rendez_vous.csv puis relancer charger_raw.py. #}
select 'v1' as jeu, {{ kpi_agg('statut') }}
from {{ source('raw', 'v1_rendez_vous') }}
