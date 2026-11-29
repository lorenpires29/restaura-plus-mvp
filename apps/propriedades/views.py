from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import ProtectedError, Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core import indicadores, permissoes
from apps.core.historico import administradores, notificar, registrar
from apps.core.listagem import filtrar, paginar
from apps.core.models import HistoricoAlteracao, Perfil

from .forms import (
    AgricultorForm, AtividadeForm, DiagnosticoForm, PlanoEspecieFormSet, PlanoForm, PropriedadeForm, StatusForm, ZonaForm,
)
from .models import Agricultor, Propriedade

ABAS = [
    ("visao", "Visão geral"),
    ("mapa", "Mapa"),
    ("diagnostico", "Diagnóstico ambiental"),
    ("plano", "Plano de restauração"),
    ("monitoramento", "Monitoramento"),
    ("carbono", "Carbono"),
    ("documentos", "Documentos"),
    ("investimentos", "Investimentos"),
]


def _propriedade(request, pk):
    return permissoes.obter_ou_negar(permissoes.propriedades_visiveis(request.user), pk=pk)


# ---------------------------------------------------------------------------
# Propriedades
# ---------------------------------------------------------------------------

@login_required
def lista(request):
    qs, filtros = filtrar(
        request,
        permissoes.propriedades_visiveis(request.user).order_by("nome"),
        ["nome", "municipio", "agricultor__nome", "codigo_car"],
        {"status": "status", "municipio": "municipio"},
    )
    municipios = (
        permissoes.propriedades_visiveis(request.user).order_by("municipio").values_list("municipio", flat=True).distinct()
    )
    totais = qs.aggregate(total=Sum("area_total_ha"), rest=Sum("area_restauracao_ha"))
    return render(
        request,
        "propriedades/lista.html",
        {**paginar(request, qs), **filtros, "status_opcoes": Propriedade.Status.choices, "municipios": municipios, "totais": totais},
    )


@login_required
def detalhe(request, pk):
    p = _propriedade(request, pk)
    u = request.user
    aba = request.GET.get("aba", "visao")
    abas = ABAS if not u.e_investidor else [a for a in ABAS if a[0] not in ("documentos",)]
    if aba not in dict(abas):
        aba = "visao"
    ver_pessoais = permissoes.pode_ver_dados_pessoais(u, p.agricultor)
    ctx = {
        "p": p,
        "aba": aba,
        "abas": abas,
        "ver_pessoais": ver_pessoais,
        "pode_editar": permissoes.pode_editar_propriedade(u, p),
        "pode_campo": permissoes.pode_registrar_campo(u, p),
        "pode_tecnico": permissoes.pode_registrar_tecnico(u, p),
        "status_form": StatusForm(initial={"status": p.status}) if u.e_admin else None,
        "mapa": indicadores.dados_mapa([p], incluir_zonas=True, alertas=list(p.alertas_ativos)),
        "contagens": {
            "monitoramento": p.alertas_ativos.count(),
            "documentos": p.documentos.count(),
            "investimentos": p.aportes.count(),
        },
    }
    if aba == "visao":
        ctx["atividades"] = p.atividades.all()[:8]
        ctx["fotos"] = p.evidencias.all()[:8]
        ctx["projetos"] = p.projetos.all()
        ctx["plantado"] = p.area_plantada_ha
        ctx["atividade_form"] = AtividadeForm() if ctx["pode_campo"] else None
    elif aba == "diagnostico":
        ctx["diagnosticos"] = p.diagnosticos.select_related("responsavel")
    elif aba == "plano":
        ctx["planos"] = p.planos.prefetch_related("especies__especie")
        ctx["plantios"] = p.plantios.select_related("especie")
    elif aba == "monitoramento":
        leituras = list(p.leituras.order_by("data"))
        ctx["leituras"] = list(reversed(leituras))
        ctx["serie_ndvi"] = {
            "rotulos": [l.data.strftime("%d/%m/%y") for l in leituras],
            "ndvi": [float(l.ndvi_medio) for l in leituras],
            "ndvi_rest": [float(l.ndvi_area_restauracao) if l.ndvi_area_restauracao is not None else None for l in leituras],
        }
        ctx["alertas"] = p.alertas.all()[:20]
        ctx["visitas"] = p.visitas.select_related("tecnico")[:10]
        if len(leituras) >= 2:
            ctx["comparacao"] = {"antes": leituras[0], "depois": leituras[-1], "delta": leituras[-1].ndvi_medio - leituras[0].ndvi_medio}
    elif aba == "carbono":
        from apps.carbono.calculo import ultima_estimativa

        ctx["estimativa"] = ultima_estimativa(p)
        ctx["estimativas"] = p.estimativas.select_related("metodologia")
        ctx["inventarios"] = p.inventarios.select_related("responsavel")
        ctx["contratos"] = p.contratos_carbono.select_related("projeto")
        ctx["projetos_carbono"] = p.projetos_carbono.all()
    elif aba == "documentos":
        ctx["documentos"] = permissoes.documentos_visiveis(u, p.documentos.all())
    elif aba == "investimentos":
        aportes = p.aportes.select_related("instituicao", "projeto")
        if u.e_investidor:
            aportes = aportes.filter(instituicao=u.instituicao_id)
        ctx["aportes"] = aportes
        ctx["desembolsos"] = p.desembolsos.select_related("projeto")
        ctx["projetos"] = p.projetos.all()
        ctx["total_aportes"] = aportes.aggregate(t=Sum("valor"))["t"] or 0
        ctx["total_desembolsos"] = p.desembolsos.aggregate(t=Sum("valor"))["t"] or 0
    if ver_pessoais and u.e_admin and aba == "visao":
        registrar(p.agricultor, HistoricoAlteracao.Acao.ACESSO, "Visualização de CPF/CNPJ e contato", usuario=u)
    return render(request, "propriedades/detalhe.html", ctx)


