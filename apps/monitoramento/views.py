from datetime import date, timedelta

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.core import indicadores, permissoes
from apps.core.historico import administradores, notificar
from apps.core.listagem import filtrar, paginar
from apps.core.models import Perfil

from .forms import AlertaForm, ConsultaSateliteForm, EvidenciaForm, ImportarINPEForm, TratamentoForm, VisitaForm
from .models import Alerta, FonteDado, LeituraVegetacao, TratamentoAlerta, VisitaTecnica
from .services import inpe, sentinel

SEM_INVESTIDOR = (Perfil.ADMIN, Perfil.AGRICULTOR, Perfil.TECNICO)


def _props(request):
    return permissoes.propriedades_visiveis(request.user)


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def mapa(request):
    props = list(_props(request).prefetch_related("leituras", "alertas"))
    alertas = list(Alerta.objects.filter(propriedade__in=props, status__in=["NOVO", "EM_ACOMPANHAMENTO"]))
    colorir = request.GET.get("cor", "status")
    linhas = []
    for p in props:
        leituras = sorted(p.leituras.all(), key=lambda l: l.data)
        ultima = leituras[-1] if leituras else None
        anterior = leituras[-2] if len(leituras) > 1 else None
        linhas.append({
            "p": p, "ultima": ultima,
            "variacao": (ultima.ndvi_medio - anterior.ndvi_medio) if ultima and anterior else None,
            "alertas": sum(1 for a in alertas if a.propriedade_id == p.pk),
        })
    return render(request, "monitoramento/mapa.html", {
        "linhas": linhas,
        "mapa": indicadores.dados_mapa(props, incluir_zonas=True, alertas=alertas),
        "colorir": colorir,
        "sentinel": sentinel.sentinel2.situacao(),
        "inpe": inpe.focos_inpe.situacao(),
        "form_inpe": ImportarINPEForm() if request.user.e_admin else None,
        "total_ha": sum(p.area_total_ha for p in props),
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def importar_inpe(request):
    f = ImportarINPEForm(request.POST)
    if not f.is_valid():
        messages.error(request, "Informe uma data válida.")
        return redirect("monitoramento:mapa")
    try:
        url, total, criados = inpe.focos_inpe.importar(f.cleaned_data["dia"], list(_props(request)), usuario=request.user)
    except inpe.IntegracaoNaoConfigurada as exc:
        messages.error(request, f"{exc} Veja a página Integrações e dados.")
    except inpe.ErroIntegracao as exc:
        messages.error(request, str(exc))
    else:
        messages.success(request, f"{total} focos lidos do INPE; {len(criados)} alerta(s) novo(s) perto das propriedades.")
        for a in criados:
            _notificar_alerta(a)
    return redirect("monitoramento:mapa")


# ---------------------------------------------------------------------------
# Alertas
# ---------------------------------------------------------------------------

def _notificar_alerta(a):
    destinatarios = list(administradores()) + list(a.propriedade.tecnicos.all())
    if a.propriedade.agricultor.usuario:
        destinatarios.append(a.propriedade.agricultor.usuario)
    notificar(destinatarios, f"Alerta: {a.titulo}", f"{a.propriedade} · {a.get_tipo_display()}", reverse("monitoramento:alerta", args=[a.pk]))


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def alertas(request):
    base = Alerta.objects.filter(propriedade__in=_props(request)).select_related("propriedade")
    qs, filtros = filtrar(
        request, base, ["titulo", "descricao", "propriedade__nome"],
        {"tipo": "tipo", "status": "status", "prioridade": "prioridade", "fonte": "fonte", "propriedade": "propriedade_id"},
    )
    resumo = {s: base.filter(status=s).count() for s in ("NOVO", "EM_ACOMPANHAMENTO", "RESOLVIDO")}
    return render(request, "monitoramento/alertas.html", {
        **paginar(request, qs), **filtros, "resumo": resumo,
        "tipos": Alerta.Tipo.choices, "status_opcoes": Alerta.Status.choices, "prioridades": Alerta.Prioridade.choices,
        "fontes": FonteDado.choices, "propriedades": _props(request),
    })


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def alerta(request, pk):
    a = permissoes.obter_ou_negar(Alerta.objects.filter(propriedade__in=_props(request)).select_related("propriedade"), pk=pk)
    pode_tratar = permissoes.pode_registrar_tecnico(request.user, a.propriedade)
    return render(request, "monitoramento/alerta.html", {
        "a": a,
        "tratamentos": a.tratamentos.select_related("usuario"),
        "form": TratamentoForm(initial={"status": a.status}) if pode_tratar else None,
        "mapa": indicadores.dados_mapa([a.propriedade], incluir_zonas=False, alertas=[a]),
        "visitas": a.visitas.select_related("tecnico"),
        "evidencias": a.evidencias.all(),
    })


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
@require_POST
def alerta_tratar(request, pk):
    a = permissoes.obter_ou_negar(Alerta.objects.filter(propriedade__in=_props(request)), pk=pk)
    permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, a.propriedade), "O tratamento de alertas cabe ao técnico atribuído ou ao administrador.")
    f = TratamentoForm(request.POST)
    if not f.is_valid():
        messages.error(request, "Descreva o que foi verificado ou feito.")
        return redirect("monitoramento:alerta", pk)
    anterior = a.status
    a.status = f.cleaned_data["status"]
    a.responsavel = request.user
    a.save(update_fields=["status", "responsavel", "atualizado_em"])
    TratamentoAlerta.objects.create(alerta=a, usuario=request.user, status_anterior=anterior, status_novo=a.status, comentario=f.cleaned_data["comentario"])
    if a.propriedade.agricultor.usuario:
        notificar([a.propriedade.agricultor.usuario], f"Alerta atualizado: {a.get_status_display()}", a.titulo, reverse("monitoramento:alerta", args=[a.pk]))
    messages.success(request, f"Tratamento registrado. Status: {a.get_status_display()}.")
    return redirect("monitoramento:alerta", pk)


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def alerta_novo(request):
    inicial = {"data": timezone.localtime().strftime("%Y-%m-%dT%H:%M")}
    if request.GET.get("propriedade"):
        inicial["propriedade"] = request.GET["propriedade"]
    f = AlertaForm(request.POST or None, usuario=request.user, initial=inicial)
    if request.method == "POST" and f.is_valid():
        a = f.save(commit=False)
        permissoes.exigir(permissoes.pode_registrar_campo(request.user, a.propriedade))
        if request.user.e_agricultor:
            a.fonte = FonteDado.AGRICULTOR
        if a.latitude is None and a.propriedade.latitude is not None:
            a.latitude, a.longitude = a.propriedade.latitude, a.propriedade.longitude
        a.save()
        _notificar_alerta(a)
        messages.success(request, "Ocorrência registrada e equipe notificada.")
        return redirect("monitoramento:alerta", a.pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Registrar ocorrência ambiental", "sobre": "Módulo 02 · Monitoramento",
        "voltar": reverse("monitoramento:alertas"),
        "aviso": "Use para relatos de campo e vistorias. Focos de calor de satélite entram pela importação do INPE e são sempre tratados como <strong>possíveis</strong> focos, não incêndios confirmados.",
    })


