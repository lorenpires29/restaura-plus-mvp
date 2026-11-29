from django.urls import path

from . import views

app_name = "core"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("entrar/", views.Login.as_view(), name="login"),
    path("sair/", views.Logout.as_view(), name="logout"),
    path("notificacoes/<int:pk>/", views.notificacao, name="notificacao"),
    path("notificacoes/lidas/", views.notificacoes_lidas, name="notificacoes_lidas"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/novo/", views.usuario_form, name="usuario_novo"),
    path("usuarios/<int:pk>/editar/", views.usuario_form, name="usuario_editar"),
    path("historico/", views.historico, name="historico"),
    path("integracoes/", views.integracoes, name="integracoes"),
    path("documentos/<str:tipo>/<int:pk>/novo/", views.documento_novo, name="documento_novo"),
    path("documentos/<int:pk>/baixar/", views.documento_baixar, name="documento_baixar"),
    path("documentos/<int:pk>/situacao/", views.documento_situacao, name="documento_situacao"),
]
