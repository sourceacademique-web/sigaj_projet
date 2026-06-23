from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Institution, Personnel


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def ensure_superuser_has_personnel(sender, instance, **kwargs):
    if not instance.is_superuser or hasattr(instance, 'personnel'):
        return
    institution, _ = Institution.objects.get_or_create(
        nom="Administration système",
        defaults={'type_institution': 'direction', 'ville': ''},
    )
    Personnel.objects.create(
        user=instance,
        matricule=f"ADMIN-{instance.pk}",
        role=Personnel.ROLE_ADMIN,
        institution=institution,
        actif=True,
    )
