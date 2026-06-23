from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', include('dashboard.urls')),
    path('sigaj/', include('sigaj.urls')),
]

if settings.DEBUG:
    # Rechargement automatique du navigateur (dev local uniquement, cf.
    # settings.py) et service direct des fichiers media — jamais en
    # production, où un serveur web dédié doit s'en charger.
    urlpatterns += [path('__reload__/', include('django_browser_reload.urls'))]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
