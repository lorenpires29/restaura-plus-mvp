from django.urls import path

from . import landing, views

app_name = "core"

urlpatterns = [
    path("", landing.pagina_inicial, name="inicio_publico"),
    path("metricas/acessos/", landing.metricas_publicas, name="metricas_publicas"),
    path("contato/", landing.enviar_contato, name="contato_publico"),
    path("painel/", views.inicio, name="inicio"),
    path("entrar/", views.Login.as_view(), name="login"),
    path("sair/", views.Logout.as_view(), name="logout"),
    path("notificacoes/<int:pk>/", views.notificacao, name="notificacao"),
    path("notificacoes/lidas/", views.notificacoes_lidas, name="notificacoes_lidas"),
    path("gestao/contatos/", views.contatos_interesse, name="contatos_interesse"),
    path("gestao/contatos/<int:pk>/situacao/", views.contato_interesse_situacao, name="contato_interesse_situacao"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/novo/", views.usuario_form, name="usuario_novo"),
    path("usuarios/<int:pk>/editar/", views.usuario_form, name="usuario_editar"),
    path("historico/", views.historico, name="historico"),
    path("integracoes/", views.integracoes, name="integracoes"),
    path("documentos/<str:tipo>/<int:pk>/novo/", views.documento_novo, name="documento_novo"),
    path("documentos/<int:pk>/baixar/", views.documento_baixar, name="documento_baixar"),
    path("documentos/<int:pk>/situacao/", views.documento_situacao, name="documento_situacao"),
]
