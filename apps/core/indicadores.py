"""Indicadores do painel, sempre calculados a partir do banco e recortados pelo perfil."""
from collections import OrderedDict, defaultdict
from datetime import date
from decimal import Decimal

from django.db.models import Count, Sum
from django.db.models.functions import TruncMonth
from django.urls import reverse

from . import permissoes

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]
FINALIDADES_RESTAURACAO = ["MUDAS", "SOLO", "INSUMOS", "SAF", "RECUPERACAO"]


def _rotulo_mes(d):
    return f"{MESES[d.month - 1]}/{str(d.year)[2:]}"


def _serie_mensal(pares, acumulada=True):
    """pares: [(date_mes, valor)] → (rótulos, valores) do primeiro mês até o mês atual."""
    if not pares:
        return [], []
    por_mes = defaultdict(Decimal)
    for d, v in pares:
        por_mes[date(d.year, d.month, 1)] += Decimal(v or 0)
    inicio = min(por_mes)
    hoje = date.today()
    fim = max(max(por_mes), date(hoje.year, hoje.month, 1))
    rotulos, valores, total = [], [], Decimal("0")
    atual = inicio
    while atual <= fim:
        total = total + por_mes.get(atual, 0) if acumulada else por_mes.get(atual, Decimal("0"))
        rotulos.append(_rotulo_mes(atual))
        valores.append(float(total))
        atual = date(atual.year + (atual.month // 12), atual.month % 12 + 1, 1)
    return rotulos, valores


def dados_mapa(propriedades, incluir_zonas=False, alertas=None):
    from apps.propriedades.models import ZonaUsoSolo

    props = []
    for p in propriedades:
        leitura = p.ultima_leitura
        props.append(
            {
                "id": p.pk,
                "nome": p.nome,
                "municipio": f"{p.municipio}/{p.uf}",
                "status": p.status,
                "status_rotulo": p.get_status_display(),
                "area_total": f"{p.area_total_ha:.0f}".replace(".", ","),
                "area_restauracao": f"{p.area_restauracao_ha:.1f}".replace(".", ","),
                "ndvi": float(leitura.ndvi_medio) if leitura else None,
                "ndvi_fonte": "Demonstração" if leitura and leitura.demonstrativo else "",
                "alertas": p.alertas_ativos.count(),
                "geometria": p.geometria,
                "lat": float(p.latitude) if p.latitude is not None else None,
                "lon": float(p.longitude) if p.longitude is not None else None,
                "url": reverse("propriedades:detalhe", args=[p.pk]),
            }
        )
    dados = {"propriedades": props}
    if incluir_zonas:
        dados["zonas"] = [
            {"classe": z.classe, "rotulo": z.get_classe_display(), "area": f"{z.area_ha:.1f}".replace(".", ","), "geometria": z.geometria}
            for z in ZonaUsoSolo.objects.filter(propriedade__in=propriedades)
        ]
    if alertas is not None:
        dados["alertas"] = [
            {
                "titulo": a.titulo, "tipo": a.get_tipo_display(), "data": a.data.strftime("%d/%m/%Y"),
                "fonte": a.get_fonte_display(), "status": a.get_status_display(), "prioridade": a.prioridade,
                "lat": float(a.latitude) if a.latitude is not None else None,
                "lon": float(a.longitude) if a.longitude is not None else None,
                "url": reverse("monitoramento:alerta", args=[a.pk]),
            }
            for a in alertas
        ]
    return dados


def calcular(usuario):
    from apps.carbono.calculo import consolidar
    from apps.carbono.models import EstimativaCarbono, Plantio
    from apps.financiamento.models import Desembolso, Finalidade
    from apps.mercado.models import Etapa, Transacao
    from apps.monitoramento.models import Alerta

    props = permissoes.propriedades_visiveis(usuario)
    projetos = permissoes.projetos_visiveis(usuario)
    aportes = permissoes.aportes_visiveis(usuario)
    if usuario.e_investidor:
        desembolsos = Desembolso.objects.filter(projeto__in=projetos.filter(aportes__instituicao=usuario.instituicao_id))
    else:
        desembolsos = Desembolso.objects.filter(projeto__in=projetos)
    pcs = permissoes.projetos_carbono_visiveis(usuario)
    plantios = Plantio.objects.filter(propriedade__in=props)
    lista_props = list(props.prefetch_related("leituras", "alertas"))

    # ---------------- ambientais
    monitoradas = [p for p in lista_props if p.leituras.exists()]
    carbono = consolidar(lista_props)
    amb = {
        "propriedades": len(lista_props),
        "agricultores": len({p.agricultor_id for p in lista_props}),
        "ha_total": sum((p.area_total_ha for p in lista_props), Decimal("0")),
        "ha_monitorados": sum((p.area_total_ha for p in monitoradas), Decimal("0")),
        "ha_destinados": sum((p.area_restauracao_ha for p in lista_props), Decimal("0")),
        "ha_restauracao": plantios.aggregate(t=Sum("area_ha"))["t"] or Decimal("0"),
        "mudas": plantios.aggregate(t=Sum("quantidade"))["t"] or 0,
        "estoque": carbono["estoque_tco2e"],
        "remocao": carbono["remocao_tco2e"],
        "props_com_estimativa": carbono["propriedades_com_estimativa"],
        "alertas_ativos": Alerta.objects.filter(propriedade__in=props, status__in=["NOVO", "EM_ACOMPANHAMENTO"]).count(),
    }

    # ---------------- financeiros
    captado = aportes.aggregate(t=Sum("valor"))["t"] or Decimal("0")
    aplicado = desembolsos.aggregate(t=Sum("valor"))["t"] or Decimal("0")
    fin = {
        "captado": captado,
        "aplicado": aplicado,
        "restauracao": desembolsos.filter(finalidade__in=FINALIDADES_RESTAURACAO).aggregate(t=Sum("valor"))["t"] or Decimal("0"),
        "projetos_financiados": aportes.values("projeto").distinct().count(),
        "pendente_aplicacao": captado - aplicado,
        "solicitado": projetos.aggregate(t=Sum("valor_solicitado"))["t"] or Decimal("0"),
        "por_instituicao": list(
            aportes.values("instituicao__nome", "instituicao__tipo").annotate(total=Sum("valor"), n=Count("id")).order_by("-total")
        ),
    }

    # ---------------- certificação
    por_etapa = OrderedDict((e.value, 0) for e in Etapa)
    for linha in pcs.values("etapa").annotate(n=Count("id")):
        por_etapa[linha["etapa"]] = linha["n"]
    emitidos = sum(p.emitidos for p in pcs)
    cert = {
        "preparacao": sum(por_etapa[e] for e in (1, 2, 3)),
        "validacao": por_etapa[4] + por_etapa[5],
        "monitoramento": por_etapa[6],
        "verificacao": por_etapa[7] + por_etapa[8],
        "emitidos": emitidos,
        "comercializados": Transacao.objects.filter(emissao__projeto__in=pcs).aggregate(t=Sum("quantidade"))["t"] or 0,
        "verificado": sum((p.verificado_tco2e for p in pcs), Decimal("0")),
        "total_projetos": pcs.count(),
    }

    # ---------------- gráficos
    g = {}
    g["hectares"] = _serie_mensal(list(plantios.values_list("data", "area_ha")))
    g["aportes"] = _serie_mensal(list(aportes.values_list("data", "valor")))
    rot_d, val_d = _serie_mensal(list(desembolsos.values_list("data", "valor")))
    g["desembolsos"] = (rot_d, val_d)
    rotulos_fin = dict(Finalidade.choices)
    g["finalidades"] = [
        {"rotulo": rotulos_fin.get(l["finalidade"], l["finalidade"]), "valor": float(l["t"])}
        for l in desembolsos.values("finalidade").annotate(t=Sum("valor")).order_by("-t")
    ]
    # evolução do estoque estimado: soma da última estimativa de cada propriedade em cada data
    estimativas = list(
        EstimativaCarbono.objects.filter(propriedade__in=props, estoque_tco2e__isnull=False)
        .order_by("data_referencia")
        .values("propriedade_id", "data_referencia", "estoque_tco2e")
    )
    ultimo = {}
    serie_c = OrderedDict()
    for e in estimativas:
        ultimo[e["propriedade_id"]] = e["estoque_tco2e"]
        serie_c[e["data_referencia"].strftime("%d/%m/%y")] = float(sum(ultimo.values()))
    g["carbono"] = (list(serie_c.keys()), list(serie_c.values()))
    municipios = defaultdict(lambda: {"props": 0, "ha": Decimal("0")})
    for p in lista_props:
        municipios[p.municipio]["props"] += 1
        municipios[p.municipio]["ha"] += p.area_restauracao_ha
    g["municipios"] = [{"rotulo": k, "props": v["props"], "ha": float(v["ha"])} for k, v in sorted(municipios.items())]
    g["etapas"] = [{"rotulo": Etapa(k).label, "n": v} for k, v in por_etapa.items()]

    return {"amb": amb, "fin": fin, "cert": cert, "graficos": g, "propriedades": lista_props}
