from django.contrib.auth.decorators import login_required
from django.db.models import Avg, Count, Sum
from django.http import HttpResponse
from django.shortcuts import render
from django.utils import timezone
from django.utils.text import slugify

from apps.carbono.calculo import consolidar, ultima_estimativa
from apps.carbono.models import Inventario
from apps.core import permissoes
from apps.core.historico import registrar
from apps.core.models import HistoricoAlteracao

from .pdf import RelatorioPDF, brl, data, num


def _resposta(rel, nome):
    resposta = HttpResponse(rel.gerar(), content_type="application/pdf")
    resposta["Content-Disposition"] = f'inline; filename="{slugify(nome)}-{timezone.localdate():%Y%m%d}.pdf"'
    return resposta


def _prop(request, pk):
    return permissoes.obter_ou_negar(permissoes.propriedades_visiveis(request.user), pk=pk)


def _ident_prop(p):
    return f"Propriedade: {p.nome} · {p.municipio}/{p.uf} · {p.get_bioma_display()} · ID {p.pk}"


@login_required
def inicio(request):
    u = request.user
    return render(request, "relatorios/inicio.html", {
        "propriedades": permissoes.propriedades_visiveis(u),
        "projetos": permissoes.projetos_visiveis(u),
        "projetos_carbono": permissoes.projetos_carbono_visiveis(u),
        "inventarios": Inventario.objects.filter(propriedade__in=permissoes.propriedades_visiveis(u)).select_related("propriedade"),
    })


# ---------------------------------------------------------------------------
# Propriedade
# ---------------------------------------------------------------------------

@login_required
def propriedade(request, pk):
    p = _prop(request, pk)
    pessoais = permissoes.pode_ver_dados_pessoais(request.user, p.agricultor)
    if pessoais and request.user.e_admin:
        registrar(p.agricultor, HistoricoAlteracao.Acao.ACESSO, "CPF/CNPJ incluído em relatório PDF", usuario=request.user)
    from apps.core.templatetags.restaura import mascarar

    rel = RelatorioPDF("Dossiê da propriedade rural", _ident_prop(p), ("REGISTRO", "ESTIMADO"), p.demonstrativo, request.user)
    rel.secao("Identificação")
    rel.dados([
        ("Propriedade", p.nome), ("Status", p.get_status_display()),
        ("Responsável", p.agricultor.nome), ("CPF/CNPJ", p.agricultor.cpf_cnpj if pessoais else f"{mascarar(p.agricultor.cpf_cnpj)} (restrito)"),
        ("Município/UF", f"{p.municipio}/{p.uf}"), ("Bioma", p.get_bioma_display()),
        ("Código do CAR", p.codigo_car or "não informado"), ("Coordenadas", f"{p.latitude}, {p.longitude}"),
        ("Técnicos", ", ".join(str(t) for t in p.tecnicos.all()) or "—"), ("Cadastrada em", data(p.criado_em)),
    ])
    rel.secao("Áreas (hectares)")
    rel.tabela(["Área", "Hectares", "% do total"], [
        ["Área total declarada", num(p.area_total_ha, 2), "100%"],
        ["Área do polígono (calculada)", num(p.area_poligono_ha, 2) if p.area_poligono_ha else "sem polígono", "—"],
        ["Vegetação nativa existente", num(p.area_vegetacao_ha, 2), f"{num(p.area_vegetacao_ha / p.area_total_ha * 100 if p.area_total_ha else 0, 1)}%"],
        ["Área degradada", num(p.area_degradada_ha, 2), f"{num(p.area_degradada_ha / p.area_total_ha * 100 if p.area_total_ha else 0, 1)}%"],
        ["Destinada à restauração", num(p.area_restauracao_ha, 2), f"{num(p.area_restauracao_ha / p.area_total_ha * 100 if p.area_total_ha else 0, 1)}%"],
        ["Já plantada", num(p.area_plantada_ha, 2), "—"],
    ], [90, 40, 44])
    rel.secao("Resumo")
    e = ultima_estimativa(p)
    rel.dados([
        ("Mudas planejadas", num(p.mudas_planejadas)), ("Mudas plantadas", num(p.mudas_plantadas)),
        ("Leituras de vegetação", p.leituras.count()), ("Alertas ativos", p.alertas_ativos.count()),
        ("Estoque estimado (ESTIMADO)", f"{num(e.estoque_tco2e, 1)} tCO₂e" if e and e.disponivel else "indisponível"),
        ("Projetos", ", ".join(str(x) for x in p.projetos.all()) or "—"),
    ])
    rel.aviso("Aprovação para participar da plataforma não equivale a aprovação para certificação de carbono.")
    rel.secao("Histórico de atividades")
    rel.tabela(["Data", "Tipo", "Descrição", "Executado por"], [[data(a.data), a.get_tipo_display(), a.descricao, a.responsavel] for a in p.atividades.all()[:30]], [20, 32, 92, 30])
    return _resposta(rel, f"dossie-{p.nome}")


