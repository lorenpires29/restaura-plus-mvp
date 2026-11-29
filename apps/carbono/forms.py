from django import forms

from apps.core import permissoes
from apps.core.forms import FormRestaura
from apps.propriedades.models import PlanoRestauracao

from .models import Inventario, MedicaoArvore, Metodologia, Plantio


class PlantioForm(FormRestaura):
    class Meta:
        model = Plantio
        fields = ["propriedade", "plano", "especie", "quantidade", "data", "area_ha", "responsavel", "observacao"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        props = permissoes.propriedades_visiveis(usuario)
        self.fields["propriedade"].queryset = props
        self.fields["plano"].queryset = PlanoRestauracao.objects.filter(propriedade__in=props)
        self.fields["area_ha"].help_text = "A soma dos plantios não pode passar da área destinada à restauração."

    def clean(self):
        dados = super().clean()
        plano, prop = dados.get("plano"), dados.get("propriedade")
        if plano and prop and plano.propriedade_id != prop.pk:
            self.add_error("plano", "O plano escolhido é de outra propriedade.")
        return dados


class InventarioForm(FormRestaura):
    class Meta:
        model = Inventario
        fields = ["propriedade", "data", "metodologia", "numero_parcelas", "area_amostrada_ha", "area_representada_ha", "observacoes"]

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["propriedade"].queryset = permissoes.propriedades_visiveis(usuario)
        self.fields["metodologia"].queryset = Metodologia.objects.filter(ativa=True)


class MedicaoForm(forms.ModelForm):
    class Meta:
        model = MedicaoArvore
        fields = ["parcela", "plaqueta", "especie", "dap_cm", "altura_m", "viva"]
        widgets = {"dap_cm": forms.NumberInput(attrs={"step": "0.1"}), "altura_m": forms.NumberInput(attrs={"step": "0.1"})}
