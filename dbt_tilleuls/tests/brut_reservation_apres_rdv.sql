{{ config(severity='warn') }}
-- AVERTISSEMENT : réservations postérieures au rendez-vous dans le BRUT.
select id_rendez_vous from {{ source('raw', 'fact_rendez_vous') }}
where date_reservation::date > date_heure_rendez_vous::timestamp::date
