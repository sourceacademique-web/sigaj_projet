from django.apps import AppConfig


class SigajConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'sigaj'

    def ready(self):
        from . import signals  # noqa: F401
