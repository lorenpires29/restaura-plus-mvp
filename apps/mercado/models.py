from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Sum

from apps.core.models import RegistroBase


class PadraoCertificacao(RegistroBase):
    nome = models.CharField("nome", max_length=120, unique=True)
    organizacao = models.CharField("organização responsável", max_length=160)
    site = models.URLField("site oficial", blank=True)
    descricao = models.TextField("descrição")
    permite_agrupamento = models.BooleanField(
        "permite agrupar várias propriedades", default=False,
        help_text="Conferir nas regras vigentes do padrão antes de estruturar projeto agrupado.",
    )
    observacoes = models.TextField("observações / pontos a conferir", blank=True)

    class Meta:
        verbose_name = "padrão de certificação"
        verbose_name_plural = "padrões de certificação"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class EntidadeAuditora(RegistroBase):
    nome = models.CharField("nome", max_length=160, unique=True)
    acreditacoes = models.TextField(
        "acreditações declaradas", help_text="Informe a acreditação e onde ela pode ser conferida. A plataforma não valida acreditações."
    )
    contato = models.CharField("contato", max_length=160, blank=True)
    site = models.URLField("site", blank=True)

    class Meta:
        verbose_name = "entidade auditora"
        verbose_name_plural = "entidades auditoras"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Etapa(models.IntegerChoices):
    CADASTRADO = 1, "Projeto cadastrado"
    ELEGIBILIDADE = 2, "Elegibilidade em análise"
    DOCUMENTACAO = 3, "Documentação em preparação"
    SUBMETIDO_VALIDACAO = 4, "Submetido para validação"
    VALIDADO = 5, "Projeto validado"
    MONITORAMENTO = 6, "Monitoramento em andamento"
    SUBMETIDO_VERIFICACAO = 7, "Resultados submetidos à verificação"
    VERIFICADO = 8, "Verificação aprovada"
    EMITIDO = 9, "Créditos emitidos no registro"
    DISPONIVEL = 10, "Créditos disponíveis para comercialização"
    COMERCIALIZADO = 11, "Créditos comercializados"