@login_required
def checklist_documental(request, pk):
    """Checklist de organização; não substitui análise jurídica ou ambiental."""
    p = _prop(request, pk)
    rel = RelatorioPDF("Checklist documental", _ident_prop(p), ("REGISTRO",), p.demonstrativo, request.user)
    documentos = list(p.documentos.all())
    rel.aviso("Este checklist organiza os documentos enviados à plataforma. Ele não comprova regularidade fundiária, ambiental ou elegibilidade para certificação.")
    rel.secao("Itens recebidos")
    rel.tabela(
        ["Documento", "Categoria", "Situação", "Data"],
        [[d.titulo, d.get_categoria_display(), d.get_situacao_display(), data(d.data_documento)] for d in documentos],
        [72, 48, 40, 26],
    )
    if not documentos:
        rel.paragrafo("Nenhum documento foi enviado para esta propriedade.")
    rel.secao("Conferências iniciais")
    categorias = {d.categoria for d in documentos if d.situacao == "APROVADO"}
    itens = [
        ("Identificação e vínculo do responsável", "Documentação fundiária" in [d.get_categoria_display() for d in documentos]),
        ("CAR informado no cadastro", bool(p.codigo_car)),
        ("Documento de CAR conferido", "CAR" in categorias),
        ("Autorizações ou licenças, quando aplicáveis", "AUTORIZACAO" in categorias),
    ]
    rel.tabela(["Item", "Situação"], [[nome, "Recebido/conferido" if ok else "Pendente ou não aplicável"] for nome, ok in itens], [130, 56])
    return _resposta(rel, f"checklist-documental-{p.nome}")


@login_required
def pre_elegibilidade(request, pk):
    """Triagem interna, deliberadamente diferente de aprovação ou certificação."""
    p = _prop(request, pk)
    rel = RelatorioPDF("Relatório de pré-elegibilidade ambiental", _ident_prop(p), ("REGISTRO", "ESTIMADO"), p.demonstrativo, request.user)
    rel.aviso("Documento informativo para triagem interna. Não constitui certificação ambiental, aprovação de projeto, parecer jurídico ou emissão de créditos de carbono.")
    docs = p.documentos.all()
    diags = p.diagnosticos.all()
    itens = [
        ("Cadastro da propriedade", bool(p.nome and p.municipio and p.area_total_ha)),
        ("CAR informado", bool(p.codigo_car)),
        ("Área indicada para restauração", bool(p.area_restauracao_ha)),
        ("Documentos enviados", docs.exists()),
        ("Diagnóstico ambiental registrado", diags.exists()),
        ("Delimitação geográfica informada", bool(p.geometria or (p.latitude is not None and p.longitude is not None))),
    ]
    rel.secao("Situação inicial")
    rel.tabela(["Critério de triagem", "Situação"], [[nome, "Informado" if ok else "A completar"] for nome, ok in itens], [130, 56])
    rel.secao("Resumo")
    rel.dados([
        ("Área total declarada", f"{num(p.area_total_ha, 2)} ha"),
        ("Área para restauração", f"{num(p.area_restauracao_ha, 2)} ha"),
        ("Documentos enviados", str(docs.count())),
        ("Diagnósticos registrados", str(diags.count())),
    ])
    pendentes = sum(not ok for _, ok in itens)
    rel.paragrafo(
        "A propriedade possui informações iniciais para seguir na organização do atendimento. "
        "A participação em projetos futuros depende de análise técnica, jurídica e metodológica."
        if not pendentes else
        f"Há {pendentes} item(ns) de informação a completar antes de uma análise técnica mais detalhada."
    )
    return _resposta(rel, f"pre-elegibilidade-{p.nome}")


