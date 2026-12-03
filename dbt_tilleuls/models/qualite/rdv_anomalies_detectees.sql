{# Une ligne par (rendez-vous, type d'anomalie détectée), pour comparer au catalogue officiel. #}
select distinct id_rendez_vous, type_anomalie, traitement
from (
    select id_rendez_vous, 'DOUBLON_EXACT'           as type_anomalie, 'supprimé'   as traitement from {{ ref('rdv_decisions') }} where f_doublon_exact
    union all select id_rendez_vous, 'CLINIQUE_ORTHOGRAPHE',    'corrigé'    from {{ ref('rdv_decisions') }} where f_clinique_orthographe
    union all select id_rendez_vous, 'FORMAT_ID_PATIENT',       'corrigé'    from {{ ref('rdv_decisions') }} where f_format_id_patient
    union all select id_rendez_vous, 'STATUT_INCOHERENT_DATES', 'corrigé'    from {{ ref('rdv_decisions') }} where f_statut_incoherent_dates
    union all select id_rendez_vous, 'STATUT_MANQUANT',         'quarantaine' from {{ ref('rdv_decisions') }} where f_statut_manquant
    union all select id_rendez_vous, 'RESERVATION_APRES_RDV',   'quarantaine' from {{ ref('rdv_decisions') }} where f_reservation_apres_rdv
    union all select id_rendez_vous, 'ANNULATION_SUR_HONORE',   'quarantaine' from {{ ref('rdv_decisions') }} where f_annulation_sur_honore
    union all select id_rendez_vous, 'RDV_JOUR_FERME',          'quarantaine' from {{ ref('rdv_decisions') }} where f_rdv_jour_ferme
    union all select id_rendez_vous, 'CONFLIT_PATIENT',         'quarantaine' from {{ ref('rdv_decisions') }} where f_conflit_patient
) t
