from django import forms

from apps.core.forms import FormRestaura
from apps.core.models import Documento, validar_arquivo
from apps.financiamento.models import ProjetoRestauracao
from apps.propriedades.models import Agricultor, Propriedade

from .models import (
    Auditoria, Consentimento, ContratoCarbono, DistribuicaoReceita, Emissao, EntidadeAuditora, ItemChecklist,
    PadraoCertificacao, ProjetoCarbono, Transacao,
)


class ComDocumento(FormRestaura):
    """Adiciona upload de arquivo que vira um Documento vinculado ao projeto de carbono."""

    categoria_documento = Documento.Categoria.OUTRO
    documento_obrigatorio = False
    rotulo_arquivo = "Documento comprobatório"

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.projeto = projeto
        tem_atual = bool(getattr(self.instance, "documento_id", None))
        self.fields["arquivo"] = forms.FileField(
            label=self.rotulo_arquivo, required=self.documento_obrigatorio and not tem_atual, validators=[validar_arquivo],
            help_text="Já existe documento anexado; envie outro só para substituir." if tem_atual else "PDF ou imagem, até 10 MB.",
        )
        self.fields["arquivo"].largo = True

    def _post_clean(self):
        # o documento é criado antes da validação do modelo para que as regras que exigem evidência enxerguem o anexo
        arquivo = self.cleaned_data.get("arquivo") if hasattr(self, "cleaned_data") else None
        if arquivo and not self.errors:
            self._arquivo_pendente = arquivo
            self.instance.documento = Documento(pk=-1)  # marcador temporário, substituído em salvar()
            self.instance.documento_id = -1
        super()._post_clean()

    def salvar(self, usuario, titulo):
        obj = self.save(commit=False)
        arquivo = getattr(self, "_arquivo_pendente", None)
        if arquivo:
            obj.documento = Documento.objects.create(
                titulo=titulo, categoria=self.categoria_documento, arquivo=arquivo, projeto_carbono=self.projeto,
                criado_por=usuario, situacao=Documento.Situacao.PENDENTE,
                confidencial=self.categoria_documento in (Documento.Categoria.CONTRATO, Documento.Categoria.CONSENTIMENTO),
            )
        obj.save()
        self.save_m2m()
        return obj


class ProjetoCarbonoForm(FormRestaura):
    class Meta:
        model = ProjetoCarbono
        fields = [
            "nome", "padrao", "metodologia", "metodologia_padrao", "projeto_restauracao", "propriedades", "validadora",
            "responsavel", "inicio_creditacao", "duracao_anos", "descricao",
        ]
        widgets = {"propriedades": forms.CheckboxSelectMultiple}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["projeto_restauracao"].queryset = ProjetoRestauracao.objects.all()
        self.fields["propriedades"].queryset = Propriedade.objects.exclude(status=Propriedade.Status.SUSPENSA)
        self.fields["validadora"].help_text = "Entidade independente que fará validação e verificação. A plataforma não certifica."

    def clean(self):
        d = super().clean()
        padrao, props = d.get("padrao"), d.get("propriedades")
        if padrao and props and len(props) > 1 and not padrao.permite_agrupamento:
            self.add_error("propriedades", f"O padrão {padrao} está cadastrado como não permitindo agrupar propriedades.")
        return d


class ElegibilidadeForm(FormRestaura):
    class Meta:
        model = ProjetoCarbono
        fields = ["elegibilidade", "analise_elegibilidade"]


class AvancarEtapaForm(forms.Form):
    data = forms.DateField(label="Data", widget=forms.DateInput(attrs={"type": "date"}))
    observacao = forms.CharField(label="Observação", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    arquivo = forms.FileField(label="Documento da etapa (opcional)", required=False, validators=[validar_arquivo])


class ChecklistForm(ComDocumento):
    categoria_documento = Documento.Categoria.TECNICO
    rotulo_arquivo = "Documento do item"

    class Meta:
        model = ItemChecklist
        fields = ["status", "observacao"]


class NovoItemChecklistForm(FormRestaura):
    class Meta:
        model = ItemChecklist
        fields = ["grupo", "descricao", "obrigatorio"]


class ContratoForm(ComDocumento):
    categoria_documento = Documento.Categoria.CONTRATO
    rotulo_arquivo = "Contrato assinado"

    class Meta:
        model = ContratoCarbono
        fields = ["propriedade", "titular_direitos", "percentual_agricultor", "status", "data_assinatura", "vigencia_ate", "observacoes"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, projeto=projeto, **kwargs)
        self.instance.projeto = projeto
        self.fields["propriedade"].queryset = projeto.propriedades.all()


class ConsentimentoForm(ComDocumento):
    categoria_documento = Documento.Categoria.CONSENTIMENTO
    rotulo_arquivo = "Termo de consentimento"

    class Meta:
        model = Consentimento
        fields = ["agricultor", "tipo", "status", "data"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, projeto=projeto, **kwargs)
        self.instance.projeto = projeto
        self.fields["agricultor"].queryset = Agricultor.objects.filter(propriedades__in=projeto.propriedades.all()).distinct()


class AuditoriaForm(ComDocumento):
    categoria_documento = Documento.Categoria.AUDITORIA
    rotulo_arquivo = "Relatório emitido pela entidade auditora"

    class Meta:
        model = Auditoria
        fields = ["entidade", "tipo", "data_inicio", "data_conclusao", "periodo_inicio", "periodo_fim", "resultado", "quantidade_verificada_tco2e", "observacoes"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, projeto=projeto, **kwargs)
        self.instance.projeto = projeto


class EmissaoForm(ComDocumento):
    categoria_documento = Documento.Categoria.EMISSAO
    documento_obrigatorio = True
    rotulo_arquivo = "Evidência da emissão (extrato do registro oficial)"

    class Meta:
        model = Emissao
        fields = ["verificacao", "registro", "data_emissao", "quantidade", "ano_safra_inicio", "ano_safra_fim", "identificador_serial", "link_registro"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, projeto=projeto, **kwargs)
        self.instance.projeto = projeto
        self.fields["verificacao"].queryset = projeto.auditorias.filter(tipo=Auditoria.Tipo.VERIFICACAO, resultado=Auditoria.Resultado.APROVADO)
        self.fields["verificacao"].empty_label = "Selecione uma verificação aprovada"


class TransacaoForm(ComDocumento):
    categoria_documento = Documento.Categoria.TRANSACAO
    documento_obrigatorio = True
    rotulo_arquivo = "Comprovante (contrato de venda, extrato de transferência)"

    class Meta:
        model = Transacao
        fields = ["emissao", "tipo", "contraparte", "quantidade", "preco_unitario", "data"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, projeto=projeto, **kwargs)
        self.fields["emissao"].queryset = projeto.emissoes.all()


class DistribuicaoForm(FormRestaura):
    class Meta:
        model = DistribuicaoReceita
        fields = ["transacao", "destino", "agricultor", "descricao", "valor", "data"]

    def __init__(self, *args, projeto=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["transacao"].queryset = Transacao.objects.filter(emissao__projeto=projeto, tipo=Transacao.Tipo.VENDA)
        self.fields["agricultor"].queryset = Agricultor.objects.filter(propriedades__in=projeto.propriedades.all()).distinct()


class EntidadeAuditoraForm(FormRestaura):
    class Meta:
        model = EntidadeAuditora
        fields = ["nome", "acreditacoes", "contato", "site"]


class PadraoForm(FormRestaura):
    class Meta:
        model = PadraoCertificacao
        fields = ["nome", "organizacao", "site", "permite_agrupamento", "descricao", "observacoes"]