@login_required
def diagnostico(request, pk):
    p = _prop(request, pk)
    rel = RelatorioPDF("Diagnóstico ambiental", _ident_prop(p), ("REGISTRO",), p.demonstrativo, request.user)
    diags = list(p.diagnosticos.select_related("responsavel"))
    if not diags:
        rel.paragrafo("Nenhum diagnóstico ambiental registrado para esta propriedade.")
    for d in diags:
        rel.secao(f"Diagnóstico de {data(d.data)}")
        rel.dados([("Responsável técnico", d.responsavel), ("Nível de degradação", d.get_nivel_degradacao_display()), ("Potencial de regeneração", d.get_potencial_regeneracao_display())])
        for rotulo, valor in [("Condição do solo", d.solo), ("Recursos hídricos", d.recursos_hidricos), ("Vegetação remanescente", d.vegetacao_remanescente),
                              ("Histórico de uso", d.historico_uso), ("Histórico de fogo", d.historico_fogo), ("Recomendações", d.recomendacoes)]:
            rel.paragrafo(f"{rotulo}: {valor or '—'}")
    return _resposta(rel, f"diagnostico-{p.nome}")


@login_required
def plano(request, pk):
    p = _prop(request, pk)
    rel = RelatorioPDF("Plano de restauração", _ident_prop(p), ("REGISTRO",), p.demonstrativo, request.user)
    planos = list(p.planos.prefetch_related("especies__especie"))
    if not planos:
        rel.paragrafo("Nenhum plano de restauração registrado.")
    for pl in planos:
        rel.secao(pl.titulo)
        rel.dados([("Modelo", pl.get_modelo_display()), ("Status", pl.get_status_display()), ("Área", f"{num(pl.area_ha, 2)} ha"),
                   ("Custo estimado", brl(pl.custo_estimado)), ("Início", data(pl.data_inicio)), ("Conclusão", data(pl.data_fim))])
        rel.paragrafo(f"Objetivo: {pl.objetivo}")
        if pl.cronograma:
            rel.paragrafo(f"Cronograma: {pl.cronograma}")
        rel.tabela(["Espécie", "Nome científico", "Grupo", "Mudas planejadas"],
                   [[e.especie.nome_popular, e.especie.nome_cientifico, e.especie.get_grupo_display(), num(e.quantidade_mudas)] for e in pl.especies.all()],
                   [40, 60, 34, 40], total=["Total", "", "", num(pl.total_mudas)])
    rel.secao("Plantios realizados")
    plantios = p.plantios.select_related("especie")
    rel.tabela(["Data", "Espécie", "Mudas", "Área (ha)", "Executado por"],
               [[data(x.data), x.especie.nome_popular, num(x.quantidade), num(x.area_ha, 2), x.responsavel] for x in plantios],
               [22, 50, 26, 26, 50], total=["Total", "", num(p.mudas_plantadas), num(p.area_plantada_ha, 2), ""])
    return _resposta(rel, f"plano-{p.nome}")


@login_required
def monitoramento(request, pk):
    p = _prop(request, pk)
    leituras = list(p.leituras.order_by("data"))
    demo = p.demonstrativo or any(l.demonstrativo for l in leituras)
    rel = RelatorioPDF("Histórico de monitoramento", _ident_prop(p), ("REGISTRO",), demo, request.user)
    rel.aviso("O NDVI indica vigor e cobertura da vegetação. Não é medida de carbono. Leituras com nuvens acima de 30% devem ser interpretadas com cautela.")
    rel.secao("Leituras de vegetação")
    rel.tabela(["Data", "NDVI médio", "NDVI restauração", "Cobertura", "Nuvens", "Fonte"],
               [[data(l.data), num(l.ndvi_medio, 3), num(l.ndvi_area_restauracao, 3), f"{num(l.cobertura_vegetal_pct, 1)}%", f"{num(l.nuvens_pct, 1)}%",
                 "DEMONSTRAÇÃO" if l.demonstrativo else l.get_fonte_display()] for l in leituras], [22, 24, 30, 24, 22, 52])
    rel.secao("Alertas e ocorrências")
    rel.tabela(["Data", "Tipo", "Título", "Fonte", "Status"],
               [[data(a.data), a.get_tipo_display(), a.titulo, a.get_fonte_display(), a.get_status_display()] for a in p.alertas.all()], [20, 36, 60, 30, 28])
    rel.paragrafo("Foco de calor é detecção térmica por satélite e não confirma incêndio.", mudo=True)
    rel.secao("Visitas técnicas")
    rel.tabela(["Data", "Objetivo", "Técnico", "Observações"],
               [[data(v.data), v.get_objetivo_display(), v.tecnico, v.observacoes] for v in p.visitas.select_related("tecnico")], [20, 36, 30, 88])
    return _resposta(rel, f"monitoramento-{p.nome}")


