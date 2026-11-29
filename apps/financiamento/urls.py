from django.urls import path

from . import views

app_name = "financiamento"

urlpatterns = [
    path("", views.projetos, name="projetos"),
    path("novo/", views.projeto_form, name="projeto_novo"),
    path("<int:pk>/", views.projeto, name="projeto"),
    path("<int:pk>/editar/", views.projeto_form, name="projeto_editar"),
    path("<int:pk>/aporte/", views.aporte_novo, name="aporte_novo"),
    path("<int:pk>/desembolso/", views.desembolso_novo, name="desembolso_novo"),
    path("<int:pk>/marco/", views.marco_novo, name="marco_novo"),
    path("transparencia/", views.transparencia, name="transparencia"),
    path("instituicoes/", views.instituicoes, name="instituicoes"),
    path("instituicoes/nova/", views.instituicao_form, name="instituicao_nova"),
    path("instituicoes/<int:pk>/", views.instituicao, name="instituicao"),
    path("instituicoes/<int:pk>/editar/", views.instituicao_form, name="instituicao_editar"),
    path("instituicoes/<int:pk>/excluir/", views.instituicao_excluir, name="instituicao_excluir"),
]
