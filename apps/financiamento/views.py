from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Count, ProtectedError, Q, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core import indicadores, permissoes
from apps.core.historico import administradores, notificar
from apps.core.listagem import filtrar, paginar
from apps.core.models import Documento, Perfil

from .forms import AporteForm, DesembolsoForm, InstituicaoForm, ItemPlanoFormSet, MarcoForm, ProjetoForm, total_formset
from .models import Aporte, Finalidade, Instituicao, ProjetoRestauracao


def _projeto(request, pk):
    return permissoes.obter_ou_negar(permissoes.projetos_visiveis(request.user), pk=pk)


# ---------------------------------------------------------------------------
# Projetos / oportunidades
# ---------------------------------------------------------------------------

@login_required
def projetos(request):
    base = permissoes.projetos_visiveis(request.user).prefetch_related("propriedades")
    qs, filtros = filtrar(request, base, ["nome", "resumo", "propriedades__municipio"], {"status": "status"})
    qs = qs.distinct()
    resumo = base.aggregate(solicitado=Sum("valor_solicitado"))
    resumo["captado"] = Aporte.objects.filter(projeto__in=base).aggregate(t=Sum("valor"))["t"] or Decimal("0")
    return render(request, "financiamento/projetos.html", {
        **paginar(request, qs, 9), **filtros, "status_opcoes": ProjetoRestauracao.Status.choices, "resumo": resumo,
    })


