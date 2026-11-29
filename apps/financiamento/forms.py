from decimal import Decimal

from django import forms
from django.forms import inlineformset_factory

from apps.core.forms import FormRestaura
from apps.propriedades.models import Propriedade

from .models import Aporte, Desembolso, Instituicao, ItemPlanoAplicacao, MarcoExecucao, ProjetoRestauracao


class InstituicaoForm(FormRestaura):
    class Meta:
        model = Instituicao
        fields = ["nome", "tipo", "cnpj", "responsavel", "email", "telefone", "site", "descricao"]


class ProjetoForm(FormRestaura):
    class Meta:
        model = ProjetoRestauracao
        fields = [
            "nome", "resumo", "status", "publicado", "valor_solicitado", "data_inicio", "prazo",
            "meta_area_ha", "meta_mudas", "propriedades", "descricao", "objetivo",
        ]
        widgets = {"propriedades": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["propriedades"].queryset = Propriedade.objects.exclude(status=Propriedade.Status.SUSPENSA)
        self.fields["propriedades"].help_text = "Propriedades suspensas não aparecem. Um projeto pode agrupar várias propriedades."

    def clean(self):
        d = super().clean()
        if d.get("data_inicio") and d.get("prazo") and d["prazo"] < d["data_inicio"]:
            self.add_error("prazo", "O prazo é anterior ao início.")
        if d.get("publicado") and not d.get("propriedades"):
            self.add_error("publicado", "Para publicar como oportunidade, vincule ao menos uma propriedade.")
        return d


ItemPlanoFormSet = inlineformset_factory(
    ProjetoRestauracao, ItemPlanoAplicacao, fields=["finalidade", "descricao", "valor_previsto"], extra=2, can_delete=True
)


class AporteForm(FormRestaura):
    confirmacao = forms.BooleanField(
        label="Confirmo que este é o registro de um apoio já acordado por contrato ou termo fora da plataforma.",
        required=True,
    )

    class Meta:
        model = Aporte
        fields = ["instituicao", "projeto", "propriedade", "valor", "data", "finalidade", "modalidade", "referencia_contrato", "observacao"]

    def __init__(self, *args, usuario=None, projeto=None, **kwargs):
        super().__init__(*args, **kwargs)
        if projeto is not None:
            self.fields["projeto"].initial = projeto.pk
            self.fields["projeto"].widget = forms.HiddenInput()
            self.fields["propriedade"].queryset = projeto.propriedades.all()
        else:
            self.fields["propriedade"].queryset = Propriedade.objects.filter(projetos__isnull=False).distinct()
        if usuario is not None and usuario.e_investidor:
            self.fields.pop("instituicao")
            self.fields["projeto"].queryset = ProjetoRestauracao.objects.filter(publicado=True)
        self.fields["valor"].widget.attrs.update({"min": "1", "step": "0.01"})


class DesembolsoForm(FormRestaura):
    class Meta:
        model = Desembolso
        fields = ["propriedade", "finalidade", "descricao", "valor", "data", "favorecido"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.projeto = projeto
        self.instance.projeto = projeto
        self.fields["propriedade"].queryset = projeto.propriedades.all()
        disponivel = projeto.saldo_a_aplicar
        self.fields["valor"].help_text = f"Saldo disponível para aplicação: R$ {disponivel:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")
        self.fields["comprovante_arquivo"] = forms.FileField(label="Comprovante (nota fiscal, recibo)", required=False)


class MarcoForm(FormRestaura):
    class Meta:
        model = MarcoExecucao
        fields = ["data", "titulo", "descricao"]


def total_formset(formset):
    total = Decimal("0")
    for f in formset.forms:
        if f.cleaned_data and not f.cleaned_data.get("DELETE") and f.cleaned_data.get("valor_previsto"):
            total += f.cleaned_data["valor_previsto"]
    return total