class ProjetoCarbono(RegistroBase):
    class Elegibilidade(models.TextChoices):
        NAO_AVALIADA = "NAO_AVALIADA", "Não avaliada"
        EM_ANALISE = "EM_ANALISE", "Em análise"
        ELEGIVEL = "ELEGIVEL", "Elegível (análise preliminar interna)"
        INELEGIVEL = "INELEGIVEL", "Inelegível"

    nome = models.CharField("nome", max_length=160)
    descricao = models.TextField("descrição")
    padrao = models.ForeignKey(PadraoCertificacao, verbose_name="padrão pretendido", on_delete=models.PROTECT, related_name="projetos")
    metodologia = models.ForeignKey(
        "carbono.Metodologia", verbose_name="metodologia de estimativa interna", null=True, blank=True, on_delete=models.SET_NULL
    )
    metodologia_padrao = models.CharField(
        "metodologia do padrão a aplicar", max_length=200, blank=True,
        help_text="Código/nome da metodologia oficial do padrão, quando definida com a validadora.",
    )
    projeto_restauracao = models.ForeignKey(
        "financiamento.ProjetoRestauracao", verbose_name="projeto de restauração", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="projetos_carbono",
    )
    propriedades = models.ManyToManyField("propriedades.Propriedade", verbose_name="propriedades", related_name="projetos_carbono")
    etapa = models.PositiveSmallIntegerField("etapa atual", choices=Etapa.choices, default=Etapa.CADASTRADO)
    elegibilidade = models.CharField("elegibilidade", max_length=20, choices=Elegibilidade.choices, default=Elegibilidade.NAO_AVALIADA)
    analise_elegibilidade = models.TextField("análise de elegibilidade", blank=True)
    validadora = models.ForeignKey(
        EntidadeAuditora, verbose_name="entidade validadora/verificadora designada", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="projetos",
    )
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="responsável", null=True, blank=True, on_delete=models.SET_NULL)
    inicio_creditacao = models.DateField("início do período de creditação", null=True, blank=True)
    duracao_anos = models.PositiveIntegerField("duração prevista (anos)", null=True, blank=True)

    class Meta:
        verbose_name = "projeto de carbono"
        verbose_name_plural = "projetos de carbono"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    # ---- números ----
    @property
    def verificado_tco2e(self):
        return self.auditorias.filter(tipo=Auditoria.Tipo.VERIFICACAO, resultado=Auditoria.Resultado.APROVADO).aggregate(
            t=Sum("quantidade_verificada_tco2e")
        )["t"] or Decimal("0")

    @property
    def emitidos(self):
        return self.emissoes.aggregate(t=Sum("quantidade"))["t"] or 0

    @property
    def comercializados(self):
        return Transacao.objects.filter(emissao__projeto=self).aggregate(t=Sum("quantidade"))["t"] or 0

    @property
    def saldo_creditos(self):
        return self.emitidos - self.comercializados

    @property
    def checklist_resumo(self):
        itens = list(self.checklist.all())
        obrig = [i for i in itens if i.obrigatorio]
        ok = [i for i in obrig if i.status in (ItemChecklist.Status.APROVADO, ItemChecklist.Status.NAO_APLICAVEL)]
        return {"total": len(itens), "obrigatorios": len(obrig), "concluidos": len(ok), "pendentes": len(obrig) - len(ok)}

    # ---- fluxo ----
    def requisitos_para(self, etapa):
        """Lista de (atendido, descrição) exigidos para entrar na etapa informada."""
        r = []
        if etapa >= Etapa.ELEGIBILIDADE:
            r.append((self.propriedades.exists(), "Ao menos uma propriedade vinculada"))
        if etapa >= Etapa.DOCUMENTACAO:
            r.append((self.elegibilidade == self.Elegibilidade.ELEGIVEL, "Análise de elegibilidade concluída como elegível"))
        if etapa >= Etapa.SUBMETIDO_VALIDACAO:
            resumo = self.checklist_resumo
            r.append((resumo["obrigatorios"] > 0 and resumo["pendentes"] == 0, "Todos os itens obrigatórios do checklist conferidos"))
            props = list(self.propriedades.all())
            assinados = set(
                self.contratos.filter(status=ContratoCarbono.Status.ASSINADO).values_list("propriedade_id", flat=True)
            )
            r.append((bool(props) and all(p.pk in assinados for p in props), "Contrato de direitos de carbono assinado para cada propriedade"))
            agricultores = {p.agricultor_id for p in props}
            consentidos = set(
                self.consentimentos.filter(status=Consentimento.Status.VIGENTE).values_list("agricultor_id", flat=True)
            )
            r.append((bool(agricultores) and agricultores <= consentidos, "Consentimento vigente de cada agricultor"))
            r.append((self.validadora_id is not None, "Entidade validadora independente designada"))
        if etapa >= Etapa.VALIDADO:
            r.append((
                self.auditorias.filter(tipo=Auditoria.Tipo.VALIDACAO, resultado=Auditoria.Resultado.APROVADO).exists(),
                "Relatório de validação aprovado, emitido pela validadora",
            ))
        if etapa >= Etapa.SUBMETIDO_VERIFICACAO:
            r.append((self.auditorias.filter(tipo=Auditoria.Tipo.VERIFICACAO).exists(), "Processo de verificação aberto"))
        if etapa >= Etapa.VERIFICADO:
            r.append((self.verificado_tco2e > 0, "Verificação aprovada com quantidade verificada"))
        if etapa >= Etapa.EMITIDO:
            r.append((self.emissoes.exists(), "Emissão registrada com evidência documental do registro oficial"))
        if etapa >= Etapa.DISPONIVEL:
            r.append((self.saldo_creditos > 0 or self.comercializados > 0, "Créditos emitidos com saldo"))
        if etapa >= Etapa.COMERCIALIZADO:
            r.append((self.comercializados > 0, "Venda ou transferência registrada com comprovante"))
        return r

    def pode_avancar(self):
        if self.etapa >= Etapa.COMERCIALIZADO:
            return False, []
        reqs = self.requisitos_para(self.etapa + 1)
        return all(ok for ok, _ in reqs), reqs


