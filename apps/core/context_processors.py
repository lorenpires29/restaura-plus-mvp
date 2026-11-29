from django.conf import settings


def plataforma(request):
    contexto = {
        "MODO_DEMONSTRACAO": settings.MODO_DEMONSTRACAO,
        "NOME_PLATAFORMA": "Restaura+",
    }
    usuario = getattr(request, "user", None)
    if usuario is not None and usuario.is_authenticated:
        nao_lidas = usuario.notificacoes.filter(lida=False)
        contexto["notificacoes_nao_lidas"] = nao_lidas.count()
        contexto["notificacoes_recentes"] = usuario.notificacoes.all()[:6]
    return contexto