@login_required
def projeto(request, pk):
    from apps.carbono.calculo import consolidar

    pr = _projeto(request, pk)
    u = request.user
    props = list(pr.propriedades.select_related("agricultor").prefetch_related("leituras", "plantios"))
    aportes = pr.aportes.select_related("instituicao", "propriedade")
    if u.e_investidor:
        meus = aportes.filter(instituicao=u.instituicao_id)
        outros = aportes.exclude(instituicao=u.instituicao_id).aggregate(t=Sum("valor"), n=Count("instituicao", distinct=True))
    else:
        meus, outros = aportes, None
    ndvi = []
    for p in props:
        leituras = sorted(p.leituras.all(), key=lambda l: l.data)
        if len(leituras) >= 2:
            ndvi.append({"p": p, "antes": leituras[0], "depois": leituras[-1], "delta": leituras[-1].ndvi_medio - leituras[0].ndvi_medio})
    plantado = sum((pt.area_ha for p in props for pt in p.plantios.all()), Decimal("0"))
    mudas = sum((pt.quantidade for p in props for pt in p.plantios.all()), 0)
    pode_aportar = (u.e_investidor and pr.publicado and pr.status in ("CAPTANDO", "EM_EXECUCAO")) or u.e_admin
    form_aporte = None
    if pode_aportar:
        form_aporte = AporteForm(usuario=u, projeto=pr, initial={"data": date.today(), "finalidade": Finalidade.GERAL})
    return render(request, "financiamento/projeto.html", {
        "pr": pr, "props": props, "meus_aportes": meus, "outros": outros,
        "desembolsos": pr.desembolsos.select_related("propriedade", "comprovante"),
        "aplicacao": pr.aplicacao_por_finalidade(),
        "marcos": pr.marcos.all(),
        "documentos": permissoes.documentos_visiveis(u, pr.documentos.all()),
        "carbono": consolidar(props),
        "ndvi": ndvi, "plantado": plantado, "mudas": mudas,
        "mapa": indicadores.dados_mapa(props),
        "form_aporte": form_aporte,
        "abrir_aporte": request.GET.get("aportar") == "1" and form_aporte is not None,
        "projetos_carbono": pr.projetos_carbono.all(),
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def projeto_form(request, pk=None):
    pr = get_object_or_404(ProjetoRestauracao, pk=pk) if pk else None
    f = ProjetoForm(request.POST or None, instance=pr)
    fs = ItemPlanoFormSet(request.POST or None, instance=pr or ProjetoRestauracao(), prefix="itens")
    if request.method == "POST" and f.is_valid() and fs.is_valid():
        if f.cleaned_data.get("valor_solicitado") and total_formset(fs) > f.cleaned_data["valor_solicitado"]:
            messages.error(request, "O plano de aplicação soma mais que o valor solicitado.")
        else:
            with transaction.atomic():
                salvo = f.save()
                fs.instance = salvo
                fs.save()
            messages.success(request, f"Projeto “{salvo.nome}” salvo.")
            return redirect("financiamento:projeto", salvo.pk)
    return render(request, "financiamento/projeto_form.html", {
        "form": f, "formset": fs, "pr": pr,
        "voltar": reverse("financiamento:projeto", args=[pr.pk]) if pr else reverse("financiamento:projetos"),
    })


# ---------------------------------------------------------------------------
# Aportes, desembolsos, marcos
# ---------------------------------------------------------------------------

def _notificar_aporte(a):
    destinatarios = list(administradores())
    for p in a.projeto.propriedades.select_related("agricultor__usuario"):
        if p.agricultor.usuario:
            destinatarios.append(p.agricultor.usuario)
    notificar(
        destinatarios,
        f"Novo aporte registrado: {a.instituicao}",
        f"R$ {a.valor:,.2f} para {a.projeto} ({a.get_finalidade_display()})".replace(",", "X").replace(".", ",").replace("X", "."),
        reverse("financiamento:projeto", args=[a.projeto_id]),
    )


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.INVESTIDOR)
def aporte_novo(request, pk):
    pr = _projeto(request, pk)
    u = request.user
    if u.e_investidor:
        permissoes.exigir(pr.publicado, "Este projeto não está aberto para registro de apoio.")
    f = AporteForm(request.POST or None, usuario=u, projeto=pr, initial={"data": date.today(), "finalidade": Finalidade.GERAL})
    if u.e_investidor:
        f.instance.instituicao = u.instituicao
    if request.method == "POST":
        f.instance.projeto = pr
        if f.is_valid():
            a = f.save(commit=False)
            a.projeto = pr
            if u.e_investidor:
                a.instituicao = u.instituicao
            a.criado_por = u
            a.save()
            _notificar_aporte(a)
            messages.success(request, f"Aporte de R$ {a.valor:,.2f} registrado. O painel e a transparência já refletem o novo valor.".replace(",", "X").replace(".", ",").replace("X", "."))
            return redirect("financiamento:projeto", pr.pk)
        messages.error(request, "Não foi possível registrar o aporte. Confira os campos.")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Registrar aporte", "sobre": pr.nome, "voltar": reverse("financiamento:projeto", args=[pr.pk]), "botao": "Registrar aporte",
        "aviso": "A plataforma <strong>registra</strong> apoios acordados por contrato ou termo próprio. Ela não recebe nem movimenta dinheiro, não faz captação pública e não promete retorno financeiro.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def desembolso_novo(request, pk):
    pr = get_object_or_404(ProjetoRestauracao, pk=pk)
    f = DesembolsoForm(request.POST or None, request.FILES or None, projeto=pr, initial={"data": date.today()})
    if request.method == "POST" and f.is_valid():
        with transaction.atomic():
            d = f.save(commit=False)
            d.projeto = pr
            arquivo = f.cleaned_data.get("comprovante_arquivo")
            if arquivo:
                d.comprovante = Documento.objects.create(
                    titulo=f"Comprovante · {d.descricao}", categoria=Documento.Categoria.COMPROVANTE, arquivo=arquivo,
                    projeto_restauracao=pr, data_documento=d.data, criado_por=request.user,
                )
            d.save()
        messages.success(request, "Desembolso registrado na prestação de contas.")
        return redirect("financiamento:projeto", pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Registrar desembolso", "sobre": pr.nome, "voltar": reverse("financiamento:projeto", args=[pk]),
        "aviso": "Desembolso é a aplicação efetiva do recurso. A soma dos desembolsos não pode passar do valor captado.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
def marco_novo(request, pk):
    pr = _projeto(request, pk)
    f = MarcoForm(request.POST or None, initial={"data": date.today()})
    if request.method == "POST" and f.is_valid():
        m = f.save(commit=False)
        m.projeto = pr
        m.save()
        messages.success(request, "Marco de execução registrado.")
        return redirect("financiamento:projeto", pk)
    return render(request, "core/form.html", {"form": f, "titulo": "Registrar marco de execução", "sobre": pr.nome, "voltar": reverse("financiamento:projeto", args=[pk])})


# ---------------------------------------------------------------------------
# Instituições
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN)
def instituicoes(request):
    qs, filtros = filtrar(
        request,
        Instituicao.objects.annotate(total=Sum("aportes__valor"), n=Count("aportes"), projetos_n=Count("aportes__projeto", distinct=True)).order_by("nome"),
        ["nome", "responsavel", "email"],
        {"tipo": "tipo"},
    )
    return render(request, "financiamento/instituicoes.html", {**paginar(request, qs), **filtros, "tipos": Instituicao.Tipo.choices})


@permissoes.perfil_requerido(Perfil.ADMIN)
def instituicao(request, pk):
    i = get_object_or_404(Instituicao, pk=pk)
    aportes = i.aportes.select_related("projeto", "propriedade")
    por_projeto = aportes.values("projeto__pk", "projeto__nome").annotate(t=Sum("valor"), n=Count("id")).order_by("-t")
    return render(request, "financiamento/instituicao.html", {"i": i, "aportes": aportes, "por_projeto": por_projeto, "usuarios": i.usuarios.all()})


@permissoes.perfil_requerido(Perfil.ADMIN)
def instituicao_form(request, pk=None):
    i = get_object_or_404(Instituicao, pk=pk) if pk else None
    f = InstituicaoForm(request.POST or None, instance=i)
    if request.method == "POST" and f.is_valid():
        salvo = f.save()
        messages.success(request, f"Instituição “{salvo}” salva.")
        return redirect("financiamento:instituicao", salvo.pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Editar instituição" if i else "Nova instituição", "sobre": "Módulo 04 · Financiadores",
        "voltar": reverse("financiamento:instituicoes"),
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def instituicao_excluir(request, pk):
    i = get_object_or_404(Instituicao, pk=pk)
    try:
        i.delete()
        messages.success(request, "Instituição excluída.")
    except ProtectedError:
        messages.error(request, "A instituição tem aportes registrados e não pode ser excluída (rastreabilidade).")
        return redirect("financiamento:instituicao", pk)
    return redirect("financiamento:instituicoes")


# ---------------------------------------------------------------------------
# Transparência financeira
# ---------------------------------------------------------------------------

@login_required
def transparencia(request):
    u = request.user
    aportes_base = permissoes.aportes_visiveis(u)
    qs, filtros = filtrar(
        request, aportes_base, ["instituicao__nome", "projeto__nome", "observacao", "referencia_contrato"],
        {"projeto": "projeto_id", "finalidade": "finalidade", "instituicao": "instituicao_id"},
    )
    projetos_ids = aportes_base.values_list("projeto_id", flat=True).distinct()
    if u.e_admin:
        projetos_ids = permissoes.projetos_visiveis(u).values_list("pk", flat=True)
    projetos_qs = ProjetoRestauracao.objects.filter(pk__in=projetos_ids)
    linhas = []
    for pr in projetos_qs:
        meu = aportes_base.filter(projeto=pr).aggregate(t=Sum("valor"))["t"] or Decimal("0")
        linhas.append({
            "pr": pr, "meu": meu, "captado": pr.valor_captado, "aplicado": pr.valor_desembolsado,
            "saldo": pr.saldo_a_aplicar, "aplicacao": pr.aplicacao_por_finalidade(),
            "participacao": float(meu / pr.valor_captado * 100) if pr.valor_captado else 0,
        })
    totais = aportes_base.aggregate(t=Sum("valor"), n=Count("id"))
    return render(request, "financiamento/transparencia.html", {
        **paginar(request, qs.order_by("-data")), **filtros, "linhas": linhas, "totais": totais,
        "finalidades": Finalidade.choices, "projetos_opcoes": projetos_qs,
        "instituicoes": Instituicao.objects.all() if u.e_admin else [],
    })
