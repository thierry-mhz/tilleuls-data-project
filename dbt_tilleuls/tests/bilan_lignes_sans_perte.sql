-- Aucune ligne ne doit disparaître sans trace : brut = propre + quarantaine + doublons supprimés.
with b as (
    select
        (select count(*) from {{ source('raw', 'fact_rendez_vous') }})                          as brut,
        (select count(*) from {{ ref('stg_rdv_propre') }})                                      as propre,
        (select count(*) from {{ ref('rdv_quarantaine') }})                                     as quarantaine,
        (select count(*) from {{ ref('rdv_decisions') }} where decision = 'SUPPRIME_DOUBLON')   as doublons
)
select * from b where brut <> propre + quarantaine + doublons
