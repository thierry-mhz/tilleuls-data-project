-- Date d'annulation présente <=> statut annulé ; et annulation toujours avant le rendez-vous.
select id_rendez_vous from {{ ref('stg_rdv_propre') }}
where (statut like 'ANNULE%') <> (date_heure_annulation is not null)
   or date_heure_annulation >= date_heure_rendez_vous
