select 1 from (
    select (select count(*) from {{ ref('fct_rendez_vous') }}) as a, (select count(*) from {{ ref('stg_rdv_propre') }}) as b
) x where a <> b
