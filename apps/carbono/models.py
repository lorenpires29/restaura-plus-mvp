from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from apps.core.models import RegistroBase


class Metodologia(RegistroBase):
    """Metodologia usada no cálculo. Os coeficientes ficam aqui, com referência, e não no código."""

    codigo = models.CharField("código", max_length=40, unique=True)
    nome = models.CharField("nome", max_length=200)
    versao = models.CharField("versão", max_length=20, default="1.0")
    descricao = models.TextField("descrição")
    equacao = models.TextField("equação e passos de cálculo")
    parametros = models.JSONField(
        "parâmetros",
        default=dict,
        help_text='Ex.: {"a": 0.0673, "b": 0.976, "fracao_carbono": 0.47, "razao_co2_c": 3.6667}',
    )
    referencias = models.TextField("referências bibliográficas")
    limitacoes = models.TextField("limitações e premissas")
    aprovada_por_padrao = models.BooleanField(
        "metodologia aprovada por padrão de certificação",
        default=False,
        help_text="Marcar apenas se for uma metodologia oficial do padrão (ex.: metodologia VCS registrada).",
    )
    ativa = models.BooleanField("ativa", default=True)

    class Meta:
        verbose_name = "metodologia"
        verbose_name_plural = "metodologias"
        ordering = ["codigo"]

    def __str__(self):
        return f"{self.codigo} · {self.nome} (v{self.versao})"

    def parametro(self, chave):
        valor = (self.parametros or {}).get(chave)
        return Decimal(str(valor)) if valor is not None else None

    def clean(self):
        faltando = [c for c in ("a", "b", "fracao_carbono", "razao_co2_c") if c not in (self.parametros or {})]
        if faltando:
            raise ValidationError({"parametros": f"Parâmetros obrigatórios ausentes: {', '.join(faltando)}."})


class Plantio(RegistroBase):
    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="plantios")
    plano = models.ForeignKey(
        "propriedades.PlanoRestauracao", verbose_name="plano de restauração", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="plantios",
    )
    especie = models.ForeignKey("propriedades.Especie", verbose_name="espécie", on_delete=models.PROTECT, related_name="plantios")
    quantidade = models.PositiveIntegerField("mudas plantadas", validators=[MinValueValidator(1)])
    data = models.DateField("data do plantio")
    area_ha = models.DecimalField("área plantada (ha)", max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))])
    responsavel = models.CharField("executado por", max_length=160, blank=True)
    observacao = models.CharField("observação", max_length=300, blank=True)

    class Meta:
        verbose_name = "plantio"
        verbose_name_plural = "plantios"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.quantidade} × {self.especie.nome_popular} · {self.data:%d/%m/%Y}"

    def clean(self):
        if not self.propriedade_id or self.area_ha is None:
            return
        ja_plantado = (
            Plantio.objects.filter(propriedade_id=self.propriedade_id).exclude(pk=self.pk).aggregate(t=Sum("area_ha"))["t"]
            or Decimal("0")
        )
        limite = self.propriedade.area_restauracao_ha or Decimal("0")
        if ja_plantado + self.area_ha > limite:
            raise ValidationError(
                {"area_ha": f"A área plantada somaria {ja_plantado + self.area_ha} ha, acima dos {limite} ha destinados à restauração."}
            )


class Inventario(RegistroBase):
    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="inventarios")
    data = models.DateField("data do inventário")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="responsável técnico", null=True, on_delete=models.SET_NULL)
    metodologia = models.ForeignKey(Metodologia, on_delete=models.PROTECT, related_name="inventarios")
    numero_parcelas = models.PositiveIntegerField("número de parcelas", default=1)
    area_amostrada_ha = models.DecimalField(
        "área amostrada (ha)", max_digits=8, decimal_places=4, validators=[MinValueValidator(Decimal("0.0001"))],
        help_text="Soma da área das parcelas medidas.",
    )
    area_representada_ha = models.DecimalField(
        "área representada (ha)", max_digits=8, decimal_places=2, validators=[MinValueValidator(Decimal("0.01"))],
        help_text="Área em restauração que as parcelas representam.",
    )
    observacoes = models.TextField("observações", blank=True)

    class Meta:
        verbose_name = "inventário de campo"
        verbose_name_plural = "inventários de campo"
        ordering = ["-data"]

    def __str__(self):
        return f"Inventário {self.data:%d/%m/%Y} · {self.propriedade}"

    def clean(self):
        if self.propriedade_id and self.area_representada_ha and self.area_representada_ha > (self.propriedade.area_restauracao_ha or 0):
            raise ValidationError({"area_representada_ha": "Não pode passar da área destinada à restauração."})
        if self.area_amostrada_ha and self.area_representada_ha and self.area_amostrada_ha > self.area_representada_ha:
            raise ValidationError({"area_amostrada_ha": "A área amostrada não pode ser maior que a representada."})