class RegistroEtapa(models.Model):
    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.CASCADE, related_name="registros_etapa")
    etapa = models.PositiveSmallIntegerField(choices=Etapa.choices)
    data = models.DateField("data")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    observacao = models.TextField("observação", blank=True)
    documento = models.ForeignKey("core.Documento", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    registrado_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "registro de etapa"
        verbose_name_plural = "registros de etapa"
        ordering = ["etapa", "registrado_em"]


class ItemChecklist(models.Model):
    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        ENVIADO = "ENVIADO", "Enviado para conferência"
        APROVADO = "APROVADO", "Conferido"
        REJEITADO = "REJEITADO", "Com pendência"
        NAO_APLICAVEL = "NAO_APLICAVEL", "Não se aplica"

    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.CASCADE, related_name="checklist")
    grupo = models.CharField("grupo", max_length=80)
    descricao = models.CharField("item", max_length=250)
    obrigatorio = models.BooleanField("obrigatório", default=True)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.PENDENTE)
    documento = models.ForeignKey("core.Documento", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    observacao = models.CharField("observação", max_length=300, blank=True)
    ordem = models.PositiveSmallIntegerField(default=0)

    class Meta:
        verbose_name = "item do checklist"
        verbose_name_plural = "checklist documental"
        ordering = ["ordem", "pk"]

    def __str__(self):
        return self.descricao

    def clean(self):
        if self.status == self.Status.APROVADO and not self.documento_id:
            raise ValidationError({"status": "Para marcar como conferido, anexe o documento correspondente."})


class ContratoCarbono(RegistroBase):
    class Status(models.TextChoices):
        EM_NEGOCIACAO = "EM_NEGOCIACAO", "Em negociação"
        ASSINADO = "ASSINADO", "Assinado"
        RESCINDIDO = "RESCINDIDO", "Rescindido"

    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.CASCADE, related_name="contratos")
    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.PROTECT, related_name="contratos_carbono")
    titular_direitos = models.CharField(
        "titular dos direitos sobre o carbono", max_length=200,
        help_text="Quem detém os direitos sobre as remoções/créditos e como eles são cedidos ou compartilhados.",
    )
    percentual_agricultor = models.DecimalField(
        "participação do agricultor na receita (%)", max_digits=5, decimal_places=2,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    data_assinatura = models.DateField("data de assinatura", null=True, blank=True)
    vigencia_ate = models.DateField("vigência até", null=True, blank=True)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.EM_NEGOCIACAO)
    documento = models.ForeignKey("core.Documento", verbose_name="contrato", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    observacoes = models.TextField("observações", blank=True)

    class Meta:
        verbose_name = "contrato de direitos de carbono"
        verbose_name_plural = "contratos de direitos de carbono"
        ordering = ["propriedade__nome"]

    def __str__(self):
        return f"Contrato · {self.propriedade}"

    def clean(self):
        if self.status == self.Status.ASSINADO and (not self.documento_id or not self.data_assinatura):
            raise ValidationError("Contrato assinado exige data de assinatura e o documento anexado.")
        if self.projeto_id and self.propriedade_id and not self.projeto.propriedades.filter(pk=self.propriedade_id).exists():
            raise ValidationError({"propriedade": "A propriedade não faz parte deste projeto de carbono."})


class Consentimento(RegistroBase):
    class Tipo(models.TextChoices):
        CLPI = "CLPI", "Consentimento livre, prévio e informado"
        DADOS = "DADOS", "Uso de dados pessoais (LGPD)"
        MONITORAMENTO = "MONITORAMENTO", "Monitoramento remoto da propriedade"
        DIVULGACAO = "DIVULGACAO", "Divulgação de resultados"

    class Status(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente"
        VIGENTE = "VIGENTE", "Vigente"
        REVOGADO = "REVOGADO", "Revogado"

    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.CASCADE, related_name="consentimentos")
    agricultor = models.ForeignKey("propriedades.Agricultor", on_delete=models.PROTECT, related_name="consentimentos")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    data = models.DateField("data", null=True, blank=True)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.PENDENTE)
    documento = models.ForeignKey("core.Documento", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "consentimento"
        verbose_name_plural = "consentimentos e autorizações"
        ordering = ["agricultor__nome"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.agricultor}"

    def clean(self):
        if self.status == self.Status.VIGENTE and (not self.documento_id or not self.data):
            raise ValidationError("Consentimento vigente exige data e documento comprobatório.")


class Auditoria(RegistroBase):
    """Validação ou verificação conduzida por entidade independente. A plataforma não certifica."""

    class Tipo(models.TextChoices):
        VALIDACAO = "VALIDACAO", "Validação do projeto"
        VERIFICACAO = "VERIFICACAO", "Verificação de resultados"

    class Resultado(models.TextChoices):
        EM_ANDAMENTO = "EM_ANDAMENTO", "Em andamento"
        COM_PENDENCIAS = "COM_PENDENCIAS", "Com pendências (CAR/CL)"
        APROVADO = "APROVADO", "Aprovado"
        REPROVADO = "REPROVADO", "Reprovado"

    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.CASCADE, related_name="auditorias")
    entidade = models.ForeignKey(EntidadeAuditora, verbose_name="entidade auditora", on_delete=models.PROTECT, related_name="auditorias")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    data_inicio = models.DateField("início")
    data_conclusao = models.DateField("conclusão", null=True, blank=True)
    periodo_inicio = models.DateField("período monitorado: início", null=True, blank=True)
    periodo_fim = models.DateField("período monitorado: fim", null=True, blank=True)
    resultado = models.CharField("resultado", max_length=20, choices=Resultado.choices, default=Resultado.EM_ANDAMENTO)
    quantidade_verificada_tco2e = models.DecimalField(
        "remoções verificadas (tCO₂e)", max_digits=14, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(Decimal("0"))], help_text="Somente o número que consta no relatório de verificação.",
    )
    documento = models.ForeignKey("core.Documento", verbose_name="relatório da auditora", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    observacoes = models.TextField("observações", blank=True)

    class Meta:
        verbose_name = "auditoria (validação/verificação)"
        verbose_name_plural = "auditorias (validações e verificações)"
        ordering = ["-data_inicio"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.entidade} · {self.projeto}"

    def clean(self):
        erros = {}
        if self.resultado == self.Resultado.APROVADO:
            if not self.documento_id:
                erros["documento"] = "Resultado aprovado exige o relatório emitido pela entidade auditora."
            if not self.data_conclusao:
                erros["data_conclusao"] = "Informe a data de conclusão."
            if self.tipo == self.Tipo.VERIFICACAO and not self.quantidade_verificada_tco2e:
                erros["quantidade_verificada_tco2e"] = "Informe a quantidade verificada que consta no relatório."
        if self.tipo == self.Tipo.VALIDACAO and self.quantidade_verificada_tco2e:
            erros["quantidade_verificada_tco2e"] = "Validação não gera quantidade verificada."
        if erros:
            raise ValidationError(erros)


class Emissao(RegistroBase):
    """Lote de créditos emitido oficialmente em registro público. Exige evidência documental."""

    projeto = models.ForeignKey(ProjetoCarbono, on_delete=models.PROTECT, related_name="emissoes")
    verificacao = models.ForeignKey(
        Auditoria, verbose_name="verificação de origem", on_delete=models.PROTECT, related_name="emissoes",
        limit_choices_to={"tipo": "VERIFICACAO", "resultado": "APROVADO"},
    )
    registro = models.CharField("registro oficial", max_length=120, help_text="Nome do registro em que os créditos foram emitidos.")
    data_emissao = models.DateField("data de emissão")
    quantidade = models.PositiveIntegerField("créditos emitidos (1 crédito = 1 tCO₂e)", validators=[MinValueValidator(1)])
    ano_safra_inicio = models.DateField("safra (vintage): início")
    ano_safra_fim = models.DateField("safra (vintage): fim")
    identificador_serial = models.CharField(
        "faixa serial no registro", max_length=250, help_text="Copiar exatamente como consta no registro oficial."
    )
    link_registro = models.URLField("link público no registro", blank=True)
    documento = models.ForeignKey(
        "core.Documento", verbose_name="evidência da emissão", on_delete=models.PROTECT, related_name="+",
        help_text="Extrato ou comprovante emitido pelo registro.",
    )

    class Meta:
        verbose_name = "emissão de créditos"
        verbose_name_plural = "emissões de créditos"
        ordering = ["-data_emissao"]

    def __str__(self):
        return f"{self.quantidade} créditos · {self.registro} · {self.data_emissao:%d/%m/%Y}"

    @property
    def comercializado(self):
        return self.transacoes.aggregate(t=Sum("quantidade"))["t"] or 0

    @property
    def saldo(self):
        return self.quantidade - self.comercializado

    def clean(self):
        erros = {}
        if self.verificacao_id:
            v = self.verificacao
            if v.tipo != Auditoria.Tipo.VERIFICACAO or v.resultado != Auditoria.Resultado.APROVADO:
                erros["verificacao"] = "A emissão precisa partir de uma verificação aprovada."
            elif self.projeto_id and v.projeto_id != self.projeto_id:
                erros["verificacao"] = "A verificação é de outro projeto."
            elif self.quantidade:
                ja = v.emissoes.exclude(pk=self.pk).aggregate(t=Sum("quantidade"))["t"] or 0
                if Decimal(ja + self.quantidade) > (v.quantidade_verificada_tco2e or 0):
                    erros["quantidade"] = (
                        f"Emissões somariam {ja + self.quantidade} créditos, acima das "
                        f"{v.quantidade_verificada_tco2e} tCO₂e verificadas."
                    )
        if not self.documento_id:
            erros["documento"] = "Sem evidência documental do registro, a emissão não pode ser registrada."
        if self.ano_safra_inicio and self.ano_safra_fim and self.ano_safra_inicio > self.ano_safra_fim:
            erros["ano_safra_fim"] = "Fim da safra antes do início."
        if erros:
            raise ValidationError(erros)


class Transacao(RegistroBase):
    class Tipo(models.TextChoices):
        VENDA = "VENDA", "Venda"
        TRANSFERENCIA = "TRANSFERENCIA", "Transferência"
        APOSENTADORIA = "APOSENTADORIA", "Aposentadoria (compensação)"

    emissao = models.ForeignKey(Emissao, verbose_name="lote emitido", on_delete=models.PROTECT, related_name="transacoes")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    contraparte = models.CharField("comprador / destinatário", max_length=160)
    quantidade = models.PositiveIntegerField("créditos", validators=[MinValueValidator(1)])
    preco_unitario = models.DecimalField("preço por crédito (R$)", max_digits=12, decimal_places=2, null=True, blank=True)
    data = models.DateField("data")
    documento = models.ForeignKey("core.Documento", verbose_name="comprovante", on_delete=models.PROTECT, related_name="+")

    class Meta:
        verbose_name = "transação de créditos"
        verbose_name_plural = "transações de créditos"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.quantidade} créditos · {self.contraparte}"

    @property
    def valor_total(self):
        return (self.preco_unitario or Decimal("0")) * self.quantidade

    @property
    def valor_distribuido(self):
        return self.distribuicoes.aggregate(t=Sum("valor"))["t"] or Decimal("0")

    def clean(self):
        if self.emissao_id and self.quantidade:
            ja = self.emissao.transacoes.exclude(pk=self.pk).aggregate(t=Sum("quantidade"))["t"] or 0
            if ja + self.quantidade > self.emissao.quantidade:
                raise ValidationError({"quantidade": f"Saldo do lote insuficiente ({self.emissao.quantidade - ja} disponíveis)."})
        if self.tipo == self.Tipo.VENDA and not self.preco_unitario:
            raise ValidationError({"preco_unitario": "Venda exige preço por crédito."})


