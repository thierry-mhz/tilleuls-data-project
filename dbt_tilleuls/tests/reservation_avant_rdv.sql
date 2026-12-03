select id_rendez_vous from {{ ref('stg_rdv_propre') }}
where date_reservation > date_heure_rendez_vous::date
