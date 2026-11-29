from django.urls import path

from . import views

app_name = "relatorios"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("propriedade/<int:pk>/perfil.pdf", views.propriedade, name="propriedade"),
    path("propriedade/<int:pk>/checklist-documental.pdf", views.checklist_documental, name="checklist_documental"),
    path("propriedade/<int:pk>/pre-elegibilidade.pdf", views.pre_elegibilidade, name="pre_elegibilidade"),
    path("propriedade/<int:pk>/diagnostico.pdf", views.diagnostico, name="diagnostico"),
    path("propriedade/<int:pk>/plano.pdf", views.plano, name="plano"),
    path("propriedade/<int:pk>/monitoramento.pdf", views.monitoramento, name="monitoramento"),
    path("propriedade/<int:pk>/carbono.pdf", views.carbono, name="carbono"),
    path("inventario/<int:pk>.pdf", views.inventario, name="inventario"),
    path("projeto/<int:pk>/prestacao-de-contas.pdf", views.prestacao, name="prestacao"),
    path("projeto/<int:pk>/impacto.pdf", views.impacto, name="impacto"),
    path("carbono/<int:pk>/situacao-documental.pdf", views.certificacao, name="certificacao"),
]
