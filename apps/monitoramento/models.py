import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from apps.core.models import RegistroBase


class FonteDado(models.TextChoices):
    DEMONSTRACAO = "DEMONSTRACAO", "DEMONSTRAÇÃO (dado fictício)"
    SENTINEL2 = "SENTINEL2", "Copernicus Sentinel-2"
    INPE = "INPE", "INPE (focos de calor)"
    VISTORIA = "VISTORIA", "Vistoria de campo"
    AGRICULTOR = "AGRICULTOR", "Relato do agricultor"
    MANUAL = "MANUAL", "Registro manual"


class LeituraVegetacao(RegistroBase):
    """Indicador de vegetação (NDVI) de uma data. NDVI mede vigor da vegetação, não carbono."""

    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="leituras")
    data = models.DateField("data da imagem")
    ndvi_medio = models.DecimalField(
        "NDVI médio", max_digits=4, decimal_places=3, validators=[MinValueValidator(-1), MaxValueValidator(1)]
    )
    ndvi_area_restauracao = models.DecimalField(
        "NDVI médio na área em restauração", max_digits=4, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(-1), MaxValueValidator(1)],
    )
    cobertura_vegetal_pct = models.DecimalField(
        "cobertura vegetal estimada (%)", max_digits=5, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
        help_text="Percentual de pixels com NDVI acima do limiar de vegetação.",
    )
    nuvens_pct = models.DecimalField(
        "cobertura de nuvens (%)", max_digits=5, decimal_places=1, null=True, blank=True,
        validators=[MinValueValidator(0), MaxValueValidator(100)],
    )
    fonte = models.CharField("fonte", max_length=20, choices=FonteDado.choices, default=FonteDado.DEMONSTRACAO)
    identificador_cena = models.CharField("identificador da cena", max_length=200, blank=True)
    observacao = models.CharField("observação", max_length=300, blank=True)

    class Meta:
        verbose_name = "leitura de vegetação"
        verbose_name_plural = "leituras de vegetação"
        ordering = ["-data"]
        unique_together = [("propriedade", "data", "fonte")]

    def __str__(self):
        return f"NDVI {self.ndvi_medio} · {self.data:%d/%m/%Y}"

    def clean(self):
        if self.fonte == FonteDado.SENTINEL2 and not self.identificador_cena:
            raise ValidationError({"identificador_cena": "Leituras do Sentinel-2 precisam do identificador da consulta."})
        if self.fonte == FonteDado.DEMONSTRACAO and not self.demonstrativo:
            raise ValidationError({"fonte": "A fonte DEMONSTRAÇÃO só vale para dados demonstrativos."})

    @property
    def nuvens_alta(self):
        return self.nuvens_pct is not None and self.nuvens_pct > 30


class Alerta(RegistroBase):
    class Tipo(models.TextChoices):
        ATENCAO = "ATENCAO", "Atenção ambiental"
        FOCO_CALOR = "FOCO_CALOR", "Possível foco de calor"
        ALTERACAO_COBERTURA = "ALTERACAO_COBERTURA", "Alteração na cobertura vegetal"
        VISTORIA = "VISTORIA", "Necessidade de vistoria"

    class Status(models.TextChoices):
        NOVO = "NOVO", "Novo"
        EM_ACOMPANHAMENTO = "EM_ACOMPANHAMENTO", "Ocorrência em acompanhamento"
        RESOLVIDO = "RESOLVIDO", "Ocorrência resolvida"
        DESCARTADO = "DESCARTADO", "Descartado (sem ocorrência)"

    class Prioridade(models.TextChoices):
        ALTA = "ALTA", "Alta"
        MEDIA = "MEDIA", "Média"
        BAIXA = "BAIXA", "Baixa"

    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="alertas")
    tipo = models.CharField("tipo de ocorrência", max_length=30, choices=Tipo.choices)
    titulo = models.CharField("título", max_length=160)
    descricao = models.TextField("descrição")
    data = models.DateTimeField("data e hora da detecção")
    latitude = models.DecimalField("latitude", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("longitude", max_digits=9, decimal_places=6, null=True, blank=True)
    fonte = models.CharField("fonte do dado", max_length=20, choices=FonteDado.choices)
    referencia_fonte = models.CharField(
        "referência na fonte", max_length=200, blank=True, help_text="Satélite, identificador do foco, cena etc."
    )
    prioridade = models.CharField("prioridade", max_length=10, choices=Prioridade.choices, default=Prioridade.MEDIA)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.NOVO)
    responsavel = models.ForeignKey(
        settings.AUTH_USER_MODEL, verbose_name="responsável pelo tratamento", null=True, blank=True,
        on_delete=models.SET_NULL, related_name="alertas_responsavel",
    )

    class Meta:
        verbose_name = "alerta ambiental"
        verbose_name_plural = "alertas ambientais"
        ordering = ["-data"]

    def __str__(self):
        return self.titulo

    @property
    def ativo(self):
        return self.status in (self.Status.NOVO, self.Status.EM_ACOMPANHAMENTO)

    @property
    def aviso_natureza(self):
        if self.tipo == self.Tipo.FOCO_CALOR:
            return "Foco de calor é uma detecção térmica por satélite. Não confirma incêndio: requer verificação."
        if self.tipo == self.Tipo.ALTERACAO_COBERTURA:
            return "Variação de índice de vegetação. Pode ter causas sazonais, nuvens ou manejo: requer verificação."
        return ""