@login_required
def form(request, pk=None):
    u = request.user
    if pk:
        p = _propriedade(request, pk)
        permissoes.exigir(permissoes.pode_editar_propriedade(u, p))
    else:
        permissoes.exigir(u.e_admin, "Somente administradores cadastram propriedades.")
        p = None
    f = PropriedadeForm(request.POST or None, instance=p, usuario=u)
    if request.method == "POST" and f.is_valid():
        salvo = f.save(commit=False)
        if not pk:
            salvo.criado_por = u
        salvo.save()
        f.save_m2m()
        messages.success(request, f"Propriedade “{salvo.nome}” salva.")
        return redirect("propriedades:detalhe", salvo.pk)
    centro = None
    if p and p.latitude:
        centro = [float(p.latitude), float(p.longitude)]
    return render(
        request,
        "propriedades/form.html",
        {"form": f, "p": p, "centro": centro, "voltar": reverse("propriedades:detalhe", args=[p.pk]) if p else reverse("propriedades:lista")},
    )


@login_required
@require_POST
def mudar_status(request, pk):
    permissoes.exigir(request.user.e_admin)
    p = _propriedade(request, pk)
    f = StatusForm(request.POST)
    if not f.is_valid():
        messages.error(request, "Informe o novo status e a justificativa.")
        return redirect("propriedades:detalhe", pk)
    anterior = p.get_status_display()
    p.status = f.cleaned_data["status"]
    p.save(update_fields=["status", "atualizado_em"])
    registrar(p, HistoricoAlteracao.Acao.STATUS, f"{anterior} → {p.get_status_display()}. {f.cleaned_data['justificativa']}")
    destinatarios = list(p.tecnicos.all()) + ([p.agricultor.usuario] if p.agricultor.usuario else [])
    notificar(destinatarios, f"Status de {p.nome}: {p.get_status_display()}", f.cleaned_data["justificativa"], reverse("propriedades:detalhe", args=[p.pk]))
    msg = f"Status alterado para “{p.get_status_display()}”."
    if p.status == Propriedade.Status.APROVADA:
        msg += " Lembrete: aprovação para participar não equivale a aprovação para certificação de carbono."
    messages.success(request, msg)
    return redirect("propriedades:detalhe", pk)


@login_required
@require_POST
def excluir(request, pk):
    permissoes.exigir(request.user.e_admin)
    p = _propriedade(request, pk)
    nome = p.nome
    try:
        p.delete()
    except ProtectedError:
        messages.error(request, "Esta propriedade tem aportes, desembolsos ou contratos vinculados e não pode ser excluída. Use o status Suspensa.")
        return redirect("propriedades:detalhe", pk)
    messages.success(request, f"Propriedade “{nome}” excluída.")
    return redirect("propriedades:lista")


# ---------------------------------------------------------------------------
# Diagnóstico, plano, atividades, zonas
# ---------------------------------------------------------------------------

@login_required
def diagnostico_form(request, pk, diag_pk=None):
    p = _propriedade(request, pk)
    permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, p), "Diagnósticos são registrados por técnicos atribuídos.")
    diag = get_object_or_404(p.diagnosticos, pk=diag_pk) if diag_pk else None
    f = DiagnosticoForm(request.POST or None, instance=diag)
    if request.method == "POST" and f.is_valid():
        d = f.save(commit=False)
        d.propriedade = p
        if not diag:
            d.responsavel = request.user
        d.save()
        messages.success(request, "Diagnóstico ambiental salvo.")
        return redirect(reverse("propriedades:detalhe", args=[pk]) + "?aba=diagnostico")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Diagnóstico ambiental", "sobre": p.nome,
        "voltar": reverse("propriedades:detalhe", args=[pk]) + "?aba=diagnostico",
    })


