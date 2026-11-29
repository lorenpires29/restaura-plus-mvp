from datetime import date
from decimal import Decimal

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Sum
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core import permissoes
from apps.core.listagem import filtrar, paginar
from apps.core.models import Perfil
from apps.propriedades.forms import EspecieForm
from apps.propriedades.models import Especie

from . import calculo
from .forms import InventarioForm, MedicaoForm, PlantioForm
from .models import EstimativaCarbono, Inventario, MedicaoArvore, Metodologia, Plantio

CAMPO = (Perfil.ADMIN, Perfil.AGRICULTOR, Perfil.TECNICO)


@login_required
def painel(request):
    from apps.mercado.models import Transacao

    u = request.user
    props = list(permissoes.propriedades_visiveis(u).prefetch_related("leituras"))
    plantios = Plantio.objects.filter(propriedade__in=props)
    consolidado = calculo.consolidar(props)
    pcs = list(permissoes.projetos_carbono_visiveis(u))
    por_propriedade = []
    for p in props:
        e = calculo.ultima_estimativa(p)
        por_propriedade.append({
            "p": p, "e": e,
            "plantado": plantios.filter(propriedade=p).aggregate(t=Sum("area_ha"))["t"] or Decimal("0"),
            "mudas": plantios.filter(propriedade=p).aggregate(t=Sum("quantidade"))["t"] or 0,
        })
    por_projeto = []
    for pr in permissoes.projetos_visiveis(u).prefetch_related("propriedades"):
        props_pr = [p for p in pr.propriedades.all() if p in props]
        c = calculo.consolidar(props_pr)
        por_projeto.append({"pr": pr, "n": len(props_pr), **c})
    # histórico de crescimento: média de DAP e altura por inventário
    crescimento = list(
        MedicaoArvore.objects.filter(inventario__propriedade__in=props, viva=True)
        .values("inventario__data", "inventario__propriedade__nome")
        .annotate(dap=Avg("dap_cm"), altura=Avg("altura_m"), n=Count("id"))
        .order_by("inventario__data")
    )
    serie = {}
    for c in crescimento:
        serie.setdefault(c["inventario__propriedade__nome"], []).append(
            {"x": c["inventario__data"].strftime("%d/%m/%Y"), "dap": float(c["dap"]), "altura": float(c["altura"])}
        )
    indicadores = {
        "ha_restauracao": plantios.aggregate(t=Sum("area_ha"))["t"] or Decimal("0"),
        "mudas": plantios.aggregate(t=Sum("quantidade"))["t"] or 0,
        "ha_monitorados": sum((p.area_total_ha for p in props if p.leituras.exists()), Decimal("0")),
        "estoque": consolidado["estoque_tco2e"],
        "remocao": consolidado["remocao_tco2e"],
        "verificado": sum((p.verificado_tco2e for p in pcs), Decimal("0")),
        "emitidos": sum(p.emitidos for p in pcs),
        "comercializados": Transacao.objects.filter(emissao__projeto__in=pcs).aggregate(t=Sum("quantidade"))["t"] or 0,
    }
    return render(request, "carbono/painel.html", {
        "ind": indicadores, "por_propriedade": por_propriedade, "por_projeto": por_projeto,
        "serie_crescimento": serie, "metodologia": Metodologia.objects.filter(ativa=True).first(),
    })


# ---------------------------------------------------------------------------
# Plantios
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(*CAMPO)
def plantios(request):
    qs, filtros = filtrar(
        request,
        Plantio.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user)).select_related("propriedade", "especie"),
        ["especie__nome_popular", "especie__nome_cientifico", "propriedade__nome", "responsavel"],
        {"propriedade": "propriedade_id", "especie": "especie_id"},
    )
    totais = qs.aggregate(mudas=Sum("quantidade"), area=Sum("area_ha"))
    return render(request, "carbono/plantios.html", {
        **paginar(request, qs), **filtros, "totais": totais,
        "propriedades": permissoes.propriedades_visiveis(request.user), "especies": Especie.objects.all(),
    })


@permissoes.perfil_requerido(*CAMPO)
def plantio_novo(request):
    inicial = {"data": date.today()}
    if request.GET.get("propriedade"):
        inicial["propriedade"] = request.GET["propriedade"]
    f = PlantioForm(request.POST or None, usuario=request.user, initial=inicial)
    if request.method == "POST" and f.is_valid():
        pt = f.save(commit=False)
        permissoes.exigir(permissoes.pode_registrar_campo(request.user, pt.propriedade))
        pt.save()
        messages.success(request, f"Plantio de {pt.quantidade} mudas de {pt.especie.nome_popular} registrado.")
        return redirect(reverse("propriedades:detalhe", args=[pt.propriedade_id]) + "?aba=plano")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Registrar plantio", "sobre": "Módulo 03 · Restauração", "voltar": reverse("carbono:plantios"),
    })


@permissoes.perfil_requerido(*CAMPO)
@require_POST
def plantio_excluir(request, pk):
    pt = get_object_or_404(Plantio.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user)), pk=pk)
    permissoes.exigir(request.user.e_admin or permissoes.pode_registrar_tecnico(request.user, pt.propriedade))
    pt.delete()
    messages.success(request, "Plantio excluído.")
    return redirect("carbono:plantios")


