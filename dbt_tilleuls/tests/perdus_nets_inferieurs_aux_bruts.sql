select * from {{ ref('kpi_mensuel') }}
where n_creneaux_perdus_nets > n_creneaux_perdus_bruts
   or n_creneaux_perdus_bruts - n_creneaux_perdus_reattribues <> n_creneaux_perdus_nets