class TratamentoAlerta(models.Model):
    alerta = models.ForeignKey(Alerta, on_delete=models.CASCADE, related_name="tratamentos")
    data = models.DateTimeField("data", auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    status_anterior = models.CharField(max_length=20, choices=Alerta.Status.choices)
    status_novo = models.CharField(max_length=20, choices=Alerta.Status.choices)
    comentario = models.TextField("comentário")

    class Meta:
        verbose_name = "tratamento de alerta"
        verbose_name_plural = "tratamentos de alerta"
        ordering = ["-data"]


class VisitaTecnica(RegistroBase):
    class Objetivo(models.TextChoices):
        DIAGNOSTICO = "DIAGNOSTICO", "Diagnóstico inicial"
        ACOMPANHAMENTO = "ACOMPANHAMENTO", "Acompanhamento do plantio"
        INVENTARIO = "INVENTARIO", "Inventário de campo"
        OCORRENCIA = "OCORRENCIA", "Verificação de alerta / ocorrência"
        ASSISTENCIA = "ASSISTENCIA", "Assistência técnica"

    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="visitas")
    tecnico = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="técnico", null=True, on_delete=models.SET_NULL)
    data = models.DateField("data da visita")
    objetivo = models.CharField("objetivo", max_length=20, choices=Objetivo.choices)
    alerta = models.ForeignKey(Alerta, verbose_name="alerta verificado", null=True, blank=True, on_delete=models.SET_NULL, related_name="visitas")
    observacoes = models.TextField("observações de campo")
    recomendacoes = models.TextField("recomendações", blank=True)

    class Meta:
        verbose_name = "visita técnica"
        verbose_name_plural = "visitas técnicas"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_objetivo_display()} · {self.data:%d/%m/%Y}"


def caminho_evidencia(instancia, nome_arquivo):
    _, extensao = os.path.splitext(nome_arquivo)
    return f"evidencias/{instancia.propriedade_id}/{uuid.uuid4().hex}{extensao.lower()}"


def validar_imagem(arquivo):
    _, extensao = os.path.splitext(arquivo.name)
    if extensao.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValidationError("Envie uma imagem JPG, PNG ou WEBP.")
    if arquivo.size and arquivo.size > settings.TAMANHO_MAXIMO_UPLOAD_MB * 1024 * 1024:
        raise ValidationError(f"A imagem passa de {settings.TAMANHO_MAXIMO_UPLOAD_MB} MB.")


class Evidencia(RegistroBase):
    class Tipo(models.TextChoices):
        FOTO_PROPRIEDADE = "FOTO_PROPRIEDADE", "Foto da propriedade"
        FOTO_CAMPO = "FOTO_CAMPO", "Foto de campo / vistoria"
        IMAGEM_SATELITE = "IMAGEM_SATELITE", "Imagem de satélite"
        OCORRENCIA = "OCORRENCIA", "Evidência de ocorrência"

    propriedade = models.ForeignKey("propriedades.Propriedade", on_delete=models.CASCADE, related_name="evidencias")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices, default=Tipo.FOTO_CAMPO)
    imagem = models.ImageField("imagem", upload_to=caminho_evidencia, validators=[validar_imagem])
    legenda = models.CharField("legenda", max_length=200)
    data = models.DateField("data da captura")
    visita = models.ForeignKey(VisitaTecnica, null=True, blank=True, on_delete=models.SET_NULL, related_name="evidencias")
    alerta = models.ForeignKey(Alerta, null=True, blank=True, on_delete=models.SET_NULL, related_name="evidencias")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)

    class Meta:
        verbose_name = "evidência"
        verbose_name_plural = "imagens e evidências"
        ordering = ["-data"]

    def __str__(self):
        return self.legenda