@login_required
def inventario(request, pk):
    from django.shortcuts import get_object_or_404

    inv = get_object_or_404(Inventario.objects.filter(propriedade__in=permissoes.propriedades_visiveis(request.user)).select_related("propriedade", "metodologia", "responsavel"), pk=pk)
    p = inv.propriedade
    rel = RelatorioPDF("Inventário de campo", f"{_ident_prop(p)} · Inventário de {data(inv.data)}", ("REGISTRO", "ESTIMADO"), inv.demonstrativo, request.user)
    rel.dados([("Data", data(inv.data)), ("Responsável", inv.responsavel), ("Parcelas", inv.numero_parcelas), ("Área amostrada", f"{num(inv.area_amostrada_ha, 4)} ha"),
               ("Área representada", f"{num(inv.area_representada_ha, 2)} ha"), ("Metodologia", str(inv.metodologia))])
    if inv.observacoes:
        rel.paragrafo(inv.observacoes)
    rel.secao("Resumo por espécie")
    resumo = inv.medicoes.values("especie__nome_popular", "especie__densidade_madeira").annotate(n=Count("id"), dap=Avg("dap_cm"), h=Avg("altura_m")).order_by("-n")
    rel.tabela(["Espécie", "Árvores", "DAP médio (cm)", "Altura média (m)", "Densidade (g/cm³)"],
               [[r["especie__nome_popular"], r["n"], num(r["dap"], 1), num(r["h"], 1), num(r["especie__densidade_madeira"], 3) if r["especie__densidade_madeira"] else "não cadastrada"] for r in resumo],
               [50, 22, 32, 32, 38])
    rel.secao("Medições")
    rel.tabela(["Parcela", "Plaqueta", "Espécie", "DAP (cm)", "Altura (m)", "Situação"],
               [[m.parcela, m.plaqueta, m.especie.nome_popular, num(m.dap_cm, 1), num(m.altura_m, 1), "viva" if m.viva else "morta"] for m in inv.medicoes.select_related("especie")],
               [20, 22, 56, 24, 24, 28])
    e = inv.estimativas.first()
    rel.secao("Estimativa (ESTIMADO)")
    if e:
        rel.dados([("Situação", e.get_situacao_display()), ("Biomassa acima do solo", f"{num(e.biomassa_t_ha, 3)} t/ha"), ("Estoque estimado", f"{num(e.estoque_tco2e, 2)} tCO₂e"),
                   ("Remoção desde o anterior", f"{num(e.remocao_tco2e, 2)} tCO₂e" if e.remocao_tco2e is not None else "indisponível"),
                   ("Árvores consideradas", e.arvores_consideradas), ("Árvores excluídas", e.arvores_excluidas)])
        rel.paragrafo(e.mensagem, mudo=True)
    else:
        rel.paragrafo("Estimativa ainda não calculada para este inventário.")
    return _resposta(rel, f"inventario-{p.nome}-{inv.data}")


