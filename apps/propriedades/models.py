from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Sum

from apps.core import geo
from apps.core.models import RegistroBase

UFS = [
    ("AC", "AC"), ("AL", "AL"), ("AP", "AP"), ("AM", "AM"), ("BA", "BA"), ("CE", "CE"), ("DF", "DF"), ("ES", "ES"),
    ("GO", "GO"), ("MA", "MA"), ("MT", "MT"), ("MS", "MS"), ("MG", "MG"), ("PA", "PA"), ("PB", "PB"), ("PR", "PR"),
    ("PE", "PE"), ("PI", "PI"), ("RJ", "RJ"), ("RN", "RN"), ("RS", "RS"), ("RO", "RO"), ("RR", "RR"), ("SC", "SC"),
    ("SP", "SP"), ("SE", "SE"), ("TO", "TO"),
]

BIOMAS = [
    ("AMAZONIA", "Amazônia"),
    ("CERRADO", "Cerrado"),
    ("PANTANAL", "Pantanal"),
    ("TRANSICAO", "Transição Amazônia-Cerrado"),
    ("OUTRO", "Outro"),
]

HA = {"max_digits": 10, "decimal_places": 2, "validators": [MinValueValidator(Decimal("0"))]}


def validar_cpf_cnpj(valor):
    digitos = "".join(c for c in valor if c.isdigit())
    if len(digitos) not in (11, 14):
        raise ValidationError("Informe um CPF (11 dígitos) ou CNPJ (14 dígitos).")


class Agricultor(RegistroBase):
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        verbose_name="usuário de acesso",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="agricultor",
    )
    nome = models.CharField("nome completo", max_length=160)
    cpf_cnpj = models.CharField(
        "CPF/CNPJ", max_length=20, validators=[validar_cpf_cnpj], help_text="Dado pessoal: visível só para o administrador e o próprio agricultor."
    )
    telefone = models.CharField("telefone", max_length=30, blank=True)
    email = models.EmailField("e-mail", blank=True)
    municipio = models.CharField("município", max_length=120)
    uf = models.CharField("UF", max_length=2, choices=UFS, default="MT")
    associacao = models.CharField("associação / cooperativa", max_length=160, blank=True)
    tipo_produtor = models.CharField(
        "perfil produtivo",
        max_length=40,
        choices=[
            ("AGRICULTURA_FAMILIAR", "Agricultura familiar"),
            ("ASSENTADO", "Assentado da reforma agrária"),
            ("PEQUENO", "Pequeno produtor"),
            ("MEDIO", "Médio produtor"),
            ("COMUNIDADE", "Comunidade tradicional"),
        ],
        default="AGRICULTURA_FAMILIAR",
    )
    observacoes = models.TextField("observações", blank=True)

    class Meta:
        verbose_name = "agricultor"
        verbose_name_plural = "agricultores"
        ordering = ["nome"]

    def __str__(self):
        return self.nome


class Propriedade(RegistroBase):
    class Status(models.TextChoices):
        CADASTRADA = "CADASTRADA", "Cadastrada"
        EM_ANALISE = "EM_ANALISE", "Em análise"
        APROVADA = "APROVADA", "Aprovada para participação"
        EM_RESTAURACAO = "EM_RESTAURACAO", "Em restauração"
        EM_MONITORAMENTO = "EM_MONITORAMENTO", "Em monitoramento"
        SUSPENSA = "SUSPENSA", "Suspensa"

    nome = models.CharField("nome da propriedade", max_length=160)
    agricultor = models.ForeignKey(Agricultor, verbose_name="proprietário / responsável", on_delete=models.PROTECT, related_name="propriedades")
    municipio = models.CharField("município", max_length=120)
    uf = models.CharField("UF", max_length=2, choices=UFS, default="MT")
    bioma = models.CharField("bioma", max_length=20, choices=BIOMAS, default="CERRADO")
    codigo_car = models.CharField("código do CAR", max_length=60, blank=True, help_text="Número do Cadastro Ambiental Rural, se houver.")
    latitude = models.DecimalField("latitude", max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField("longitude", max_digits=9, decimal_places=6, null=True, blank=True)
    geometria = models.JSONField(
        "delimitação (GeoJSON)", null=True, blank=True, help_text="Polígono em WGS84. Desenhe no mapa ou cole um GeoJSON."
    )
    area_total_ha = models.DecimalField("área total (ha)", **HA)
    area_degradada_ha = models.DecimalField("área degradada (ha)", default=0, **HA)
    area_vegetacao_ha = models.DecimalField("vegetação nativa existente (ha)", default=0, **HA)
    area_restauracao_ha = models.DecimalField("área destinada à restauração (ha)", default=0, **HA)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.CADASTRADA)
    tecnicos = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        verbose_name="técnicos responsáveis",
        blank=True,
        related_name="propriedades_atribuidas",
        limit_choices_to={"perfil": "TECNICO"},
    )
    descricao = models.TextField("descrição", blank=True)

    class Meta:
        verbose_name = "propriedade"
        verbose_name_plural = "propriedades"
        ordering = ["nome"]

    def __str__(self):
        return self.nome

    def clean(self):
        erros = {}
        total = self.area_total_ha or 0
        for campo in ("area_degradada_ha", "area_vegetacao_ha", "area_restauracao_ha"):
            if (getattr(self, campo) or 0) > total:
                erros[campo] = "Não pode ser maior que a área total."
        if (self.area_degradada_ha or 0) + (self.area_vegetacao_ha or 0) > total:
            erros["area_vegetacao_ha"] = "Área degradada + vegetação existente passa da área total."
        if self.geometria:
            erro = geo.validar_poligono(self.geometria)
            if erro:
                erros["geometria"] = erro
        if erros:
            raise ValidationError(erros)

    def save(self, *args, **kwargs):
        if self.geometria and (self.latitude is None or self.longitude is None):
            c = geo.centroide(self.geometria)
            if c:
                self.latitude, self.longitude = round(Decimal(c[0]), 6), round(Decimal(c[1]), 6)
        super().save(*args, **kwargs)

    # ---- dados derivados ----
    @property
    def area_poligono_ha(self):
        return geo.area_ha(self.geometria) if self.geometria else None

    @property
    def area_outros_usos_ha(self):
        return max(Decimal("0"), (self.area_total_ha or 0) - (self.area_degradada_ha or 0) - (self.area_vegetacao_ha or 0))

    @property
    def area_plantada_ha(self):
        return self.plantios.aggregate(t=Sum("area_ha"))["t"] or Decimal("0")

    @property
    def mudas_plantadas(self):
        return self.plantios.aggregate(t=Sum("quantidade"))["t"] or 0

    @property
    def mudas_planejadas(self):
        return PlanoEspecie.objects.filter(plano__propriedade=self).aggregate(t=Sum("quantidade_mudas"))["t"] or 0

    @property
    def plano_atual(self):
        return self.planos.order_by("-criado_em").first()

    @property
    def diagnostico_atual(self):
        return self.diagnosticos.order_by("-data").first()

    @property
    def ultima_leitura(self):
        return self.leituras.order_by("-data").first()

    @property
    def alertas_ativos(self):
        return self.alertas.exclude(status__in=["RESOLVIDO", "DESCARTADO"])


