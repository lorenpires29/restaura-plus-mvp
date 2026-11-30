import os
import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models


def padrao_demonstrativo():
    """Registros criados com o modo demonstração ligado ficam marcados como DEMONSTRAÇÃO."""
    return settings.MODO_DEMONSTRACAO


class Perfil(models.TextChoices):
    ADMIN = "ADMIN", "Administrador"
    AGRICULTOR = "AGRICULTOR", "Agricultor"
    INVESTIDOR = "INVESTIDOR", "Investidor / Instituição"
    TECNICO = "TECNICO", "Técnico ambiental"


class Usuario(AbstractUser):
    perfil = models.CharField("perfil", max_length=20, choices=Perfil.choices, default=Perfil.AGRICULTOR)
    instituicao = models.ForeignKey(
        "financiamento.Instituicao",
        verbose_name="instituição",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="usuarios",
        help_text="Obrigatório para o perfil Investidor / Instituição.",
    )
    telefone = models.CharField("telefone", max_length=30, blank=True)
    cargo = models.CharField("cargo / função", max_length=120, blank=True)

    class Meta:
        verbose_name = "usuário"
        verbose_name_plural = "usuários"
        ordering = ["first_name", "username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def e_admin(self):
        return self.is_superuser or self.perfil == Perfil.ADMIN

    @property
    def e_agricultor(self):
        return self.perfil == Perfil.AGRICULTOR

    @property
    def e_investidor(self):
        return self.perfil == Perfil.INVESTIDOR

    @property
    def e_tecnico(self):
        return self.perfil == Perfil.TECNICO

    @property
    def iniciais(self):
        nome = self.get_full_name() or self.username
        partes = [p for p in nome.split() if p]
        return "".join(p[0] for p in partes[:2]).upper()

    def clean(self):
        if self.perfil == Perfil.INVESTIDOR and not self.instituicao_id:
            raise ValidationError({"instituicao": "Usuários do perfil Investidor precisam estar ligados a uma instituição."})


class RegistroBase(models.Model):
    """Campos comuns: datas, autoria e marcação de dado demonstrativo."""

    criado_em = models.DateTimeField("criado em", auto_now_add=True)
    atualizado_em = models.DateTimeField("atualizado em", auto_now=True)
    criado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="criado por",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        editable=False,
    )
    demonstrativo = models.BooleanField(
        "dado demonstrativo",
        default=padrao_demonstrativo,
        help_text="Marcado como DEMONSTRAÇÃO: dado fictício, não representa caso real.",
    )

    class Meta:
        abstract = True


# ---------------------------------------------------------------------------
# Documentos (estrutura pronta para armazenamento em nuvem via STORAGES)
# ---------------------------------------------------------------------------

def caminho_documento(instancia, nome_arquivo):
    _, extensao = os.path.splitext(nome_arquivo)
    return f"documentos/{instancia.categoria.lower()}/{uuid.uuid4().hex}{extensao.lower()}"


def validar_arquivo(arquivo):
    _, extensao = os.path.splitext(arquivo.name)
    if extensao.lower() not in settings.EXTENSOES_DOCUMENTO:
        raise ValidationError(
            f"Formato {extensao or 'desconhecido'} não aceito. Use: {', '.join(settings.EXTENSOES_DOCUMENTO)}."
        )
    limite = settings.TAMANHO_MAXIMO_UPLOAD_MB * 1024 * 1024
    if arquivo.size and arquivo.size > limite:
        raise ValidationError(f"O arquivo passa de {settings.TAMANHO_MAXIMO_UPLOAD_MB} MB.")


class Documento(RegistroBase):
    class Categoria(models.TextChoices):
        FUNDIARIO = "FUNDIARIO", "Documentação fundiária"
        CAR = "CAR", "Cadastro Ambiental Rural (CAR)"
        AUTORIZACAO = "AUTORIZACAO", "Autorização / licença"
        CONTRATO = "CONTRATO", "Contrato"
        CONSENTIMENTO = "CONSENTIMENTO", "Consentimento"
        TECNICO = "TECNICO", "Documento técnico do projeto"
        COMPROVANTE = "COMPROVANTE", "Comprovante financeiro"
        AUDITORIA = "AUDITORIA", "Relatório de auditoria"
        EMISSAO = "EMISSAO", "Evidência de emissão no registro"
        TRANSACAO = "TRANSACAO", "Comprovante de venda / transferência"
        RELATORIO = "RELATORIO", "Relatório"
        OUTRO = "OUTRO", "Outro"

    class Situacao(models.TextChoices):
        PENDENTE = "PENDENTE", "Pendente de análise"
        APROVADO = "APROVADO", "Conferido"
        REJEITADO = "REJEITADO", "Com pendência"

    titulo = models.CharField("título", max_length=200)
    categoria = models.CharField("categoria", max_length=20, choices=Categoria.choices, default=Categoria.OUTRO)
    arquivo = models.FileField("arquivo", upload_to=caminho_documento, validators=[validar_arquivo], blank=True)
    descricao = models.TextField("descrição", blank=True)
    situacao = models.CharField("situação", max_length=20, choices=Situacao.choices, default=Situacao.PENDENTE)
    data_documento = models.DateField("data do documento", null=True, blank=True)
    confidencial = models.BooleanField(
        "confidencial", default=False, help_text="Visível só para administradores, técnicos atribuídos e o próprio agricultor."
    )
    propriedade = models.ForeignKey(
        "propriedades.Propriedade", null=True, blank=True, on_delete=models.CASCADE, related_name="documentos"
    )
    projeto_restauracao = models.ForeignKey(
        "financiamento.ProjetoRestauracao", null=True, blank=True, on_delete=models.CASCADE, related_name="documentos"
    )
    projeto_carbono = models.ForeignKey(
        "mercado.ProjetoCarbono", null=True, blank=True, on_delete=models.CASCADE, related_name="documentos"
    )

    class Meta:
        verbose_name = "documento"
        verbose_name_plural = "documentos"
        ordering = ["-criado_em"]

    def __str__(self):
        return self.titulo

    @property
    def tem_arquivo(self):
        return bool(self.arquivo)

    @property
    def extensao(self):
        if not self.arquivo:
            return ""
        return os.path.splitext(self.arquivo.name)[1].lstrip(".").upper()


