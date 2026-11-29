from django.urls import path

from . import views

app_name = "monitoramento"

urlpatterns = [
    path("", views.mapa, name="mapa"),
    path("inpe/importar/", views.importar_inpe, name="importar_inpe"),
    path("alertas/", views.alertas, name="alertas"),
    path("alertas/novo/", views.alerta_novo, name="alerta_novo"),
    path("alertas/<int:pk>/", views.alerta, name="alerta"),
    path("alertas/<int:pk>/tratar/", views.alerta_tratar, name="alerta_tratar"),
    path("visitas/", views.visitas, name="visitas"),
    path("visitas/nova/", views.visita_nova, name="visita_nova"),
    path("propriedade/<int:pk>/evidencia/", views.evidencia_nova, name="evidencia_nova"),
    path("propriedade/<int:pk>/satelite/", views.consulta_satelite, name="consulta_satelite"),
    path("propriedade/<int:pk>/comparar/", views.comparar, name="comparar"),
    path("propriedade/<int:pk>/imagem.png", views.imagem_satelite, name="imagem_satelite"),
]
