from django.urls import path

from . import views

app_name = "propriedades"

urlpatterns = [
    path("", views.lista, name="lista"),
    path("nova/", views.form, name="nova"),
    path("<int:pk>/", views.detalhe, name="detalhe"),
    path("<int:pk>/editar/", views.form, name="editar"),
    path("<int:pk>/status/", views.mudar_status, name="status"),
    path("<int:pk>/excluir/", views.excluir, name="excluir"),
    path("<int:pk>/diagnostico/novo/", views.diagnostico_form, name="diagnostico_novo"),
    path("<int:pk>/diagnostico/<int:diag_pk>/editar/", views.diagnostico_form, name="diagnostico_editar"),
    path("<int:pk>/plano/novo/", views.plano_form, name="plano_novo"),
    path("<int:pk>/plano/<int:plano_pk>/editar/", views.plano_form, name="plano_editar"),
    path("<int:pk>/atividade/nova/", views.atividade_nova, name="atividade_nova"),
    path("<int:pk>/zona/nova/", views.zona_nova, name="zona_nova"),
    path("agricultores/", views.agricultores, name="agricultores"),
    path("agricultores/novo/", views.agricultor_form, name="agricultor_novo"),
    path("agricultores/<int:pk>/editar/", views.agricultor_form, name="agricultor_editar"),
    path("agricultores/<int:pk>/excluir/", views.agricultor_excluir, name="agricultor_excluir"),
]
