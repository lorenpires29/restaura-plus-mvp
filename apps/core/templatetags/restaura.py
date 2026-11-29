"""Filtros e tags de interface: moeda, números, ícones, selos de status."""
from decimal import Decimal, InvalidOperation

from django import template
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()


def _formatar(valor, casas=0):
    try:
        numero = Decimal(str(valor))
    except (InvalidOperation, TypeError, ValueError):
        return "—"
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


@register.filter
def brl(valor):
    if valor is None or valor == "":
        return "—"
    return f"R$ {_formatar(valor, 2)}"


@register.filter
def brl_curto(valor):
    """R$ 1,2 mi / R$ 350 mil."""
    try:
        numero = float(valor or 0)
    except (TypeError, ValueError):
        return "—"
    if abs(numero) >= 1_000_000:
        return f"R$ {_formatar(numero / 1_000_000, 1)} mi"
    if abs(numero) >= 1_000:
        return f"R$ {_formatar(numero / 1_000, 0)} mil"
    return f"R$ {_formatar(numero, 0)}"


@register.filter
def num(valor, casas=0):
    if valor is None or valor == "":
        return "—"
    return _formatar(valor, int(casas))


@register.filter
def pct(valor, casas=0):
    if valor is None:
        return "—"
    return f"{_formatar(valor, int(casas))}%"


@register.filter
def mascarar(documento):
    """CPF/CNPJ mascarado: ***.456.789-** ."""
    if not documento:
        return "—"
    digitos = "".join(c for c in documento if c.isdigit())
    if len(digitos) == 11:
        return f"***.{digitos[3:6]}.{digitos[6:9]}-**"
    if len(digitos) == 14:
        return f"**.***.{digitos[5:8]}/{digitos[8:12]}-**"
    return "•••••••"


@register.filter
def percentual_de(parte, todo):
    try:
        parte, todo = float(parte or 0), float(todo or 0)
    except (TypeError, ValueError):
        return 0
    if todo <= 0:
        return 0
    return max(0, min(100, round(parte / todo * 100)))


@register.filter
def widget_tipo(campo):
    from django import forms

    w = campo.field.widget
    if isinstance(w, forms.CheckboxInput):
        return "checkbox"
    if isinstance(w, forms.Textarea):
        return "textarea"
    return "outro"


@register.filter
def campo_largo(campo):
    from django import forms

    w = campo.field.widget
    return getattr(campo.field, "largo", False) or isinstance(w, (forms.Textarea, forms.SelectMultiple, forms.CheckboxSelectMultiple))


@register.filter
def get(dicionario, chave):
    try:
        return dicionario.get(chave)
    except AttributeError:
        return None


