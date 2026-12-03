{# Étape B : un drapeau (vrai/faux) par règle de qualité. Rien n'est supprimé ici.
   - f_* "corrigeable" : on sait quoi faire (déduplication, écriture, règle des 48 h)
   - f_* "rejet"       : on ne peut pas deviner la bonne valeur -> quarantaine #}
with n as (
    select * from {{ ref('rdv_normalise') }}
),

-- rendez-vous "vivants" (non annulés) d'un même patient au même instant
conflits as (
    select id_patient_fictif, date_heure_rendez_vous
    from n
    where rang_doublon = 1
      and coalesce(statut_brut, '') not in ('ANNULE_PATIENT_TARDIF', 'ANNULE_PATIENT_ANTICIPE', 'ANNULE_CLINIQUE')
    group by 1, 2
    having count(*) > 1
),

jours_fermes as (
    select date, null::text as clinique from {{ ref('stg_calendrier') }} where est_ferie or not est_jour_semaine
    union all
    select d::date, case when f.clinique = 'TOUTES' then null else f.clinique end as clinique
    from {{ ref('stg_fermetures') }} f,
         generate_series(f.date_debut, f.date_fin, interval '1 day') as d
)

select
    n.*,

    -- corrigeables
    (n.rang_doublon > 1)                                                                   as f_doublon_exact,
    (n.clinique is not null and n.clinique_brute <> n.clinique)                            as f_clinique_orthographe,
    (n.id_patient_brut !~ '^PAT-[0-9]{5}$')                                                as f_format_id_patient,
    (n.statut_brut in ('ANNULE_PATIENT_TARDIF', 'ANNULE_PATIENT_ANTICIPE')
        and n.statut_brut <> n.statut_selon_48h)                                           as f_statut_incoherent_dates,

    -- rejets
    (n.statut_brut is null)                                                                as f_statut_manquant,
    (n.date_reservation > n.date_heure_rendez_vous::date)                                  as f_reservation_apres_rdv,
    (n.statut_brut in ('HONORE', 'ABSENT') and n.date_heure_annulation is not null)        as f_annulation_sur_honore,
    exists (
        select 1 from jours_fermes j
        where j.date = n.date_heure_rendez_vous::date
          and (j.clinique is null or j.clinique = n.clinique)
    )                                                                                      as f_rdv_jour_ferme,
    (cf.id_patient_fictif is not null
        and coalesce(n.statut_brut, '') not in ('ANNULE_PATIENT_TARDIF', 'ANNULE_PATIENT_ANTICIPE', 'ANNULE_CLINIQUE')
    )                                                                                      as f_conflit_patient,
    (n.clinique is null)                                                                   as f_clinique_inconnue
from n
left join conflits cf
    on cf.id_patient_fictif = n.id_patient_fictif
   and cf.date_heure_rendez_vous = n.date_heure_rendez_vous
