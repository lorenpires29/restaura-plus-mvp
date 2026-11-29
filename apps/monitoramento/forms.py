from datetime import date, timedelta

from django import forms

from apps.core import permissoes
from apps.core.forms import FormRestaura

from .models import Alerta, Evidencia, FonteDado, VisitaTecnica


class AlertaForm(FormRestaura):
    class Meta:
        model = Alerta
        fields = ["propriedade", "tipo", "titulo", "data", "prioridade", "fonte", "referencia_fonte", "latitude", "longitude", "descricao"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["propriedade"].queryset = permissoes.propriedades_visiveis(usuario)
        # fontes automáticas (satélite) não podem ser escolhidas à mão
        manuais = [FonteDado.VISTORIA, FonteDado.AGRICULTOR, FonteDado.MANUAL]
        self.fields["fonte"].choices = [(v, r) for v, r in FonteDado.choices if v in manuais]
        if usuario and usuario.e_agricultor:
            self.fields["fonte"].initial = FonteDado.AGRICULTOR
            self.fields["fonte"].disabled = True
            self.fields.pop("prioridade")
        self.fields["latitude"].help_text = "Opcional. Ponto da ocorrência; se vazio, usa o centro da propriedade."

    def clean(self):
        dados = super().clean()
        if dados.get("tipo") == Alerta.Tipo.FOCO_CALOR and dados.get("fonte") != FonteDado.VISTORIA:
            self.add_error("tipo", "Foco de calor registrado à mão precisa vir de vistoria. Focos de satélite entram pela importação do INPE.")
        return dados


class TratamentoForm(forms.Form):
    status = forms.ChoiceField(label="Novo status", choices=Alerta.Status.choices)
    comentario = forms.CharField(label="O que foi verificado ou feito", widget=forms.Textarea(attrs={"rows": 3}))


class VisitaForm(FormRestaura):
    class Meta:
        model = VisitaTecnica
        fields = ["propriedade", "data", "objetivo", "alerta", "observacoes", "recomendacoes"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        props = permissoes.propriedades_visiveis(usuario)
        self.fields["propriedade"].queryset = props
        self.fields["alerta"].queryset = Alerta.objects.filter(propriedade__in=props).exclude(status="RESOLVIDO")
        self.fields["alerta"].required = False


class EvidenciaForm(FormRestaura):
    class Meta:
        model = Evidencia
        fields = ["imagem", "tipo", "legenda", "data", "visita", "alerta", "latitude", "longitude"]

    def __init__(self, *args, propriedade=None, **kwargs):
        super().__init__(*args, **kwargs)
        if propriedade is not None:
            self.fields["visita"].queryset = propriedade.visitas.all()
            self.fields["alerta"].queryset = propriedade.alertas.all()


class ConsultaSateliteForm(forms.Form):
    inicio = forms.DateField(label="De", widget=forms.DateInput(attrs={"type": "date"}))
    fim = forms.DateField(label="Até", widget=forms.DateInput(attrs={"type": "date"}))

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        hoje = date.today()
        self.fields["inicio"].initial = hoje - timedelta(days=90)
        self.fields["fim"].initial = hoje

    def clean(self):
        d = super().clean()
        if d.get("inicio") and d.get("fim"):
            if d["inicio"] > d["fim"]:
                raise forms.ValidationError("A data inicial é posterior à final.")
            if (d["fim"] - d["inicio"]).days > 400:
                raise forms.ValidationError("Consulte no máximo 400 dias por vez.")
        return d


class ImportarINPEForm(forms.Form):
    dia = forms.DateField(label="Dia dos focos", widget=forms.DateInput(attrs={"type": "date"}), initial=lambda: date.today() - timedelta(days=1))
