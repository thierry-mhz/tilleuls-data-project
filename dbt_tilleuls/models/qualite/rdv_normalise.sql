{# Étape A : on met tout dans le bon type et la bonne écriture, SANS rien jeter.
   On garde aussi les valeurs d'origine (_brute) pour pouvoir expliquer chaque correction. #}
with brut as (
    select
        *,
        row_number() over (
            partition by id_rendez_vous, id_creneau, id_patient_fictif, clinique, specialite, id_medecin,
                         date_reservation, canal_reservation, date_heure_rendez_vous, type_rdv, rappel_envoye,
                         date_heure_annulation, statut, est_reattribution, id_rdv_remplace
            order by _charge_le
        ) as rang_doublon
    from {{ source('raw', 'fact_rendez_vous') }}
),

casted as (
    select
        b.id_rendez_vous,
        b.rang_doublon,
        b.id_creneau,
        b.id_patient_fictif                                                                  as id_patient_brut,
        'PAT-' || lpad(regexp_replace(b.id_patient_fictif, '[^0-9]', '', 'g'), 5, '0')       as id_patient_fictif,
        b.clinique                                                                           as clinique_brute,
        c.clinique                                                                           as clinique,
        b.specialite,
        b.id_medecin,
        b.date_reservation::date                                                             as date_reservation,
        b.canal_reservation,
        b.date_heure_rendez_vous::timestamp                                                  as date_heure_rendez_vous,
        b.type_rdv,
        b.rappel_envoye,
        nullif(b.date_heure_annulation, '')::timestamp                                       as date_heure_annulation,
        b.statut                                                                             as statut_brut,
        b.est_reattribution::int                                                             as est_reattribution,
        nullif(b.id_rdv_remplace, '')                                                        as id_rdv_remplace
    from brut b
    left join {{ ref('stg_clinique') }} c
        on lower(replace(trim(b.clinique), ' ', '_')) = lower(c.clinique)
)

select
    *,
    extract(epoch from (date_heure_rendez_vous - date_heure_annulation)) / 60 as minutes_avant_rdv,
    -- règle validée : moins de 48 h avant le rendez-vous = tardive (jour même inclus)
    -- uniquement pour les annulations PATIENT : une annulation décidée par la clinique reste ANNULE_CLINIQUE
    case
        when date_heure_annulation is null or statut_brut not in ('ANNULE_PATIENT_TARDIF', 'ANNULE_PATIENT_ANTICIPE') then null
        when extract(epoch from (date_heure_rendez_vous - date_heure_annulation)) / 60 < 2880
            then 'ANNULE_PATIENT_TARDIF'
        else 'ANNULE_PATIENT_ANTICIPE'
    end as statut_selon_48h
from casted
