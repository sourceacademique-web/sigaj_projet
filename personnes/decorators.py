from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied


def role_required(*roles):
    def decorator(view_func):
        @wraps(view_func)
        @login_required
        def _wrapped(request, *args, **kwargs):
            if request.user.is_superuser:
                return view_func(request, *args, **kwargs)
            personnel = getattr(request.user, 'personnel', None)
            if personnel is None or personnel.role not in roles:
                raise PermissionDenied("Vous n'avez pas le rôle requis pour accéder à cette page.")
            if not personnel.actif:
                raise PermissionDenied(
                    "Ce compte est suspendu ou désactivé : l'accès à cette fonction est bloqué "
                    "jusqu'à régularisation de votre situation administrative."
                )
            return view_func(request, *args, **kwargs)
        return _wrapped
    return decorator