class ZonaUsoSolo(RegistroBase):
    """Polígonos internos da propriedade (camada de uso do solo)."""

    class Classe(models.TextChoices):
        VEGETACAO = "VEGETACAO", "Vegetação nativa"
        DEGRADADA = "DEGRADADA", "Área degradada"
        RESTAURACAO = "RESTAURACAO", "Área em restauração"
        PRODUCAO = "PRODUCAO", "Produção agropecuária"
        APP = "APP", "Área de preservação permanente"
        OUTRO = "OUTRO", "Outro uso"

    propriedade = models.ForeignKey(Propriedade, on_delete=models.CASCADE, related_name="zonas")
    classe = models.CharField("classe", max_length=20, choices=Classe.choices)
    geometria = models.JSONField("polígono (GeoJSON)")
    fonte = models.CharField("fonte", max_length=120, default="Delimitação manual")
    data_referencia = models.DateField("data de referência", null=True, blank=True)

    class Meta:
        verbose_name = "zona de uso do solo"
        verbose_name_plural = "zonas de uso do solo"

    def __str__(self):
        return f"{self.get_classe_display()} · {self.propriedade}"

    @property
    def area_ha(self):
        return geo.area_ha(self.geometria)


class DiagnosticoAmbiental(RegistroBase):
    class Degradacao(models.TextChoices):
        BAIXO = "BAIXO", "Baixo"
        MODERADO = "MODERADO", "Moderado"
        ALTO = "ALTO", "Alto"
        SEVERO = "SEVERO", "Severo"

    propriedade = models.ForeignKey(Propriedade, on_delete=models.CASCADE, related_name="diagnosticos")
    data = models.DateField("data do diagnóstico")
    responsavel = models.ForeignKey(settings.AUTH_USER_MODEL, verbose_name="responsável técnico", null=True, blank=True, on_delete=models.SET_NULL)
    nivel_degradacao = models.CharField("nível de degradação", max_length=20, choices=Degradacao.choices)
    solo = models.TextField("condição do solo")
    recursos_hidricos = models.TextField("recursos hídricos", blank=True)
    vegetacao_remanescente = models.TextField("vegetação remanescente", blank=True)
    historico_uso = models.TextField("histórico de uso", blank=True)
    historico_fogo = models.TextField("histórico de fogo", blank=True)
    potencial_regeneracao = models.CharField(
        "potencial de regeneração natural",
        max_length=10,
        choices=[("BAIXO", "Baixo"), ("MEDIO", "Médio"), ("ALTO", "Alto")],
        default="MEDIO",
    )
    recomendacoes = models.TextField("recomendações")

    class Meta:
        verbose_name = "diagnóstico ambiental"
        verbose_name_plural = "diagnósticos ambientais"
        ordering = ["-data"]

    def __str__(self):
        return f"Diagnóstico {self.data:%d/%m/%Y} · {self.propriedade}"