# ---------------------------------------------------------------------------
# Inventários e medições
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(*CAMPO)
def inventarios(request):
    qs, filtros = filtrar(
        request,
        Inventario.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user))
        .select_related("propriedade", "responsavel", "metodologia").annotate(n=Count("medicoes")).order_by("-data"),
        ["propriedade__nome", "observacoes"],
        {"propriedade": "propriedade_id"},
    )
    return render(request, "carbono/inventarios.html", {**paginar(request, qs), **filtros, "propriedades": permissoes.propriedades_visiveis(request.user)})


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
def inventario_novo(request):
    inicial = {"data": date.today(), "metodologia": Metodologia.objects.filter(ativa=True).first()}
    if request.GET.get("propriedade"):
        inicial["propriedade"] = request.GET["propriedade"]
    f = InventarioForm(request.POST or None, usuario=request.user, initial=inicial)
    if request.method == "POST" and f.is_valid():
        inv = f.save(commit=False)
        permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, inv.propriedade))
        inv.responsavel = request.user
        inv.save()
        messages.success(request, "Inventário criado. Agora registre as medições das árvores.")
        return redirect("carbono:inventario", inv.pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Novo inventário de campo", "sobre": "Módulo 03 · Mensuração", "voltar": reverse("carbono:inventarios"),
        "aviso": "Informe a área somada das parcelas medidas (amostrada) e a área de restauração que elas representam. A estimativa extrapola a biomassa da amostra para a área representada.",
    })


@permissoes.perfil_requerido(*CAMPO)
def inventario(request, pk):
    inv = get_object_or_404(
        Inventario.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user)).select_related("propriedade", "metodologia"), pk=pk
    )
    pode = permissoes.pode_registrar_tecnico(request.user, inv.propriedade)
    f = MedicaoForm(request.POST or None)
    if request.method == "POST":
        permissoes.exigir(pode, "Medições são registradas pelo técnico atribuído.")
        if f.is_valid():
            m = f.save(commit=False)
            m.inventario = inv
            m.save()
            messages.success(request, f"Medição registrada ({m.especie.nome_popular}, DAP {m.dap_cm} cm). Recalcule a estimativa quando terminar.")
            return redirect("carbono:inventario", pk)
        messages.error(request, "Confira os campos da medição.")
    medicoes = inv.medicoes.select_related("especie")
    por_especie = medicoes.values("especie__nome_popular", "especie__densidade_madeira").annotate(n=Count("id"), dap=Avg("dap_cm"), altura=Avg("altura_m")).order_by("-n")
    return render(request, "carbono/inventario.html", {
        "inv": inv, "medicoes": medicoes, "por_especie": por_especie, "form": f if pode else None, "pode": pode,
        "estimativa": inv.estimativas.first(), "previa": calculo.calcular(inv),
    })


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
@require_POST
def medicao_excluir(request, pk):
    m = get_object_or_404(MedicaoArvore.objects.filter(inventario__propriedade__in=permissoes.propriedades_visiveis(request.user)), pk=pk)
    permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, m.inventario.propriedade))
    inv = m.inventario_id
    m.delete()
    messages.success(request, "Medição removida.")
    return redirect("carbono:inventario", inv)


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
@require_POST
def recalcular(request, pk):
    inv = get_object_or_404(Inventario.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user)), pk=pk)
    permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, inv.propriedade))
    e = calculo.gerar_estimativa(inv, usuario=request.user)
    if e.disponivel:
        messages.success(request, f"Estimativa {e.get_situacao_display().lower()}: {e.estoque_tco2e} tCO₂e (ESTIMADO, não é crédito).")
    else:
        messages.warning(request, "Estimativa indisponível: dados insuficientes. Veja as observações do cálculo.")
    return redirect("carbono:inventario", pk)


# ---------------------------------------------------------------------------
# Espécies e metodologia
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
def especies(request):
    qs, filtros = filtrar(request, Especie.objects.annotate(plantadas=Sum("plantios__quantidade")).order_by("nome_popular"), ["nome_popular", "nome_cientifico", "uso_produtivo"], {"grupo": "grupo"})
    return render(request, "carbono/especies.html", {**paginar(request, qs, 15), **filtros, "grupos": Especie.Grupo.choices})


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
def especie_form(request, pk=None):
    e = get_object_or_404(Especie, pk=pk) if pk else None
    f = EspecieForm(request.POST or None, instance=e)
    if request.method == "POST" and f.is_valid():
        f.save()
        messages.success(request, "Espécie salva.")
        return redirect("carbono:especies")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Editar espécie" if e else "Nova espécie", "sobre": "Catálogo de espécies", "voltar": reverse("carbono:especies"),
        "aviso": "A densidade da madeira entra no cálculo alométrico. Informe a fonte (ex.: Global Wood Density Database). Sem densidade, a espécie fica fora da estimativa e ela vira <strong>parcial</strong>.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def especie_excluir(request, pk):
    e = get_object_or_404(Especie, pk=pk)
    try:
        e.delete()
        messages.success(request, "Espécie excluída.")
    except ProtectedError:
        messages.error(request, "Espécie em uso em planos, plantios ou medições: não pode ser excluída.")
    return redirect("carbono:especies")


@login_required
def metodologias(request):
    return render(request, "carbono/metodologias.html", {"metodologias": Metodologia.objects.all(), "estimativas": EstimativaCarbono.objects.count()})
