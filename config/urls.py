from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Restaura+ · Administração técnica"
admin.site.site_title = "Restaura+"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("apps.core.urls")),
    path("propriedades/", include("apps.propriedades.urls")),
    path("monitoramento/", include("apps.monitoramento.urls")),
    path("carbono/", include("apps.carbono.urls")),
    path("financiamento/", include("apps.financiamento.urls")),
    path("mercado/", include("apps.mercado.urls")),
    path("relatorios/", include("apps.relatorios.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

handler403 = "apps.core.views.erro_403"
handler404 = "apps.core.views.erro_404"
handler500 = "apps.core.views.erro_500"