@login_required
def carbono(request, pk):
    p = _prop(request, pk)
    estimativas = list(p.estimativas.select_related("metodologia").order_by("data_referencia"))
    rel = RelatorioPDF("Relatório preliminar de carbono", _ident_prop(p), ("ESTIMADO",), p.demonstrativo or any(e.demonstrativo for e in estimativas), request.user)
    rel.aviso("<b>Todos os valores deste relatório são ESTIMADOS.</b> Não são remoções verificadas nem créditos de carbono e não podem ser comercializados. "
              "Créditos só existem após validação, verificação independente e emissão em registro oficial.")
    rel.secao("Estimativas por inventário")
    rel.tabela(["Data", "Situação", "Biomassa (t/ha)", "Estoque (tCO₂e)", "Remoção (tCO₂e)", "Árvores"],
               [[data(e.data_referencia), e.get_situacao_display(), num(e.biomassa_t_ha, 2), num(e.estoque_tco2e, 1),
                 num(e.remocao_tco2e, 1) if e.remocao_tco2e is not None else "indisponível", f"{e.arvores_consideradas} (+{e.arvores_excluidas} excl.)"] for e in estimativas],
               [22, 40, 26, 28, 28, 30])
    if estimativas:
        m = estimativas[-1].metodologia
        rel.secao("Metodologia")
        rel.paragrafo(f"{m} · {'metodologia oficial de padrão' if m.aprovada_por_padrao else 'metodologia interna preliminar'}")
        rel.paragrafo(m.equacao)
        rel.paragrafo(f"Parâmetros: {m.parametros}", mudo=True)
        rel.paragrafo(f"Referências: {m.referencias}", mudo=True)
        rel.paragrafo(f"Limitações: {m.limitacoes}", mudo=True)
        rel.secao("Observações do cálculo mais recente")
        rel.paragrafo(estimativas[-1].mensagem)
    rel.secao("Situação de certificação")
    pcs = list(p.projetos_carbono.all())
    rel.tabela(["Projeto de carbono", "Padrão", "Etapa", "Verificado", "Emitido"],
               [[pc.nome, pc.padrao, f"{pc.etapa}. {pc.get_etapa_display()}", f"{num(pc.verificado_tco2e, 0)} tCO₂e", num(pc.emitidos)] for pc in pcs], [52, 30, 56, 18, 18])
    return _resposta(rel, f"carbono-preliminar-{p.nome}")


# ---------------------------------------------------------------------------
# Projeto de restauração
# ---------------------------------------------------------------------------

@login_required
def prestacao(request, pk):
    pr = permissoes.obter_ou_negar(permissoes.projetos_visiveis(request.user), pk=pk)
    u = request.user
    aportes = pr.aportes.select_related("instituicao", "propriedade")
    rel = RelatorioPDF("Prestação de contas do financiamento", f"Projeto: {pr.nome} · ID {pr.pk} · status {pr.get_status_display()}", ("FINANCEIRO",), pr.demonstrativo, u)
    rel.secao("Resumo financeiro")
    rel.dados([("Valor solicitado", brl(pr.valor_solicitado)), ("Valor captado", brl(pr.valor_captado)), ("Valor pendente", brl(pr.valor_pendente)),
               ("Aplicado (desembolsos)", brl(pr.valor_desembolsado)), ("Saldo a aplicar", brl(pr.saldo_a_aplicar)), ("Prazo", data(pr.prazo))])
    rel.secao("Aportes registrados")
    if u.e_investidor:
        proprios = aportes.filter(instituicao=u.instituicao_id)
        rel.tabela(["Data", "Instituição", "Finalidade", "Instrumento", "Contrato", "Valor"],
                   [[data(a.data), a.instituicao, a.get_finalidade_display(), a.get_modalidade_display(), a.referencia_contrato, brl(a.valor)] for a in proprios], [20, 36, 36, 32, 24, 26])
        outros = aportes.exclude(instituicao=u.instituicao_id).aggregate(t=Sum("valor"))["t"]
        if outros:
            rel.paragrafo(f"Outras instituições somam {brl(outros)} neste projeto.", mudo=True)
    else:
        rel.tabela(["Data", "Instituição", "Finalidade", "Instrumento", "Contrato", "Valor"],
                   [[data(a.data), a.instituicao, a.get_finalidade_display(), a.get_modalidade_display(), a.referencia_contrato, brl(a.valor)] for a in aportes],
                   [20, 36, 36, 32, 24, 26], total=["Total", "", "", "", "", brl(pr.valor_captado)])
    rel.secao("Plano de aplicação × aplicado")
    rel.tabela(["Finalidade", "Previsto", "Aplicado", "Saldo"], [[l["rotulo"], brl(l["previsto"]), brl(l["aplicado"]), brl(l["saldo"])] for l in pr.aplicacao_por_finalidade()],
               [74, 34, 34, 32], total=["Total", brl(pr.total_planejado), brl(pr.valor_desembolsado), brl(pr.total_planejado - pr.valor_desembolsado)])
    rel.secao("Desembolsos")
    rel.tabela(["Data", "Descrição", "Finalidade", "Favorecido", "Propriedade", "Valor", "Comprovante"],
               [[data(d.data), d.descricao, d.get_finalidade_display(), d.favorecido, d.propriedade, brl(d.valor), "anexado" if d.comprovante_id else "pendente"] for d in pr.desembolsos.select_related("propriedade")],
               [18, 38, 28, 26, 26, 20, 18])
    rel.secao("Histórico de execução")
    rel.tabela(["Data", "Marco", "Descrição"], [[data(m.data), m.titulo, m.descricao] for m in pr.marcos.all()], [20, 50, 104])
    return _resposta(rel, f"prestacao-contas-{pr.nome}")