# ---------------------------------------------------------------------------
# Visitas técnicas e evidências
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def visitas(request):
    qs, filtros = filtrar(
        request,
        VisitaTecnica.objects.filter(propriedade__in=_props(request)).select_related("propriedade", "tecnico", "alerta"),
        ["observacoes", "propriedade__nome", "recomendacoes"],
        {"objetivo": "objetivo", "propriedade": "propriedade_id"},
    )
    return render(request, "monitoramento/visitas.html", {
        **paginar(request, qs), **filtros, "objetivos": VisitaTecnica.Objetivo.choices, "propriedades": _props(request),
    })


@permissoes.perfil_requerido(Perfil.ADMIN, Perfil.TECNICO)
def visita_nova(request):
    inicial = {"data": date.today()}
    for chave in ("propriedade", "alerta"):
        if request.GET.get(chave):
            inicial[chave] = request.GET[chave]
    if request.GET.get("alerta"):
        inicial["objetivo"] = VisitaTecnica.Objetivo.OCORRENCIA
    f = VisitaForm(request.POST or None, usuario=request.user, initial=inicial)
    if request.method == "POST" and f.is_valid():
        v = f.save(commit=False)
        permissoes.exigir(permissoes.pode_registrar_tecnico(request.user, v.propriedade))
        v.tecnico = request.user
        v.save()
        if v.alerta and v.alerta.status == Alerta.Status.NOVO:
            TratamentoAlerta.objects.create(alerta=v.alerta, usuario=request.user, status_anterior=v.alerta.status, status_novo=Alerta.Status.EM_ACOMPANHAMENTO, comentario=f"Vistoria realizada em {v.data:%d/%m/%Y}.")
            v.alerta.status = Alerta.Status.EM_ACOMPANHAMENTO
            v.alerta.save(update_fields=["status", "atualizado_em"])
        messages.success(request, "Visita técnica registrada. Anexe fotos na aba Visão geral da propriedade.")
        return redirect(reverse("propriedades:detalhe", args=[v.propriedade_id]) + "?aba=monitoramento")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Registrar visita técnica", "sobre": "Módulo 02 · Monitoramento", "voltar": reverse("monitoramento:visitas"),
    })


