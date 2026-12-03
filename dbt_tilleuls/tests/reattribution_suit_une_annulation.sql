-- Un rendez-vous déclaré "réattribué" doit être un rendez-vous annulé (et jamais honoré/absent).
select id_rendez_vous from {{ ref('fct_rendez_vous') }}
where est_reattribue = 1 and statut in ('HONORE', 'ABSENT')