@login_required
def impacto(request, pk):
    pr = permissoes.obter_ou_negar(permissoes.projetos_visiveis(request.user), pk=pk)
    props = list(pr.propriedades.select_related("agricultor"))
    rel = RelatorioPDF("Relatório de impacto ambiental", f"Projeto: {pr.nome} · ID {pr.pk}", ("REGISTRO", "ESTIMADO", "VERIFICADO", "EMITIDO"), pr.demonstrativo, request.user)
    plantado = sum((p.area_plantada_ha for p in props), 0)
    mudas = sum((p.mudas_plantadas for p in props), 0)
    c = consolidar(props)
    rel.secao("Metas e resultados")
    rel.tabela(["Indicador", "Meta", "Realizado", "Natureza"], [
        ["Área restaurada (ha)", num(pr.meta_area_ha, 1), num(plantado, 1), "Registro de plantio"],
        ["Mudas plantadas", num(pr.meta_mudas), num(mudas), "Registro de plantio"],
        ["Estoque de carbono (tCO₂e)", "—", num(c["estoque_tco2e"], 1) if c["estoque_tco2e"] is not None else "indisponível", "ESTIMADO"],
        ["Remoção de carbono (tCO₂e)", "—", num(c["remocao_tco2e"], 1) if c["remocao_tco2e"] is not None else "indisponível", "ESTIMADO"],
        ["Remoções verificadas (tCO₂e)", "—", num(sum((pc.verificado_tco2e for pc in pr.projetos_carbono.all()), 0), 0), "VERIFICADO"],
        ["Créditos emitidos", "—", num(sum((pc.emitidos for pc in pr.projetos_carbono.all()), 0)), "EMITIDO"],
    ], [64, 30, 40, 40])
    rel.secao("Por propriedade")
    linhas = []
    for p in props:
        leituras = list(p.leituras.order_by("data"))
        ndvi = f"{num(leituras[0].ndvi_medio, 2)} → {num(leituras[-1].ndvi_medio, 2)}" if len(leituras) >= 2 else "—"
        e = ultima_estimativa(p)
        linhas.append([p.nome, p.municipio, num(p.area_restauracao_ha, 1), num(p.area_plantada_ha, 1), num(p.mudas_plantadas), ndvi,
                       num(e.estoque_tco2e, 1) if e and e.disponivel else "—"])
    rel.tabela(["Propriedade", "Município", "Destinada (ha)", "Plantada (ha)", "Mudas", "NDVI início → atual", "Estoque est. (tCO₂e)"], linhas, [34, 24, 20, 20, 18, 30, 28])
    rel.paragrafo("NDVI indica vigor da vegetação e não é medida de carbono. Estoques estimados vêm de inventário de campo e não são créditos.", mudo=True)
    rel.secao("Alertas no período")
    from apps.monitoramento.models import Alerta

    alertas = Alerta.objects.filter(propriedade__in=props)
    rel.dados([("Total de alertas", alertas.count()), ("Resolvidos", alertas.filter(status="RESOLVIDO").count()),
               ("Possíveis focos de calor", alertas.filter(tipo="FOCO_CALOR").count()), ("Ativos", alertas.filter(status__in=["NOVO", "EM_ACOMPANHAMENTO"]).count())])
    return _resposta(rel, f"impacto-{pr.nome}")


