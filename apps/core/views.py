from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import indicadores, permissoes
from .forms import DocumentoForm, LoginForm, UsuarioForm
from .historico import registrar
from .listagem import filtrar, paginar
from .models import AcessoDemonstrativo, ContatoInteresse, Documento, HistoricoAlteracao, Notificacao, Perfil, Usuario

CONTAS_DEMO = [
    {"usuario": "agricultor", "nome": "José Aparecido Moraes", "perfil": "Produtor rural · Chapada dos Guimarães", "iniciais": "JM"},
]

SENHA_DEMO = "restaura2026"


class Login(auth_views.LoginView):
    template_name = "core/login.html"
    authentication_form = LoginForm
    redirect_authenticated_user = True

    def form_valid(self, form):
        """Conta somente autenticações concluídas na conta demo do agricultor."""
        resposta = super().form_valid(form)
        usuario = form.get_user()
        if usuario.username.casefold() == "agricultor":
            # A conta pública de demonstração deve ser contabilizada mesmo que
            # o modo de demonstração seja desligado para outras funcionalidades.
            AcessoDemonstrativo.objects.create(usuario=usuario)
        return resposta

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["contas_demo"] = CONTAS_DEMO if settings.MODO_DEMONSTRACAO else []
        ctx["senha_demo"] = SENHA_DEMO
        return ctx


class Logout(auth_views.LogoutView):
    next_page = reverse_lazy("core:login")


@login_required
def inicio(request):
    dados = indicadores.calcular(request.user)
    from apps.monitoramento.models import Alerta

    if request.user.e_agricultor:
        minhas = dados["propriedades"]
        documentos = Documento.objects.filter(propriedade__in=minhas)
        alertas_produtor = Alerta.objects.filter(
            propriedade__in=minhas, status__in=["NOVO", "EM_ACOMPANHAMENTO"]
        ).select_related("propriedade")[:4]
        return render(request, "core/painel_produtor.html", {
            **dados,
            "minhas": minhas,
            "propriedade_principal": minhas[0] if minhas else None,
            "documentos_enviados": documentos.count(),
            "documentos_pendentes": documentos.filter(situacao__in=["PENDENTE", "REJEITADO"]).count(),
            "alertas_recentes": alertas_produtor,
        })

    alertas = Alerta.objects.filter(
        propriedade__in=permissoes.propriedades_visiveis(request.user), status__in=["NOVO", "EM_ACOMPANHAMENTO"]
    ).select_related("propriedade")[:6]
    mapa = indicadores.dados_mapa(dados["propriedades"], alertas=list(alertas) if not request.user.e_investidor else None)
    contexto = {
        **dados,
        "alertas_recentes": alertas if not request.user.e_investidor else [],
        "mapa": mapa,
        "projetos": permissoes.projetos_visiveis(request.user).order_by("-status")[:5],
    }
    return render(request, "core/painel.html", contexto)


@login_required
def notificacao(request, pk):
    n = get_object_or_404(Notificacao, pk=pk, usuario=request.user)
    n.lida = True
    n.save(update_fields=["lida"])
    if n.link and url_has_allowed_host_and_scheme(n.link, allowed_hosts={request.get_host()}):
        return redirect(n.link)
    return redirect("core:inicio")


@login_required
@require_POST
def notificacoes_lidas(request):
    request.user.notificacoes.filter(lida=False).update(lida=True)
    messages.success(request, "Notificações marcadas como lidas.")
    destino = request.META.get("HTTP_REFERER", "")
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        return redirect(destino)
    return redirect("core:inicio")