class DistribuicaoReceita(RegistroBase):
    class Destino(models.TextChoices):
        AGRICULTOR = "AGRICULTOR", "Agricultor"
        REINVESTIMENTO = "REINVESTIMENTO", "Reinvestimento em restauração"
        CUSTOS = "CUSTOS", "Custos de certificação e monitoramento"
        GESTAO = "GESTAO", "Gestão do projeto"

    transacao = models.ForeignKey(Transacao, on_delete=models.PROTECT, related_name="distribuicoes")
    destino = models.CharField("destino", max_length=20, choices=Destino.choices)
    agricultor = models.ForeignKey("propriedades.Agricultor", null=True, blank=True, on_delete=models.PROTECT, related_name="receitas")
    descricao = models.CharField("descrição", max_length=200)
    valor = models.DecimalField("valor (R$)", max_digits=14, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    data = models.DateField("data")
    comprovante = models.ForeignKey("core.Documento", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        verbose_name = "distribuição de receita"
        verbose_name_plural = "distribuição de receitas"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_destino_display()} · R$ {self.valor}"

    def clean(self):
        if self.destino == self.Destino.AGRICULTOR and not self.agricultor_id:
            raise ValidationError({"agricultor": "Informe o agricultor beneficiado."})
        if self.transacao_id and self.valor:
            ja = self.transacao.distribuicoes.exclude(pk=self.pk).aggregate(t=Sum("valor"))["t"] or Decimal("0")
            if ja + self.valor > self.transacao.valor_total:
                raise ValidationError({"valor": "A distribuição passa da receita da transação."})