@login_required
def plano_form(request, pk, plano_pk=None):
    p = _propriedade(request, pk)
    permissoes.exigir(request.user.e_admin or permissoes.pode_registrar_tecnico(request.user, p))
    plano = get_object_or_404(p.planos, pk=plano_pk) if plano_pk else None
    f = PlanoForm(request.POST or None, instance=plano)
    if f.instance.propriedade_id is None:
        f.instance.propriedade = p
    fs = PlanoEspecieFormSet(request.POST or None, instance=plano or f.instance, prefix="esp")
    if request.method == "POST" and f.is_valid() and fs.is_valid():
        with transaction.atomic():
            salvo = f.save()
            fs.instance = salvo
            fs.save()
        messages.success(request, "Plano de restauração salvo.")
        return redirect(reverse("propriedades:detalhe", args=[pk]) + "?aba=plano")
    return render(request, "propriedades/plano_form.html", {
        "form": f, "formset": fs, "p": p, "plano": plano, "voltar": reverse("propriedades:detalhe", args=[pk]) + "?aba=plano",
    })


@login_required
@require_POST
def atividade_nova(request, pk):
    p = _propriedade(request, pk)
    permissoes.exigir(permissoes.pode_registrar_campo(request.user, p))
    f = AtividadeForm(request.POST)
    if f.is_valid():
        a = f.save(commit=False)
        a.propriedade = p
        a.save()
        messages.success(request, "Atividade registrada no histórico.")
        if request.user.e_agricultor:
            notificar(list(p.tecnicos.all()), f"Nova atividade em {p.nome}", a.get_tipo_display(), reverse("propriedades:detalhe", args=[p.pk]))
    else:
        messages.error(request, "Não foi possível registrar: " + "; ".join(e for erros in f.errors.values() for e in erros))
    return redirect("propriedades:detalhe", pk)


@login_required
def zona_nova(request, pk):
    p = _propriedade(request, pk)
    permissoes.exigir(request.user.e_admin or permissoes.pode_registrar_tecnico(request.user, p))
    f = ZonaForm(request.POST or None)
    if request.method == "POST" and f.is_valid():
        z = f.save(commit=False)
        z.propriedade = p
        z.save()
        messages.success(request, f"Zona “{z.get_classe_display()}” adicionada ({z.area_ha} ha).")
        return redirect(reverse("propriedades:detalhe", args=[pk]) + "?aba=mapa")
    return render(request, "propriedades/zona_form.html", {
        "form": f, "p": p, "mapa": indicadores.dados_mapa([p], incluir_zonas=True),
        "voltar": reverse("propriedades:detalhe", args=[pk]) + "?aba=mapa",
    })


# ---------------------------------------------------------------------------
# Agricultores (administrador)
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN)
def agricultores(request):
    qs, filtros = filtrar(
        request,
        Agricultor.objects.select_related("usuario").annotate(area=Sum("propriedades__area_total_ha")).order_by("nome"),
        ["nome", "municipio", "associacao"],
        {"tipo": "tipo_produtor"},
    )
    return render(request, "propriedades/agricultores.html", {
        **paginar(request, qs), **filtros, "tipos": Agricultor._meta.get_field("tipo_produtor").choices,
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def agricultor_form(request, pk=None):
    a = get_object_or_404(Agricultor, pk=pk) if pk else None
    f = AgricultorForm(request.POST or None, instance=a)
    if request.method == "POST" and f.is_valid():
        salvo = f.save()
        messages.success(request, f"Agricultor “{salvo.nome}” salvo.")
        return redirect("propriedades:agricultores")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Editar agricultor" if a else "Novo agricultor", "sobre": "Módulo 01 · Cadastro",
        "voltar": reverse("propriedades:agricultores"),
        "aviso": "CPF/CNPJ, telefone e e-mail são dados pessoais (LGPD): só o administrador e o próprio agricultor os veem. Cada acesso fica registrado no histórico.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def agricultor_excluir(request, pk):
    a = get_object_or_404(Agricultor, pk=pk)
    try:
        a.delete()
        messages.success(request, "Agricultor excluído.")
    except ProtectedError:
        messages.error(request, "Este agricultor tem propriedades ou contratos vinculados e não pode ser excluído.")
    return redirect("propriedades:agricultores")