# ---------------------------------------------------------------------------
# Contatos recebidos pela landing page (gestão dentro da plataforma)
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN)
def contatos_interesse(request):
    qs = ContatoInteresse.objects.all()
    termo = request.GET.get("q", "").strip()
    situacao = request.GET.get("situacao", "").strip()
    if termo:
        qs = qs.filter(
            Q(nome__icontains=termo) | Q(email__icontains=termo)
            | Q(telefone__icontains=termo) | Q(organizacao__icontains=termo)
            | Q(mensagem__icontains=termo)
        )
    if situacao in dict(ContatoInteresse.Situacao.choices):
        qs = qs.filter(situacao=situacao)
    return render(request, "core/contatos_interesse.html", {
        **paginar(request, qs, 20),
        "q": termo,
        "situacao_atual": situacao,
        "situacoes": ContatoInteresse.Situacao.choices,
        "total_novos": ContatoInteresse.objects.filter(situacao=ContatoInteresse.Situacao.NOVO).count(),
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def contato_interesse_situacao(request, pk):
    contato = get_object_or_404(ContatoInteresse, pk=pk)
    situacao = request.POST.get("situacao")
    if situacao not in dict(ContatoInteresse.Situacao.choices):
        messages.error(request, "Situação inválida.")
    else:
        contato.situacao = situacao
        contato.save(update_fields=["situacao"])
        messages.success(request, f"Contato de {contato.nome} atualizado.")
    return redirect("core:contatos_interesse")


# ---------------------------------------------------------------------------
# Usuários (administrador)
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN)
def usuarios(request):
    qs, filtros = filtrar(
        request,
        Usuario.objects.select_related("instituicao").order_by("perfil", "first_name"),
        ["first_name", "last_name", "username", "email"],
        {"perfil": "perfil"},
    )
    return render(request, "core/usuarios.html", {**paginar(request, qs), **filtros, "perfis": Perfil.choices})


@permissoes.perfil_requerido(Perfil.ADMIN)
def usuario_form(request, pk=None):
    usuario = get_object_or_404(Usuario, pk=pk) if pk else None
    form = UsuarioForm(request.POST or None, instance=usuario)
    if request.method == "POST" and form.is_valid():
        salvo = form.save()
        messages.success(request, f"Usuário {salvo} salvo.")
        return redirect("core:usuarios")
    return render(
        request,
        "core/form.html",
        {
            "form": form,
            "titulo": "Editar usuário" if usuario else "Novo usuário",
            "sobre": "Gestão de acessos",
            "subtitulo": "Cada perfil enxerga só os dados permitidos. Para vincular um agricultor ao usuário, edite o cadastro do agricultor.",
            "voltar": reverse_lazy("core:usuarios"),
        },
    )


@permissoes.perfil_requerido(Perfil.ADMIN)
def historico(request):
    qs, filtros = filtrar(
        request,
        HistoricoAlteracao.objects.select_related("usuario"),
        ["objeto_repr", "modelo", "detalhes", "usuario__first_name"],
        {"acao": "acao"},
    )
    return render(request, "core/historico.html", {**paginar(request, qs, 20), **filtros, "acoes": HistoricoAlteracao.Acao.choices})


@login_required
def integracoes(request):
    from apps.monitoramento.services.inpe import focos_inpe
    from apps.monitoramento.services.sentinel import sentinel2

    integracoes_lista = [
        {
            "nome": sentinel2.nome, "uso": "Índice de vegetação (NDVI) e imagens por período, por polígono.",
            "credencial": "Sim (OAuth client do Copernicus Data Space)", **sentinel2.situacao(),
            "codigo": "apps/monitoramento/services/sentinel.py",
        },
        {
            "nome": focos_inpe.nome, "uso": "Focos de calor diários cruzados com os polígonos das propriedades.",
            "credencial": "Não (dado público)", **focos_inpe.situacao(),
            "codigo": "apps/monitoramento/services/inpe.py",
        },
        {
            "nome": "Mapas de base (Esri World Imagery e OpenStreetMap)", "uso": "Fundo dos mapas. Imagem sem data controlada: não é usada para medir nada.",
            "credencial": "Não", "estado": "ativo", "texto": "Em uso. Precisa de internet para carregar os blocos do mapa.",
            "codigo": "static/js/mapas.js",
        },
        {
            "nome": "Armazenamento de documentos em nuvem (S3 compatível)", "uso": "Documentos, fotos e evidências.",
            "credencial": "Sim (chaves do provedor)",
            "estado": "configurado" if settings.STORAGE_BACKEND == "s3" else "pendente",
            "texto": "Hoje em disco local (media/). Defina STORAGE_BACKEND=s3 e instale django-storages para usar nuvem.",
            "codigo": "config/settings.py",
        },
        {
            "nome": "Registros de carbono (Verra Registry, registro Plan Vivo)", "uso": "Conferência de emissões e transferências.",
            "credencial": "—", "estado": "manual",
            "texto": "Sem integração automática. A emissão é registrada à mão, com o extrato do registro anexado como evidência.",
            "codigo": "apps/mercado/models.py (Emissao)",
        },
    ]
    return render(request, "core/integracoes.html", {"integracoes": integracoes_lista})


# ---------------------------------------------------------------------------
# Documentos (vinculados a propriedade, projeto ou projeto de carbono)
# ---------------------------------------------------------------------------

def _alvo_documento(request, tipo, pk):
    """Resolve o objeto ao qual o documento será vinculado, respeitando o recorte do perfil."""
    u = request.user
    if tipo == "propriedade":
        obj = permissoes.obter_ou_negar(permissoes.propriedades_visiveis(u), pk=pk)
        permissoes.exigir(permissoes.pode_editar_propriedade(u, obj))
        return obj, {"propriedade": obj}, reverse_lazy("propriedades:detalhe", args=[pk]) + "?aba=documentos"
    if tipo == "projeto":
        obj = permissoes.obter_ou_negar(permissoes.projetos_visiveis(u), pk=pk)
        permissoes.exigir(u.e_admin)
        return obj, {"projeto_restauracao": obj}, reverse_lazy("financiamento:projeto", args=[pk])
    if tipo == "carbono":
        obj = permissoes.obter_ou_negar(permissoes.projetos_carbono_visiveis(u), pk=pk)
        permissoes.exigir(u.e_admin)
        return obj, {"projeto_carbono": obj}, reverse_lazy("mercado:projeto", args=[pk]) + "?aba=documentos"
    raise permissoes.PermissionDenied


@login_required
def documento_novo(request, tipo, pk):
    obj, vinculo, voltar = _alvo_documento(request, tipo, pk)
    form = DocumentoForm(request.POST or None, request.FILES or None, usuario=request.user)
    if request.method == "POST" and form.is_valid():
        doc = form.save(commit=False)
        for k, v in vinculo.items():
            setattr(doc, k, v)
        doc.criado_por = request.user
        doc.save()
        messages.success(request, f"Documento “{doc.titulo}” enviado.")
        return redirect(voltar)
    return render(
        request,
        "core/form.html",
        {
            "form": form, "titulo": "Enviar documento", "sobre": str(obj), "voltar": voltar, "botao": "Enviar",
            "subtitulo": f"Formatos aceitos: {', '.join(settings.EXTENSOES_DOCUMENTO)} · até {settings.TAMANHO_MAXIMO_UPLOAD_MB} MB.",
        },
    )


@login_required
def documento_baixar(request, pk):
    from django.http import FileResponse, Http404

    doc = get_object_or_404(Documento, pk=pk)
    u = request.user
    permitido = False
    if doc.propriedade_id:
        permitido = permissoes.propriedades_visiveis(u).filter(pk=doc.propriedade_id).exists()
    elif doc.projeto_restauracao_id:
        permitido = permissoes.projetos_visiveis(u).filter(pk=doc.projeto_restauracao_id).exists()
    elif doc.projeto_carbono_id:
        permitido = permissoes.projetos_carbono_visiveis(u).filter(pk=doc.projeto_carbono_id).exists()
    else:
        permitido = u.e_admin
    if doc.confidencial and u.e_investidor:
        permitido = False
    if not permitido:
        raise Http404
    if not doc.arquivo:
        messages.error(request, "Este registro não tem arquivo anexado.")
        return redirect(request.META.get("HTTP_REFERER") or "core:inicio")
    if doc.confidencial:
        registrar(doc, HistoricoAlteracao.Acao.ACESSO, "Download de documento confidencial", usuario=u)
    try:
        return FileResponse(doc.arquivo.open("rb"), as_attachment=True, filename=doc.arquivo.name.rsplit("/", 1)[-1])
    except FileNotFoundError as exc:
        raise Http404("Arquivo não encontrado no armazenamento.") from exc


@login_required
@require_POST
def documento_situacao(request, pk):
    permissoes.exigir(request.user.e_admin)
    doc = get_object_or_404(Documento, pk=pk)
    nova = request.POST.get("situacao")
    if nova in Documento.Situacao.values:
        doc.situacao = nova
        doc.save(update_fields=["situacao", "atualizado_em"])
        registrar(doc, HistoricoAlteracao.Acao.STATUS, f"Situação: {doc.get_situacao_display()}")
        messages.success(request, f"Documento marcado como “{doc.get_situacao_display()}”.")
    destino = request.META.get("HTTP_REFERER", "")
    if destino and url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        return redirect(destino)
    return redirect("core:inicio")


def erro_403(request, exception=None):
    return render(request, "core/erro.html", {"codigo": 403, "titulo": "Acesso não permitido", "texto": str(exception) or "Seu perfil não tem acesso a esta área."}, status=403)


def erro_404(request, exception=None):
    return render(request, "core/erro.html", {"codigo": 404, "titulo": "Página não encontrada", "texto": "O endereço não existe ou você não tem acesso a este registro."}, status=404)


def erro_500(request):
    return render(request, "core/erro.html", {"codigo": 500, "titulo": "Erro inesperado", "texto": "Algo deu errado. A equipe técnica foi avisada pelos registros do servidor."}, status=500)
