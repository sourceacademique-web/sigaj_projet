from django.apps import AppConfig


class PersonnesConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'personnes'

    def ready(self):
        from . import signals  # noqa: F401