class MedicaoArvore(models.Model):
    inventario = models.ForeignKey(Inventario, on_delete=models.CASCADE, related_name="medicoes")
    especie = models.ForeignKey("propriedades.Especie", verbose_name="espécie", on_delete=models.PROTECT)
    parcela = models.CharField("parcela", max_length=20, default="P1")
    plaqueta = models.CharField("plaqueta", max_length=20, blank=True)
    dap_cm = models.DecimalField(
        "DAP (cm)", max_digits=6, decimal_places=1, validators=[MinValueValidator(Decimal("0.1"))],
        help_text="Diâmetro à altura do peito (1,30 m).",
    )
    altura_m = models.DecimalField("altura total (m)", max_digits=5, decimal_places=1, validators=[MinValueValidator(Decimal("0.1"))])
    viva = models.BooleanField("viva", default=True)

    class Meta:
        verbose_name = "medição de árvore"
        verbose_name_plural = "medições de árvores"
        ordering = ["parcela", "plaqueta"]

    def __str__(self):
        return f"{self.plaqueta or self.pk} · {self.especie.nome_popular}"


class EstimativaCarbono(RegistroBase):
    """Resultado preliminar calculado pelo sistema. Sempre de natureza ESTIMADO.

    Não há campo para mudar a natureza: uma estimativa nunca vira crédito.
    Remoções verificadas vêm de mercado.Auditoria; créditos, de mercado.Emissao.
    """

    NATUREZA = "ESTIMADO"

    class Situacao(models.TextChoices):
        PRELIMINAR = "PRELIMINAR", "Preliminar"
        PARCIAL = "PARCIAL", "Preliminar parcial (dados incompletos)"
        INDISPONIVEL = "INDISPONIVEL", "Indisponível (dados insuficientes)"

    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="estimativas")
    inventario = models.ForeignKey(Inventario, on_delete=models.CASCADE, related_name="estimativas")
    metodologia = models.ForeignKey(Metodologia, on_delete=models.PROTECT)
    data_referencia = models.DateField("data de referência")
    situacao = models.CharField("situação", max_length=20, choices=Situacao.choices)
    biomassa_t_ha = models.DecimalField("biomassa acima do solo (t/ha)", max_digits=12, decimal_places=3, null=True, blank=True)
    estoque_tco2e = models.DecimalField("estoque estimado (tCO₂e)", max_digits=14, decimal_places=2, null=True, blank=True)
    remocao_tco2e = models.DecimalField(
        "remoção estimada desde o inventário anterior (tCO₂e)", max_digits=14, decimal_places=2, null=True, blank=True
    )
    arvores_consideradas = models.PositiveIntegerField(default=0)
    arvores_excluidas = models.PositiveIntegerField(default=0)
    mensagem = models.TextField("observações do cálculo", blank=True)
    memoria_calculo = models.JSONField("memória de cálculo", default=dict)

    class Meta:
        verbose_name = "estimativa de carbono"
        verbose_name_plural = "estimativas de carbono"
        ordering = ["-data_referencia", "-criado_em"]

    def __str__(self):
        return f"Estimativa {self.data_referencia:%d/%m/%Y} · {self.propriedade}"

    @property
    def disponivel(self):
        return self.situacao != self.Situacao.INDISPONIVEL and self.estoque_tco2e is not None
