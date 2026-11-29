from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from apps.core.models import RegistroBase

REAIS = {"max_digits": 14, "decimal_places": 2}


class Finalidade(models.TextChoices):
    MUDAS = "MUDAS", "Aquisição de mudas"
    SOLO = "SOLO", "Preparação do solo"
    EQUIPAMENTOS = "EQUIPAMENTOS", "Equipamentos"
    INSUMOS = "INSUMOS", "Insumos"
    ASSISTENCIA = "ASSISTENCIA", "Assistência técnica"
    SAF = "SAF", "Implantação de sistemas agroflorestais"
    MONITORAMENTO = "MONITORAMENTO", "Monitoramento ambiental"
    RECUPERACAO = "RECUPERACAO", "Recuperação de áreas degradadas"
    CERTIFICACAO = "CERTIFICACAO", "Preparação para certificação"
    GERAL = "GERAL", "Uso geral do projeto"


class Instituicao(RegistroBase):
    class Tipo(models.TextChoices):
        EMPRESA = "EMPRESA", "Empresa"
        BANCO = "BANCO", "Banco"
        FUNDACAO = "FUNDACAO", "Fundação"
        INVESTIDOR = "INVESTIDOR", "Investidor"
        APOIADORA = "APOIADORA", "Organização apoiadora"

    nome = models.CharField("nome", max_length=160, unique=True)
    tipo = models.CharField("tipo de instituição", max_length=20, choices=Tipo.choices)
    cnpj = models.CharField("CNPJ", max_length=20, blank=True)
    responsavel = models.CharField("responsável", max_length=160)
    email = models.EmailField("e-mail de contato", blank=True)
    telefone = models.CharField("telefone", max_length=30, blank=True)
    site = models.URLField("site", blank=True)
    descricao = models.TextField("descrição / interesse", blank=True)

    class Meta:
        verbose_name = "instituição"
        verbose_name_plural = "instituições"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    @property
    def total_aportado(self):
        return self.aportes.aggregate(t=Sum("valor"))["t"] or Decimal("0")

    @property
    def projetos_apoiados(self):
        return ProjetoRestauracao.objects.filter(aportes__instituicao=self).distinct()


class ProjetoRestauracao(RegistroBase):
    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Em estruturação"
        CAPTANDO = "CAPTANDO", "Buscando apoio"
        EM_EXECUCAO = "EM_EXECUCAO", "Em execução"
        CONCLUIDO = "CONCLUIDO", "Concluído"
        CANCELADO = "CANCELADO", "Cancelado"

    nome = models.CharField("nome do projeto", max_length=160)
    resumo = models.CharField("resumo", max_length=300)
    descricao = models.TextField("descrição")
    objetivo = models.TextField("objetivo do financiamento")
    propriedades = models.ManyToManyField(
        "propriedades.Propriedade", verbose_name="propriedades envolvidas", related_name="projetos", blank=True
    )
    valor_solicitado = models.DecimalField("valor solicitado (R$)", validators=[MinValueValidator(Decimal("1"))], **REAIS)
    data_inicio = models.DateField("início previsto", null=True, blank=True)
    prazo = models.DateField("prazo previsto de execução")
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.RASCUNHO)
    publicado = models.BooleanField(
        "publicado como oportunidade", default=False, help_text="Visível para instituições e investidores cadastrados."
    )
    meta_area_ha = models.DecimalField("meta de área restaurada (ha)", max_digits=10, decimal_places=2, default=0)
    meta_mudas = models.PositiveIntegerField("meta de mudas", default=0)

    class Meta:
        verbose_name = "projeto de restauração"
        verbose_name_plural = "projetos de restauração"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    @property
    def valor_captado(self):
        return self.aportes.aggregate(t=Sum("valor"))["t"] or Decimal("0")

    @property
    def valor_pendente(self):
        return max(Decimal("0"), self.valor_solicitado - self.valor_captado)

    @property
    def valor_desembolsado(self):
        return self.desembolsos.aggregate(t=Sum("valor"))["t"] or Decimal("0")

    @property
    def saldo_a_aplicar(self):
        return self.valor_captado - self.valor_desembolsado

    @property
    def percentual_captado(self):
        if not self.valor_solicitado:
            return 0
        return min(100, round(float(self.valor_captado / self.valor_solicitado * 100)))

    @property
    def total_planejado(self):
        return self.itens_plano.aggregate(t=Sum("valor_previsto"))["t"] or Decimal("0")

    def aplicacao_por_finalidade(self):
        """Planejado × desembolsado por finalidade (base da prestação de contas)."""
        linhas = {}
        for item in self.itens_plano.all():
            linhas.setdefault(item.finalidade, {"previsto": Decimal("0"), "aplicado": Decimal("0")})
            linhas[item.finalidade]["previsto"] += item.valor_previsto
        for d in self.desembolsos.values("finalidade").annotate(t=Sum("valor")):
            linhas.setdefault(d["finalidade"], {"previsto": Decimal("0"), "aplicado": Decimal("0")})
            linhas[d["finalidade"]]["aplicado"] += d["t"]
        rotulos = dict(Finalidade.choices)
        return [
            {"finalidade": k, "rotulo": rotulos.get(k, k), **v, "saldo": v["previsto"] - v["aplicado"]}
            for k, v in sorted(linhas.items(), key=lambda kv: -kv[1]["previsto"])
        ]