# ---------------------------------------------------------------------------
# Ícones (traço simples, 24x24)
# ---------------------------------------------------------------------------
ICONES = {
    "painel": '<rect x="3" y="3" width="7" height="9"/><rect x="14" y="3" width="7" height="5"/><rect x="14" y="12" width="7" height="9"/><rect x="3" y="16" width="7" height="5"/>',
    "propriedade": '<path d="M3 20h18"/><path d="M5 20V10l7-5 7 5v10"/><path d="M10 20v-5h4v5"/>',
    "agricultor": '<circle cx="12" cy="8" r="4"/><path d="M4 21c1.5-4 4.5-6 8-6s6.5 2 8 6"/>',
    "satelite": '<path d="M13 7 9 3 5 7l4 4"/><path d="m17 11 4 4-4 4-4-4"/><path d="m8 12 4 4 6-6-4-4Z"/><path d="m16 8 3-3"/><path d="M9 21a6 6 0 0 0-6-6"/>',
    "alerta": '<path d="M12 3 2 20h20L12 3Z"/><path d="M12 10v4"/><path d="M12 17h.01"/>',
    "fogo": '<path d="M12 3c1 3 4 5 4 9a4 4 0 1 1-8 0c0-2 1-3 2-4 0 2 1 3 2 3 0-3-1-5 0-8Z"/>',
    "vistoria": '<path d="M9 5H5v16h14V5h-4"/><rect x="9" y="3" width="6" height="4" rx="1"/><path d="m9 14 2 2 4-4"/>',
    "folha": '<path d="M5 19c0-9 6-14 15-15-1 9-6 15-15 15Z"/><path d="M5 19 13 11"/>',
    "arvore": '<path d="M12 22v-6"/><path d="M12 16c-4 0-7-2.5-7-6a7 7 0 0 1 14 0c0 3.5-3 6-7 6Z"/>',
    "regua": '<path d="m3 17 14-14 4 4L7 21Z"/><path d="m7 13 2 2"/><path d="m10 10 2 2"/><path d="m13 7 2 2"/>',
    "carbono": '<circle cx="12" cy="12" r="9"/><path d="M15 9.5a3.5 3.5 0 1 0 0 5"/>',
    "financiamento": '<rect x="2" y="6" width="20" height="13" rx="1"/><path d="M2 10h20"/><path d="M6 15h4"/>',
    "instituicao": '<path d="M3 21h18"/><path d="M4 10h16"/><path d="m12 3 8 5H4l8-5Z"/><path d="M6 10v8M10 10v8M14 10v8M18 10v8"/>',
    "aporte": '<path d="M12 3v14"/><path d="m6 11 6 6 6-6"/><path d="M4 21h16"/>',
    "transparencia": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "certificado": '<circle cx="12" cy="9" r="6"/><path d="m8.5 14-1.5 7 5-3 5 3-1.5-7"/>',
    "mercado": '<path d="M3 3v18h18"/><path d="m7 15 4-4 3 3 6-7"/>',
    "auditoria": '<circle cx="11" cy="11" r="7"/><path d="m21 21-5-5"/><path d="m8 11 2 2 4-4"/>',
    "relatorio": '<path d="M14 3H6v18h12V7Z"/><path d="M14 3v4h4"/><path d="M9 13h6M9 17h6"/>',
    "usuarios": '<circle cx="9" cy="8" r="3.5"/><path d="M2.5 20c1-3.5 3.5-5 6.5-5s5.5 1.5 6.5 5"/><path d="M16 4.5a3.5 3.5 0 0 1 0 7"/><path d="M18 15c2 .7 3 2.2 3.5 5"/>',
    "historico": '<path d="M3 12a9 9 0 1 0 3-6.7"/><path d="M3 4v4h4"/><path d="M12 7v5l3 2"/>',
    "integracao": '<path d="M9 7H6a5 5 0 0 0 0 10h3"/><path d="M15 7h3a5 5 0 0 1 0 10h-3"/><path d="M8 12h8"/>',
    "sino": '<path d="M6 16V11a6 6 0 0 1 12 0v5l2 2H4Z"/><path d="M10 21h4"/>',
    "menu": '<path d="M3 6h18M3 12h18M3 18h18"/>',
    "recolher": '<path d="m15 6-6 6 6 6"/>',
    "mais": '<path d="M12 5v14M5 12h14"/>',
    "editar": '<path d="m4 20 4-1 11-11-3-3L5 16Z"/><path d="m14 6 3 3"/>',
    "excluir": '<path d="M4 7h16"/><path d="M10 11v6M14 11v6"/><path d="M6 7l1 13h10l1-13"/><path d="M9 7V4h6v3"/>',
    "baixar": '<path d="M12 4v11"/><path d="m7 10 5 5 5-5"/><path d="M4 20h16"/>',
    "enviar": '<path d="M12 20V9"/><path d="m7 14 5-5 5 5"/><path d="M4 4h16"/>',
    "busca": '<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
    "mapa": '<path d="m3 6 6-3 6 3 6-3v15l-6 3-6-3-6 3Z"/><path d="M9 3v15M15 6v15"/>',
    "camadas": '<path d="m12 3 9 5-9 5-9-5 9-5Z"/><path d="m3 13 9 5 9-5"/>',
    "check": '<path d="m5 12 5 5 9-10"/>',
    "x": '<path d="M6 6l12 12M18 6 6 18"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><path d="M12 8h.01"/>',
    "cadeado": '<rect x="5" y="11" width="14" height="10" rx="1"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
    "sair": '<path d="M15 4h4v16h-4"/><path d="m10 8-4 4 4 4"/><path d="M6 12h10"/>',
    "seta": '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    "documento": '<path d="M14 3H6v18h12V7Z"/><path d="M14 3v4h4"/>',
    "foto": '<rect x="3" y="5" width="18" height="15" rx="1"/><circle cx="9" cy="11" r="2"/><path d="m21 17-5-5-9 8"/>',
    "calendario": '<rect x="3" y="5" width="18" height="16" rx="1"/><path d="M3 10h18M8 3v4M16 3v4"/>',
    "pin": '<path d="M12 21s7-6.2 7-12a7 7 0 0 0-14 0c0 5.8 7 12 7 12Z"/><circle cx="12" cy="9" r="2.5"/>',
    "contrato": '<path d="M14 3H6v18h12V7Z"/><path d="M14 3v4h4"/><path d="M8 17c1.5-2 2.5-2 3 0s1.5 1 2.5-.5"/>',
    "repasse": '<path d="M7 7h11l-3-3"/><path d="M17 17H6l3 3"/>',
}


