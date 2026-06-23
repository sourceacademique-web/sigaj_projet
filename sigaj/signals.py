from django.contrib.auth.signals import user_logged_in, user_logged_out, user_login_failed
from django.dispatch import receiver

from .models import JournalAudit
from .security import write_audit_log


@receiver(user_logged_in)
def log_connexion(sender, request, user, **kwargs):
    write_audit_log(request, JournalAudit.ACTION_CONNEXION, personnel=getattr(user, 'personnel', None))


@receiver(user_logged_out)
def log_deconnexion(sender, request, user, **kwargs):
    if user is None:
        return
    write_audit_log(request, JournalAudit.ACTION_DECONNEXION, personnel=getattr(user, 'personnel', None))


@receiver(user_login_failed)
def log_echec_connexion(sender, credentials, request=None, **kwargs):
    if request is None:
        return
    username = credentials.get('username', 'inconnu')
    write_audit_log(
        request,
        JournalAudit.ACTION_ECHEC_CONNEXION,
        motif=f"Échec d'authentification pour « {username} »",
    )
