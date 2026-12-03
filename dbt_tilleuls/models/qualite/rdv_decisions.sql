{{ config(materialized='table') }}
{# Étape C : la décision pour chaque ligne : CONSERVER / CORRIGER puis conserver / REJETER / SUPPRIMER (doublon) #}
select
    *,
    (f_statut_manquant or f_reservation_apres_rdv or f_annulation_sur_honore
        or f_rdv_jour_ferme or f_conflit_patient or f_clinique_inconnue)                  as est_rejete,
    concat_ws(' | ',
        case when f_statut_manquant         then 'STATUT_MANQUANT' end,
        case when f_reservation_apres_rdv   then 'RESERVATION_APRES_RDV' end,
        case when f_annulation_sur_honore   then 'ANNULATION_SUR_HONORE' end,
        case when f_rdv_jour_ferme          then 'RDV_JOUR_FERME' end,
        case when f_conflit_patient         then 'CONFLIT_PATIENT' end,
        case when f_clinique_inconnue       then 'CLINIQUE_INCONNUE' end
    )                                                                                      as motif_rejet,
    case
        when rang_doublon > 1 then 'SUPPRIME_DOUBLON'
        when (f_statut_manquant or f_reservation_apres_rdv or f_annulation_sur_honore
              or f_rdv_jour_ferme or f_conflit_patient or f_clinique_inconnue) then 'REJETE'
        when (f_clinique_orthographe or f_format_id_patient or f_statut_incoherent_dates) then 'CORRIGE'
        else 'CONSERVE'
    end                                                                                    as decision
from {{ ref('rdv_controles') }}