@register.simple_tag
def icone(nome, classe=""):
    caminho = ICONES.get(nome, ICONES["info"])
    return format_html(
        '<svg class="ico {}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        'stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{}</svg>',
        classe,
        mark_safe(caminho),
    )


# ---------------------------------------------------------------------------
# Selos
# ---------------------------------------------------------------------------
TONS_STATUS = {
    # propriedade
    "CADASTRADA": "neutro", "EM_ANALISE": "aviso", "APROVADA": "info", "EM_RESTAURACAO": "sucesso",
    "EM_MONITORAMENTO": "floresta", "SUSPENSA": "perigo",
    # alertas
    "NOVO": "perigo", "EM_ACOMPANHAMENTO": "aviso", "RESOLVIDO": "sucesso", "DESCARTADO": "neutro",
    "ALTA": "perigo", "MEDIA": "aviso", "BAIXA": "neutro",
    "SEVERO": "perigo", "ALTO": "perigo", "MODERADO": "aviso", "BAIXO": "neutro",
    # projetos
    "RASCUNHO": "neutro", "CAPTANDO": "info", "EM_EXECUCAO": "sucesso", "CONCLUIDO": "floresta", "CANCELADO": "perigo",
    # documentos / checklist
    "PENDENTE": "aviso", "APROVADO": "sucesso", "REJEITADO": "perigo", "ENVIADO": "info", "NAO_APLICAVEL": "neutro",
    # auditoria
    "EM_ANDAMENTO": "aviso", "REPROVADO": "perigo", "COM_PENDENCIAS": "aviso",
    # contratos
    "ASSINADO": "sucesso", "EM_NEGOCIACAO": "aviso", "RESCINDIDO": "perigo", "VIGENTE": "sucesso",
}


@register.simple_tag
def selo(valor, rotulo=None):
    tom = TONS_STATUS.get(str(valor), "neutro")
    return format_html('<span class="selo selo-{}">{}</span>', tom, rotulo or valor)


NATUREZAS = {
    "ESTIMADO": ("Estimado", "Resultado preliminar calculado pelo sistema. Não é crédito."),
    "VERIFICADO": ("Verificado", "Confirmado por verificação independente."),
    "EMITIDO": ("Emitido", "Crédito emitido e registrado oficialmente."),
    "COMERCIALIZADO": ("Comercializado", "Venda ou transferência registrada."),
}


@register.simple_tag
def natureza(chave):
    rotulo, dica = NATUREZAS.get(chave, (chave, ""))
    return format_html('<span class="natureza natureza-{}" title="{}">{}</span>', chave.lower(), dica, rotulo)


@register.simple_tag
def demo(obj=None):
    """Selo DEMONSTRAÇÃO quando o objeto (ou o contexto) é demonstrativo."""
    if obj is None or getattr(obj, "demonstrativo", False):
        return mark_safe('<span class="selo-demo" title="Dado fictício para demonstração">Demonstração</span>')
    return ""


@register.simple_tag(takes_context=True)
def ativo(context, nome_url, exato=False):
    from django.urls import NoReverseMatch, reverse

    request = context.get("request")
    if request is None:
        return ""
    try:
        caminho = reverse(nome_url)
    except NoReverseMatch:
        return ""
    if exato:
        return "ativo" if request.path == caminho else ""
    return "ativo" if request.path.startswith(caminho) else ""


@register.inclusion_tag("core/_vazio.html")
def vazio(titulo, texto="", icone_nome="info", link=None, rotulo_link=None):
    return {"titulo": titulo, "texto": texto, "icone_nome": icone_nome, "link": link, "rotulo_link": rotulo_link}
