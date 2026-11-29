import json

from django import forms
from django.forms import inlineformset_factory

from apps.core import geo
from apps.core.forms import FormRestaura
from apps.core.models import Perfil, Usuario

from .models import (
    Agricultor, Atividade, DiagnosticoAmbiental, Especie, PlanoEspecie, PlanoRestauracao, Propriedade, ZonaUsoSolo,
)


class CampoGeoJSON(forms.CharField):
    widget = forms.Textarea

    def __init__(self, *args, **kwargs):
        kwargs.setdefault("required", False)
        super().__init__(*args, **kwargs)
        self.widget.attrs.update({"rows": 3, "class": "geojson", "spellcheck": "false", "style": "font-family:monospace;font-size:12px"})

    def prepare_value(self, value):
        if isinstance(value, (dict, list)):
            return json.dumps(value)
        return value

    def to_python(self, value):
        value = super().to_python(value)
        if not value:
            return None
        try:
            dados = json.loads(value)
        except ValueError as exc:
            raise forms.ValidationError("GeoJSON inválido.") from exc
        g = geo.carregar(dados)
        erro = geo.validar_poligono(g)
        if erro:
            raise forms.ValidationError(erro)
        return g


class AgricultorForm(FormRestaura):
    class Meta:
        model = Agricultor
        fields = ["nome", "cpf_cnpj", "telefone", "email", "municipio", "uf", "associacao", "tipo_produtor", "usuario", "observacoes"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        ocupados = Agricultor.objects.exclude(pk=self.instance.pk).exclude(usuario=None).values_list("usuario_id", flat=True)
        self.fields["usuario"].queryset = Usuario.objects.filter(perfil=Perfil.AGRICULTOR).exclude(pk__in=ocupados)
        self.fields["usuario"].help_text = "Conta com perfil Agricultor que poderá acessar as propriedades deste cadastro."


CAMPOS_PROPRIEDADE = [
    "nome", "agricultor", "municipio", "uf", "bioma", "codigo_car", "status",
    "area_total_ha", "area_degradada_ha", "area_vegetacao_ha", "area_restauracao_ha",
    "latitude", "longitude", "geometria", "tecnicos", "descricao",
]
CAMPOS_TECNICO = ["bioma", "area_degradada_ha", "area_vegetacao_ha", "area_restauracao_ha", "latitude", "longitude", "geometria", "descricao"]
CAMPOS_AGRICULTOR = ["codigo_car", "descricao"]


class PropriedadeForm(FormRestaura):
    geometria = CampoGeoJSON(
        label="Delimitação (GeoJSON)",
        help_text="Desenhe o polígono no mapa acima ou cole um GeoJSON (WGS84). A área do polígono é calculada e comparada à área declarada.",
    )

    class Meta:
        model = Propriedade
        fields = CAMPOS_PROPRIEDADE
        widgets = {"tecnicos": forms.CheckboxSelectMultiple}

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["tecnicos"].queryset = Usuario.objects.filter(perfil=Perfil.TECNICO)
        self.fields["nome"].secao = "Identificação"
        self.fields["area_total_ha"].secao = "Áreas (hectares)"
        self.fields["latitude"].secao = "Localização"
        if usuario and not usuario.e_admin:
            permitidos = CAMPOS_TECNICO if usuario.e_tecnico else CAMPOS_AGRICULTOR
            for nome in list(self.fields):
                if nome not in permitidos:
                    self.fields.pop(nome)
            if "latitude" in self.fields:
                self.fields["latitude"].secao = "Localização"
            if "area_degradada_ha" in self.fields:
                self.fields["area_degradada_ha"].secao = "Áreas (hectares)"
        if not self.instance.pk and "status" in self.fields:
            self.fields["status"].initial = Propriedade.Status.CADASTRADA
            self.fields["status"].disabled = True
            self.fields["status"].help_text = "Toda propriedade nova começa como Cadastrada."

    def clean(self):
        dados = super().clean()
        g = dados.get("geometria")
        total = dados.get("area_total_ha", self.instance.area_total_ha if self.instance.pk else None)
        if g and total:
            calculada = geo.area_ha(g)
            if calculada and abs(float(total) - calculada) / calculada > 0.25:
                self.add_error(
                    "area_total_ha",
                    f"A área declarada ({total} ha) difere mais de 25% da área do polígono ({calculada:.1f} ha). Confira a delimitação.",
                )
        return dados


class StatusForm(forms.Form):
    status = forms.ChoiceField(label="Novo status", choices=Propriedade.Status.choices)
    justificativa = forms.CharField(label="Justificativa", widget=forms.Textarea(attrs={"rows": 3}))


class DiagnosticoForm(FormRestaura):
    class Meta:
        model = DiagnosticoAmbiental
        fields = [
            "data", "nivel_degradacao", "potencial_regeneracao", "solo", "recursos_hidricos",
            "vegetacao_remanescente", "historico_uso", "historico_fogo", "recomendacoes",
        ]


class PlanoForm(FormRestaura):
    class Meta:
        model = PlanoRestauracao
        fields = ["titulo", "modelo", "area_ha", "status", "data_inicio", "data_fim", "custo_estimado", "objetivo", "cronograma"]


class PlanoEspecieForm(forms.ModelForm):
    class Meta:
        model = PlanoEspecie
        fields = ["especie", "quantidade_mudas"]


PlanoEspecieFormSet = inlineformset_factory(
    PlanoRestauracao, PlanoEspecie, form=PlanoEspecieForm, extra=3, can_delete=True, min_num=0
)


class AtividadeForm(FormRestaura):
    class Meta:
        model = Atividade
        fields = ["tipo", "data", "responsavel", "descricao"]


class ZonaForm(FormRestaura):
    geometria = CampoGeoJSON(label="Polígono (GeoJSON)", required=True, help_text="Desenhe a zona no mapa.")

    class Meta:
        model = ZonaUsoSolo
        fields = ["classe", "fonte", "data_referencia", "geometria"]


class EspecieForm(FormRestaura):
    class Meta:
        model = Especie
        fields = ["nome_popular", "nome_cientifico", "grupo", "nativa", "uso_produtivo", "densidade_madeira", "fonte_densidade"]
