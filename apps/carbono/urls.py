from django.urls import path

from . import views

app_name = "carbono"

urlpatterns = [
    path("", views.painel, name="painel"),
    path("plantios/", views.plantios, name="plantios"),
    path("plantios/novo/", views.plantio_novo, name="plantio_novo"),
    path("plantios/<int:pk>/excluir/", views.plantio_excluir, name="plantio_excluir"),
    path("inventarios/", views.inventarios, name="inventarios"),
    path("inventarios/novo/", views.inventario_novo, name="inventario_novo"),
    path("inventarios/<int:pk>/", views.inventario, name="inventario"),
    path("inventarios/<int:pk>/recalcular/", views.recalcular, name="recalcular"),
    path("medicoes/<int:pk>/excluir/", views.medicao_excluir, name="medicao_excluir"),
    path("especies/", views.especies, name="especies"),
    path("especies/nova/", views.especie_form, name="especie_nova"),
    path("especies/<int:pk>/editar/", views.especie_form, name="especie_editar"),
    path("especies/<int:pk>/excluir/", views.especie_excluir, name="especie_excluir"),
    path("metodologia/", views.metodologias, name="metodologias"),
]