@login_required
def evidencia_nova(request, pk):
    p = permissoes.obter_ou_negar(_props(request), pk=pk)
    permissoes.exigir(permissoes.pode_registrar_campo(request.user, p))
    f = EvidenciaForm(request.POST or None, request.FILES or None, propriedade=p, initial={"data": date.today()})
    if request.method == "POST" and f.is_valid():
        e = f.save(commit=False)
        e.propriedade = p
        e.save()
        messages.success(request, "Imagem enviada.")
        return redirect("propriedades:detalhe", pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Enviar foto ou evidência", "sobre": p.nome, "voltar": reverse("propriedades:detalhe", args=[pk]), "botao": "Enviar",
    })


# ---------------------------------------------------------------------------
# Sentinel-2: consulta e comparação de períodos
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def consulta_satelite(request, pk):
    p = permissoes.obter_ou_negar(_props(request), pk=pk)
    servico = sentinel.sentinel2
    f = ConsultaSateliteForm(request.POST or None)
    resultado = None
    if request.method == "POST":
        permissoes.exigir(request.user.e_admin or permissoes.pode_registrar_tecnico(request.user, p))
        if not p.geometria:
            messages.error(request, "A propriedade não tem polígono. Delimite a área antes de consultar o satélite.")
        elif f.is_valid():
            try:
                resultado = servico.estatisticas_ndvi(p.geometria, f.cleaned_data["inicio"], f.cleaned_data["fim"])
            except sentinel.IntegracaoNaoConfigurada as exc:
                messages.error(request, str(exc))
            except sentinel.ErroIntegracao as exc:
                messages.error(request, str(exc))
            else:
                novos = 0
                for r in resultado:
                    _, criado = LeituraVegetacao.objects.get_or_create(
                        propriedade=p, data=date.fromisoformat(r["inicio"]), fonte=FonteDado.SENTINEL2,
                        defaults={
                            "ndvi_medio": round(r["ndvi_medio"], 3),
                            "identificador_cena": f"CDSE Statistical API · sentinel-2-l2a · {r['inicio']}/{r['fim']}",
                            "observacao": f"{r.get('amostras') or '?'} pixels válidos; {r.get('sem_dado') or 0} sem dado/nuvem",
                            "demonstrativo": False,
                            "criado_por": request.user,
                        },
                    )
                    novos += int(criado)
                messages.success(request, f"Consulta concluída: {len(resultado)} intervalo(s) com dado; {novos} leitura(s) nova(s) salvas.")
    return render(request, "monitoramento/consulta_satelite.html", {"p": p, "form": f, "situacao": servico.situacao(), "configurado": servico.configurado, "resultado": resultado})


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def comparar(request, pk):
    p = permissoes.obter_ou_negar(_props(request), pk=pk)
    leituras = list(p.leituras.order_by("data"))
    def achar(chave, padrao):
        valor = request.GET.get(chave)
        for l in leituras:
            if str(l.pk) == valor:
                return l
        return padrao
    antes = achar("a", leituras[0] if leituras else None)
    depois = achar("b", leituras[-1] if leituras else None)
    delta = (depois.ndvi_medio - antes.ndvi_medio) if antes and depois else None
    imagens = p.evidencias.filter(tipo="IMAGEM_SATELITE").order_by("data")
    return render(request, "monitoramento/comparar.html", {
        "p": p, "leituras": leituras, "antes": antes, "depois": depois, "delta": delta, "imagens": imagens,
        "configurado": sentinel.sentinel2.configurado,
    })


@permissoes.perfil_requerido(*SEM_INVESTIDOR)
def imagem_satelite(request, pk):
    """PNG do Sentinel-2 para a propriedade (só com integração configurada)."""
    p = permissoes.obter_ou_negar(_props(request), pk=pk)
    if not sentinel.sentinel2.configurado or not p.geometria:
        return HttpResponse("Integração não configurada.", status=404, content_type="text/plain; charset=utf-8")
    try:
        fim = date.fromisoformat(request.GET.get("data", date.today().isoformat()))
    except ValueError:
        fim = date.today()
    try:
        png = sentinel.sentinel2.imagem(p.geometria, fim - timedelta(days=20), fim, tipo=request.GET.get("tipo", "cor"))
    except (sentinel.ErroIntegracao, sentinel.IntegracaoNaoConfigurada) as exc:
        return HttpResponse(str(exc), status=502, content_type="text/plain; charset=utf-8")
    return HttpResponse(png, content_type="image/png")