class ItemPlanoAplicacao(models.Model):
    projeto = models.ForeignKey(ProjetoRestauracao, on_delete=models.CASCADE, related_name="itens_plano")
    finalidade = models.CharField("finalidade", max_length=20, choices=Finalidade.choices)
    descricao = models.CharField("descrição", max_length=200)
    valor_previsto = models.DecimalField("valor previsto (R$)", validators=[MinValueValidator(Decimal("0.01"))], **REAIS)

    class Meta:
        verbose_name = "item do plano de aplicação"
        verbose_name_plural = "plano de aplicação dos recursos"

    def __str__(self):
        return f"{self.get_finalidade_display()}: {self.valor_previsto}"


class Aporte(RegistroBase):
    """Registro de apoio financeiro. Não é transação financeira executada pela plataforma."""

    class Modalidade(models.TextChoices):
        DOACAO = "DOACAO", "Doação / recurso não reembolsável"
        PATROCINIO = "PATROCINIO", "Patrocínio ESG"
        CREDITO = "CREDITO", "Crédito rural (contrato externo)"
        ANTECIPACAO = "ANTECIPACAO", "Contrato de compra futura (externo)"
        OUTRO = "OUTRO", "Outro instrumento"

    instituicao = models.ForeignKey(Instituicao, verbose_name="instituição", on_delete=models.PROTECT, related_name="aportes")
    projeto = models.ForeignKey(ProjetoRestauracao, verbose_name="projeto", on_delete=models.PROTECT, related_name="aportes")
    propriedade = models.ForeignKey(
        "propriedades.Propriedade", verbose_name="propriedade beneficiada (opcional)", null=True, blank=True,
        on_delete=models.PROTECT, related_name="aportes",
    )
    valor = models.DecimalField("valor (R$)", validators=[MinValueValidator(Decimal("1"))], **REAIS)
    data = models.DateField("data do aporte")
    finalidade = models.CharField("finalidade", max_length=20, choices=Finalidade.choices)
    modalidade = models.CharField("instrumento", max_length=20, choices=Modalidade.choices, default=Modalidade.DOACAO)
    referencia_contrato = models.CharField("referência do contrato / termo", max_length=120, blank=True)
    comprovante = models.ForeignKey(
        "core.Documento", verbose_name="comprovante", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    observacao = models.CharField("observação", max_length=300, blank=True)

    class Meta:
        verbose_name = "aporte"
        verbose_name_plural = "aportes"
        ordering = ["-data", "-criado_em"]

    def __str__(self):
        return f"{self.instituicao} → {self.projeto} · R$ {self.valor}"

    def clean(self):
        if self.propriedade_id and self.projeto_id and not self.projeto.propriedades.filter(pk=self.propriedade_id).exists():
            raise ValidationError({"propriedade": "A propriedade precisa fazer parte do projeto."})
        if self.projeto_id and self.projeto.status in (ProjetoRestauracao.Status.CANCELADO, ProjetoRestauracao.Status.CONCLUIDO):
            raise ValidationError({"projeto": "Projeto encerrado não recebe novos aportes."})


class Desembolso(RegistroBase):
    """Aplicação efetiva dos recursos (saída para a propriedade/fornecedor)."""

    projeto = models.ForeignKey(ProjetoRestauracao, on_delete=models.PROTECT, related_name="desembolsos")
    propriedade = models.ForeignKey(
        "propriedades.Propriedade", null=True, blank=True, on_delete=models.PROTECT, related_name="desembolsos"
    )
    finalidade = models.CharField("finalidade", max_length=20, choices=Finalidade.choices)
    descricao = models.CharField("descrição", max_length=200)
    valor = models.DecimalField("valor (R$)", validators=[MinValueValidator(Decimal("0.01"))], **REAIS)
    data = models.DateField("data")
    favorecido = models.CharField("favorecido / fornecedor", max_length=160)
    comprovante = models.ForeignKey(
        "core.Documento", verbose_name="comprovante", null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )

    class Meta:
        verbose_name = "desembolso"
        verbose_name_plural = "desembolsos"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.descricao} · R$ {self.valor}"

    def clean(self):
        if not self.projeto_id or self.valor is None:
            return
        if self.propriedade_id and not self.projeto.propriedades.filter(pk=self.propriedade_id).exists():
            raise ValidationError({"propriedade": "A propriedade precisa fazer parte do projeto."})
        ja = self.projeto.desembolsos.exclude(pk=self.pk).aggregate(t=Sum("valor"))["t"] or Decimal("0")
        if ja + self.valor > self.projeto.valor_captado:
            raise ValidationError(
                {"valor": f"Desembolsos somariam R$ {ja + self.valor:.2f}, acima do captado (R$ {self.projeto.valor_captado:.2f})."}
            )


class MarcoExecucao(RegistroBase):
    """Histórico de execução do projeto (prestação de contas narrativa)."""

    projeto = models.ForeignKey(ProjetoRestauracao, on_delete=models.CASCADE, related_name="marcos")
    data = models.DateField("data")
    titulo = models.CharField("título", max_length=160)
    descricao = models.TextField("descrição")

    class Meta:
        verbose_name = "marco de execução"
        verbose_name_plural = "histórico de execução"
        ordering = ["-data"]

    def __str__(self):
        return self.titulo
