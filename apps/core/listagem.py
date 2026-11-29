"""Pesquisa, filtros e paginação reutilizáveis nas listagens."""
from django.core.paginator import Paginator
from django.db.models import Q

POR_PAGINA = 10


def filtrar(request, qs, campos_busca=(), filtros=None):
    """Aplica ?q= nos campos de busca e filtros exatos (?status=...).

    filtros: dict {parametro_get: campo_orm}
    Retorna (queryset, contexto_de_filtros).
    """
    termo = (request.GET.get("q") or "").strip()
    if termo and campos_busca:
        condicao = Q()
        for campo in campos_busca:
            condicao |= Q(**{f"{campo}__icontains": termo})
        qs = qs.filter(condicao)
    ativos = {}
    for parametro, campo in (filtros or {}).items():
        valor = (request.GET.get(parametro) or "").strip()
        if valor:
            qs = qs.filter(**{campo: valor})
            ativos[parametro] = valor
    return qs, {"q": termo, "filtros_ativos": ativos}


def paginar(request, qs, por_pagina=POR_PAGINA):
    paginador = Paginator(qs, por_pagina)
    pagina = paginador.get_page(request.GET.get("pagina"))
    parametros = request.GET.copy()
    parametros.pop("pagina", None)
    return {
        "pagina": pagina,
        "objetos": pagina.object_list,
        "total": paginador.count,
        "query_sem_pagina": parametros.urlencode(),
    }