# ---------------------------------------------------------------------------
# Histórico de alterações e notificações
# ---------------------------------------------------------------------------

class HistoricoAlteracao(models.Model):
    class Acao(models.TextChoices):
        CRIACAO = "CRIACAO", "Criação"
        ALTERACAO = "ALTERACAO", "Alteração"
        EXCLUSAO = "EXCLUSAO", "Exclusão"
        STATUS = "STATUS", "Mudança de status"
        ACESSO = "ACESSO", "Acesso a dado restrito"

    data = models.DateTimeField("data", auto_now_add=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    acao = models.CharField("ação", max_length=20, choices=Acao.choices)
    modelo = models.CharField("tipo de registro", max_length=80)
    objeto_id = models.CharField("identificador", max_length=40)
    objeto_repr = models.CharField("registro", max_length=200)
    detalhes = models.TextField("detalhes", blank=True)

    class Meta:
        verbose_name = "histórico de alteração"
        verbose_name_plural = "histórico de alterações"
        ordering = ["-data"]

    def __str__(self):
        return f"{self.get_acao_display()} · {self.objeto_repr}"


class Notificacao(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notificacoes")
    titulo = models.CharField(max_length=160)
    texto = models.CharField(max_length=300, blank=True)
    link = models.CharField(max_length=300, blank=True)
    lida = models.BooleanField(default=False)
    criada_em = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "notificação"
        verbose_name_plural = "notificações"
        ordering = ["-criada_em"]

    def __str__(self):
        return self.titulo


class VisitaLanding(models.Model):
    """Registra visualizações públicas da página inicial, sem armazenar IP."""
    criada_em = models.DateTimeField("acessada em", auto_now_add=True)

    class Meta:
        verbose_name = "acesso à landing page"
        verbose_name_plural = "acessos à landing page"
        ordering = ["-criada_em"]


class ContatoInteresse(models.Model):
    class Interesse(models.TextChoices):
        PRODUTOR = "PRODUTOR", "Produtor rural"
        EMPRESA = "EMPRESA", "Empresa"
        BANCO = "BANCO", "Banco / instituição financeira"
        FUNDACAO = "FUNDACAO", "Fundação / instituto"
        PARCEIRO = "PARCEIRO", "Parceiro técnico"
        OUTRO = "OUTRO", "Outro"

    class Situacao(models.TextChoices):
        NOVO = "NOVO", "Novo"
        CONTATADO = "CONTATADO", "Em contato"
        CONCLUIDO = "CONCLUIDO", "Concluído"

    nome = models.CharField("nome", max_length=140)
    email = models.EmailField("e-mail")
    telefone = models.CharField("telefone / WhatsApp", max_length=30, blank=True)
    organizacao = models.CharField("organização", max_length=160, blank=True)
    interesse = models.CharField("perfil de interesse", max_length=20, choices=Interesse.choices)
    mensagem = models.TextField("mensagem", max_length=2000)
    situacao = models.CharField("situação", max_length=20, choices=Situacao.choices, default=Situacao.NOVO)
    criado_em = models.DateTimeField("recebido em", auto_now_add=True)

    class Meta:
        verbose_name = "contato de interesse"
        verbose_name_plural = "contatos de interesse"
        ordering = ["-criado_em"]

    def __str__(self):
        return f"{self.nome} · {self.get_interesse_display()}"


class AcessoDemonstrativo(models.Model):
    """Registra cada autenticação bem-sucedida na conta demonstrativa do agricultor."""
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="acessos_demonstrativos",
    )
    acessado_em = models.DateTimeField("acessado em", auto_now_add=True)

    class Meta:
        verbose_name = "acesso demonstrativo"
        verbose_name_plural = "acessos demonstrativos"
        ordering = ["-acessado_em"]

    def __str__(self):
        return f"Acesso demonstrativo · {self.acessado_em:%d/%m/%Y %H:%M}"
