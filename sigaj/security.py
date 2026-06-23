"""Couche transversale de sécurité du SIGAJ : traçabilité forcée, verrou
territorial et signature électronique des actes du magistrat.

Ces fonctions sont volontairement regroupées hors des vues pour qu'elles
restent invariantes : aucune vue ne doit pouvoir "oublier" d'appeler
``write_audit_log`` avant de committer une action sensible.
"""

import hashlib
from datetime import datetime, timezone

from django.contrib.auth.hashers import check_password
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import PermissionDenied

from personnes.models import Personnel

from .models import JournalAudit


def client_ip(request):
    """Adresse IP réelle du poste, en tenant compte d'un éventuel proxy local
    (passerelle API du micro-serveur de juridiction)."""
    forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if forwarded:
        return forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR')


def client_location(request):
    """Position GPS transmise (best-effort) par le terminal via la
    géolocalisation navigateur. Absente si l'utilisateur l'a refusée — ne
    bloque jamais l'action."""
    lat = request.POST.get('gps_lat') or request.GET.get('gps_lat')
    lon = request.POST.get('gps_lon') or request.GET.get('gps_lon')
    if lat and lon:
        return f"{lat},{lon}"
    return ''


def write_audit_log(request, action, obj=None, motif='', personnel=None):
    """Écrit une entrée immuable dans le journal d'audit. Toute exception levée
    ici doit interrompre la transaction appelante : un acte judiciaire qui ne
    peut pas être tracé ne doit jamais être validé (traçabilité forcée)."""
    # request.user peut être absent : Client.login() des tests Django déclenche
    # le signal user_logged_in sur une requête synthétique non passée par
    # l'AuthenticationMiddleware. Ne jamais planter la traçabilité pour autant.
    request_user = getattr(request, 'user', None)
    personnel = personnel or getattr(request_user, 'personnel', None)
    entry = JournalAudit(
        personnel=personnel,
        action=action,
        motif=motif[:255],
        adresse_ip=client_ip(request),
        localisation=client_location(request),
    )
    if obj is not None:
        entry.content_type = ContentType.objects.get_for_model(obj)
        entry.object_id = obj.pk
    entry.save()
    return entry


def enforce_territorial_lock(request, personnel, dossier, motif="Tentative d'accès hors juridiction"):
    """Verrou territorial : un magistrat du parquet ne peut agir que sur les
    dossiers dont il est l'autorité saisie (prosecutor) au sein de sa propre
    juridiction ; les autres rôles habilités (siège, greffier) doivent au
    moins partager la juridiction du dossier. Toute tentative en dehors de ce
    périmètre est journalisée comme un événement d'audit avant de lever un
    403 — conformément à la règle « Jurisdiction_ID » du SIGAJ."""
    if request.user.is_superuser:
        return
    same_institution = dossier.jurisdiction_id == personnel.institution_id
    if personnel.role == Personnel.ROLE_MAGISTRAT_PARQUET:
        authorized = same_institution and dossier.prosecutor_id == personnel.id
    else:
        authorized = same_institution
    if authorized:
        return
    write_audit_log(
        request,
        JournalAudit.ACTION_ACCES_REFUSE,
        dossier,
        motif=f"{motif} (dossier {dossier.case_uuid}, juridiction {dossier.jurisdiction_id})",
        personnel=personnel,
    )
    raise PermissionDenied(
        "Vous n'avez pas compétence sur ce dossier : il relève d'une autre "
        "juridiction ou d'un autre magistrat instructeur."
    )


def verify_biometric_pin(personnel, pin):
    """Vérifie le code de signature électronique (PIN biométrique simulé) du
    magistrat — distinct de son mot de passe de connexion."""
    if not pin or not personnel.biometric_hash:
        return False
    return check_password(pin, personnel.biometric_hash)


def generate_signature_hash(personnel, payload):
    """Calcule l'empreinte de signature électronique d'un acte, liant le
    document au Magistrate_UUID et à son empreinte biométrique, conformément
    au Code du numérique. N'est appelée qu'après confirmation biométrique
    réussie (voir verify_biometric_pin)."""
    timestamp = datetime.now(timezone.utc).isoformat()
    raw = '|'.join([
        str(payload),
        str(personnel.personnel_uuid),
        personnel.biometric_hash,
        timestamp,
    ])
    return hashlib.sha256(raw.encode('utf-8')).hexdigest()


def generate_dual_signature_hash(payload, *signataires):
    """Scellement à double signature (greffier + magistrat) : lie le document
    aux deux profils et à leurs empreintes biométriques, conformément à la
    non-répudiation exigée pour la clôture d'un jugement."""
    timestamp = datetime.now(timezone.utc).isoformat()
    parts = [str(payload)]
    for personnel in signataires:
        parts.append(str(personnel.personnel_uuid))
        parts.append(personnel.biometric_hash)
    parts.append(timestamp)
    return hashlib.sha256('|'.join(parts).encode('utf-8')).hexdigest()
