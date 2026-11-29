from django.urls import path

from . import views

app_name = "mercado"

urlpatterns = [
    path("", views.projetos, name="projetos"),
    path("novo/", views.projeto_form, name="projeto_novo"),
    path("creditos/", views.creditos, name="creditos"),
    path("auditoras/", views.auditoras, name="auditoras"),
    path("auditoras/nova/", views.auditora_form, name="auditora_nova"),
    path("auditoras/<int:pk>/editar/", views.auditora_form, name="auditora_editar"),
    path("padroes/novo/", views.padrao_form, name="padrao_novo"),
    path("padroes/<int:pk>/editar/", views.padrao_form, name="padrao_editar"),
    path("<int:pk>/", views.projeto, name="projeto"),
    path("<int:pk>/editar/", views.projeto_form, name="projeto_editar"),
    path("<int:pk>/avancar/", views.avancar, name="avancar"),
    path("<int:pk>/elegibilidade/", views.elegibilidade, name="elegibilidade"),
    path("<int:pk>/checklist/novo/", views.checklist_novo, name="checklist_novo"),
    path("checklist/<int:pk>/", views.checklist_item, name="checklist_item"),
    path("<int:pk>/contrato/", views.contrato_form, name="contrato_novo"),
    path("<int:pk>/contrato/<int:obj_pk>/", views.contrato_form, name="contrato_editar"),
    path("<int:pk>/consentimento/", views.consentimento_form, name="consentimento_novo"),
    path("<int:pk>/consentimento/<int:obj_pk>/", views.consentimento_form, name="consentimento_editar"),
    path("<int:pk>/auditoria/", views.auditoria_form, name="auditoria_nova"),
    path("<int:pk>/auditoria/<int:obj_pk>/", views.auditoria_form, name="auditoria_editar"),
    path("<int:pk>/emissao/", views.emissao_form, name="emissao_nova"),
    path("<int:pk>/transacao/", views.transacao_form, name="transacao_nova"),
    path("<int:pk>/distribuicao/", views.distribuicao_form, name="distribuicao_nova"),
]