# ---------------------------------------------------------------------------
# Projeto de carbono
# ---------------------------------------------------------------------------

@login_required
def certificacao(request, pk):
    pc = permissoes.obter_ou_negar(permissoes.projetos_carbono_visiveis(request.user), pk=pk)
    rel = RelatorioPDF("Situação documental do projeto de carbono", f"Projeto: {pc.nome} · padrão pretendido {pc.padrao} · ID {pc.pk}",
                       ("REGISTRO", "VERIFICADO", "EMITIDO", "COMERCIALIZADO"), pc.demonstrativo, request.user)
    rel.aviso("A Restaura+ não é certificadora. Validação e verificação são conduzidas por entidades independentes. Este relatório descreve a situação documental registrada na plataforma.")
    rel.dados([("Etapa atual", f"{pc.etapa} de 11 · {pc.get_etapa_display()}"), ("Elegibilidade", pc.get_elegibilidade_display()),
               ("Padrão pretendido", pc.padrao), ("Metodologia do padrão", pc.metodologia_padrao or "a definir"),
               ("Validadora designada", pc.validadora or "não designada"), ("Propriedades", pc.propriedades.count()),
               ("Remoções verificadas", f"{num(pc.verificado_tco2e, 0)} tCO₂e"), ("Créditos emitidos / comercializados", f"{num(pc.emitidos)} / {num(pc.comercializados)}")])
    rel.secao("Etapas registradas")
    rel.tabela(["Etapa", "Data", "Responsável", "Observação"],
               [[f"{r.etapa}. {r.get_etapa_display()}", data(r.data), r.responsavel, r.observacao] for r in pc.registros_etapa.select_related("responsavel")], [56, 20, 32, 66])
    ok, reqs = pc.pode_avancar()
    if reqs:
        rel.secao("Requisitos para a próxima etapa")
        rel.tabela(["Requisito", "Situação"], [[d, "atendido" if a else "PENDENTE"] for a, d in reqs], [140, 34])
    rel.secao("Checklist documental")
    rel.tabela(["Grupo", "Item", "Obrigatório", "Status", "Documento"],
               [[i.grupo, i.descricao, "sim" if i.obrigatorio else "não", i.get_status_display(), "anexado" if i.documento_id else "—"] for i in pc.checklist.all()], [34, 74, 20, 26, 20])
    rel.paragrafo("Checklist de referência da equipe: conferir com a validadora e as regras vigentes do padrão.", mudo=True)
    rel.secao("Contratos de direitos e consentimentos")
    rel.tabela(["Propriedade", "Titular dos direitos", "Agricultor %", "Status", "Assinatura"],
               [[c.propriedade, c.titular_direitos, f"{num(c.percentual_agricultor, 0)}%", c.get_status_display(), data(c.data_assinatura)] for c in pc.contratos.select_related("propriedade")], [36, 62, 22, 28, 26])
    rel.tabela(["Agricultor", "Consentimento", "Status", "Data"],
               [[c.agricultor, c.get_tipo_display(), c.get_status_display(), data(c.data)] for c in pc.consentimentos.select_related("agricultor")], [50, 70, 28, 26])
    rel.secao("Validações e verificações")
    rel.tabela(["Tipo", "Entidade", "Início", "Conclusão", "Resultado", "Verificado"],
               [[a.get_tipo_display(), a.entidade, data(a.data_inicio), data(a.data_conclusao), a.get_resultado_display(), num(a.quantidade_verificada_tco2e, 0)] for a in pc.auditorias.select_related("entidade")],
               [34, 40, 20, 20, 36, 24])
    rel.secao("Emissões e transações")
    rel.tabela(["Data", "Registro", "Créditos", "Faixa serial"], [[data(e.data_emissao), e.registro, num(e.quantidade), e.identificador_serial] for e in pc.emissoes.all()], [22, 40, 22, 90])
    return _resposta(rel, f"situacao-documental-{pc.nome}")