class Especie(RegistroBase):
    class Grupo(models.TextChoices):
        PIONEIRA = "PIONEIRA", "Pioneira"
        SECUNDARIA = "SECUNDARIA", "Secundária"
        CLIMAX = "CLIMAX", "Clímax"
        PRODUTIVA = "PRODUTIVA", "Produtiva / frutífera"

    nome_cientifico = models.CharField("nome científico", max_length=160, unique=True)
    nome_popular = models.CharField("nome popular", max_length=160)
    grupo = models.CharField("grupo ecológico", max_length=20, choices=Grupo.choices)
    nativa = models.BooleanField("nativa do bioma", default=True)
    uso_produtivo = models.CharField("uso produtivo", max_length=160, blank=True, help_text="Ex.: fruto, castanha, madeira, óleo.")
    densidade_madeira = models.DecimalField(
        "densidade da madeira (g/cm³)",
        max_digits=4,
        decimal_places=3,
        null=True,
        blank=True,
        help_text="Necessária para a estimativa alométrica. Sem ela, a espécie fica fora do cálculo.",
    )
    fonte_densidade = models.CharField("fonte da densidade", max_length=200, blank=True)

    class Meta:
        verbose_name = "espécie"
        verbose_name_plural = "espécies"
        ordering = ["nome_popular"]

    def __str__(self):
        return f"{self.nome_popular} ({self.nome_cientifico})"


class PlanoRestauracao(RegistroBase):
    class Modelo(models.TextChoices):
        SAF = "SAF", "Sistema agroflorestal (SAF)"
        PLANTIO_TOTAL = "PLANTIO_TOTAL", "Plantio em área total"
        ENRIQUECIMENTO = "ENRIQUECIMENTO", "Enriquecimento"
        REGENERACAO = "REGENERACAO", "Regeneração natural assistida"
        NUCLEACAO = "NUCLEACAO", "Nucleação"

    class Status(models.TextChoices):
        RASCUNHO = "RASCUNHO", "Em elaboração"
        APROVADO = "APROVADO", "Aprovado"
        EM_EXECUCAO = "EM_EXECUCAO", "Em execução"
        CONCLUIDO = "CONCLUIDO", "Concluído"

    propriedade = models.ForeignKey(Propriedade, on_delete=models.CASCADE, related_name="planos")
    titulo = models.CharField("título", max_length=160)
    modelo = models.CharField("modelo de restauração", max_length=20, choices=Modelo.choices)
    area_ha = models.DecimalField("área do plano (ha)", **HA)
    objetivo = models.TextField("objetivo")
    cronograma = models.TextField("cronograma", blank=True)
    data_inicio = models.DateField("início previsto", null=True, blank=True)
    data_fim = models.DateField("conclusão prevista", null=True, blank=True)
    custo_estimado = models.DecimalField("custo estimado (R$)", max_digits=14, decimal_places=2, null=True, blank=True)
    status = models.CharField("status", max_length=20, choices=Status.choices, default=Status.RASCUNHO)

    class Meta:
        verbose_name = "plano de restauração"
        verbose_name_plural = "planos de restauração"
        ordering = ["-criado_em"]

    def __str__(self):
        return self.titulo

    def clean(self):
        if self.propriedade_id and self.area_ha and self.area_ha > (self.propriedade.area_restauracao_ha or 0):
            raise ValidationError({"area_ha": "O plano não pode passar da área destinada à restauração da propriedade."})

    @property
    def total_mudas(self):
        return self.especies.aggregate(t=Sum("quantidade_mudas"))["t"] or 0


class PlanoEspecie(models.Model):
    plano = models.ForeignKey(PlanoRestauracao, on_delete=models.CASCADE, related_name="especies")
    especie = models.ForeignKey(Especie, on_delete=models.PROTECT)
    quantidade_mudas = models.PositiveIntegerField("mudas planejadas", validators=[MinValueValidator(1)])

    class Meta:
        verbose_name = "espécie do plano"
        verbose_name_plural = "espécies do plano"
        unique_together = [("plano", "especie")]

    def __str__(self):
        return f"{self.especie.nome_popular}: {self.quantidade_mudas}"


class Atividade(RegistroBase):
    class Tipo(models.TextChoices):
        PREPARO = "PREPARO", "Preparo do solo"
        PLANTIO = "PLANTIO", "Plantio"
        MANUTENCAO = "MANUTENCAO", "Manutenção / coroamento"
        CERCAMENTO = "CERCAMENTO", "Cercamento"
        ACEIRO = "ACEIRO", "Aceiro / prevenção de fogo"
        IRRIGACAO = "IRRIGACAO", "Irrigação"
        CAPACITACAO = "CAPACITACAO", "Capacitação"
        COLHEITA = "COLHEITA", "Colheita"
        OUTRO = "OUTRO", "Outra"

    propriedade = models.ForeignKey(Propriedade, on_delete=models.CASCADE, related_name="atividades")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    data = models.DateField("data")
    descricao = models.TextField("descrição")
    responsavel = models.CharField("executado por", max_length=160, blank=True)

    class Meta:
        verbose_name = "atividade"
        verbose_name_plural = "atividades"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.data:%d/%m/%Y}"
