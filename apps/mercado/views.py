from datetime import date

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import Sum
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.core import permissoes
from apps.core.historico import administradores, notificar, registrar
from apps.core.listagem import filtrar, paginar
from apps.core.models import Documento, HistoricoAlteracao, Perfil

from .checklist_padrao import criar_checklist_padrao
from .forms import (
    AuditoriaForm, AvancarEtapaForm, ChecklistForm, ConsentimentoForm, ContratoForm, DistribuicaoForm, ElegibilidadeForm,
    EmissaoForm, EntidadeAuditoraForm, NovoItemChecklistForm, PadraoForm, ProjetoCarbonoForm, TransacaoForm,
)
from .models import (
    Auditoria, DistribuicaoReceita, Emissao, EntidadeAuditora, Etapa, ItemChecklist, PadraoCertificacao, ProjetoCarbono,
    RegistroEtapa, Transacao,
)

ABAS = [
    ("fluxo", "Fluxo de certificação"),
    ("checklist", "Checklist documental"),
    ("direitos", "Direitos e consentimentos"),
    ("auditorias", "Validação e verificação"),
    ("creditos", "Créditos e receitas"),
    ("documentos", "Documentos"),
]


def _pc(request, pk):
    return permissoes.obter_ou_negar(permissoes.projetos_carbono_visiveis(request.user), pk=pk)


def _url_aba(pc, aba):
    return reverse("mercado:projeto", args=[pc.pk]) + f"?aba={aba}"


@login_required
def projetos(request):
    qs, filtros = filtrar(
        request, permissoes.projetos_carbono_visiveis(request.user).prefetch_related("propriedades"),
        ["nome", "descricao"], {"padrao": "padrao_id", "etapa": "etapa"},
    )
    return render(request, "mercado/projetos.html", {
        **paginar(request, qs), **filtros, "padroes": PadraoCertificacao.objects.all(), "etapas": Etapa.choices,
    })


@login_required
def projeto(request, pk):
    pc = _pc(request, pk)
    u = request.user
    aba = request.GET.get("aba", "fluxo")
    if aba not in dict(ABAS):
        aba = "fluxo"
    pode_avancar, requisitos = pc.pode_avancar()
    registros = {}
    for r in pc.registros_etapa.select_related("responsavel", "documento"):
        registros.setdefault(r.etapa, []).append(r)
    etapas = []
    for e in Etapa:
        etapas.append({
            "n": e.value, "rotulo": e.label, "registros": registros.get(e.value, []),
            "estado": "feita" if e.value < pc.etapa else ("atual" if e.value == pc.etapa else "futura"),
        })
    ctx = {
        "pc": pc, "aba": aba, "abas": ABAS, "etapas": etapas, "pode_avancar": pode_avancar, "requisitos": requisitos,
        "proxima": Etapa(pc.etapa + 1).label if pc.etapa < Etapa.COMERCIALIZADO else None,
        "admin": u.e_admin, "resumo": pc.checklist_resumo,
    }
    if u.e_admin:
        ctx["form_avancar"] = AvancarEtapaForm(initial={"data": date.today()})
        ctx["form_elegibilidade"] = ElegibilidadeForm(instance=pc)
    if aba == "checklist":
        grupos = {}
        for item in pc.checklist.select_related("documento"):
            grupos.setdefault(item.grupo, []).append(item)
        ctx["grupos"] = grupos
        ctx["form_item"] = NovoItemChecklistForm() if u.e_admin else None
        ctx["status_item"] = ItemChecklist.Status.choices
    elif aba == "direitos":
        ctx["contratos"] = pc.contratos.select_related("propriedade", "propriedade__agricultor", "documento")
        ctx["consentimentos"] = pc.consentimentos.select_related("agricultor", "documento")
        ctx["sem_contrato"] = pc.propriedades.exclude(contratos_carbono__projeto=pc)
    elif aba == "auditorias":
        ctx["auditorias"] = pc.auditorias.select_related("entidade", "documento")
    elif aba == "creditos":
        ctx["emissoes"] = pc.emissoes.select_related("verificacao", "documento")
        ctx["transacoes"] = Transacao.objects.filter(emissao__projeto=pc).select_related("emissao", "documento")
        ctx["distribuicoes"] = DistribuicaoReceita.objects.filter(transacao__emissao__projeto=pc).select_related("agricultor", "transacao")
        ctx["receita"] = sum((t.valor_total for t in ctx["transacoes"]), 0)
    elif aba == "documentos":
        ctx["documentos"] = permissoes.documentos_visiveis(u, pc.documentos.all())
    return render(request, "mercado/projeto.html", ctx)


@permissoes.perfil_requerido(Perfil.ADMIN)
def projeto_form(request, pk=None):
    pc = get_object_or_404(ProjetoCarbono, pk=pk) if pk else None
    f = ProjetoCarbonoForm(request.POST or None, instance=pc)
    if request.method == "POST" and f.is_valid():
        with transaction.atomic():
            salvo = f.save()
            if not pc:
                RegistroEtapa.objects.create(projeto=salvo, etapa=Etapa.CADASTRADO, data=date.today(), responsavel=request.user, observacao="Projeto cadastrado na plataforma.")
                criar_checklist_padrao(salvo)
        messages.success(request, f"Projeto de carbono “{salvo.nome}” salvo." + ("" if pc else " Checklist de referência criado."))
        return redirect("mercado:projeto", salvo.pk)
    return render(request, "core/form.html", {
        "form": f, "titulo": "Editar projeto de carbono" if pc else "Novo projeto de carbono", "sobre": "Módulo 05 · Mercado de carbono",
        "voltar": reverse("mercado:projeto", args=[pc.pk]) if pc else reverse("mercado:projetos"),
        "aviso": "Cadastrar o projeto é só o começo da preparação. Elegibilidade, validação, verificação e emissão dependem de análise e evidências próprias.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def avancar(request, pk):
    pc = get_object_or_404(ProjetoCarbono, pk=pk)
    ok, requisitos = pc.pode_avancar()
    if not ok:
        faltam = [d for atendido, d in requisitos if not atendido]
        messages.error(request, "Não é possível avançar. Falta: " + "; ".join(faltam) + ".")
        return redirect("mercado:projeto", pk)
    f = AvancarEtapaForm(request.POST, request.FILES)
    if not f.is_valid():
        messages.error(request, "Informe a data da etapa.")
        return redirect("mercado:projeto", pk)
    with transaction.atomic():
        doc = None
        if f.cleaned_data.get("arquivo"):
            doc = Documento.objects.create(
                titulo=f"Etapa {pc.etapa + 1} · {Etapa(pc.etapa + 1).label}", categoria=Documento.Categoria.TECNICO,
                arquivo=f.cleaned_data["arquivo"], projeto_carbono=pc, criado_por=request.user,
            )
        anterior = pc.get_etapa_display()
        pc.etapa += 1
        pc.save(update_fields=["etapa", "atualizado_em"])
        RegistroEtapa.objects.create(projeto=pc, etapa=pc.etapa, data=f.cleaned_data["data"], responsavel=request.user, observacao=f.cleaned_data["observacao"], documento=doc)
        registrar(pc, HistoricoAlteracao.Acao.STATUS, f"{anterior} → {pc.get_etapa_display()}")
    destinatarios = [p.agricultor.usuario for p in pc.propriedades.select_related("agricultor__usuario") if p.agricultor.usuario]
    notificar(destinatarios, f"{pc.nome}: {pc.get_etapa_display()}", "Etapa da certificação atualizada.", reverse("mercado:projeto", args=[pc.pk]))
    messages.success(request, f"Projeto avançou para a etapa {pc.etapa}: {pc.get_etapa_display()}.")
    return redirect("mercado:projeto", pk)


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def elegibilidade(request, pk):
    pc = get_object_or_404(ProjetoCarbono, pk=pk)
    f = ElegibilidadeForm(request.POST, instance=pc)
    if f.is_valid():
        f.save()
        registrar(pc, HistoricoAlteracao.Acao.STATUS, f"Elegibilidade: {pc.get_elegibilidade_display()}")
        messages.success(request, f"Elegibilidade registrada: {pc.get_elegibilidade_display()}.")
    else:
        messages.error(request, "Não foi possível salvar a análise.")
    return redirect("mercado:projeto", pk)


# ---------------------------------------------------------------------------
# Checklist
# ---------------------------------------------------------------------------

@permissoes.perfil_requerido(Perfil.ADMIN)
def checklist_item(request, pk):
    item = get_object_or_404(ItemChecklist, pk=pk)
    pc = item.projeto
    f = ChecklistForm(request.POST or None, request.FILES or None, instance=item, projeto=pc)
    if request.method == "POST" and f.is_valid():
        f.salvar(request.user, f"Checklist · {item.descricao}"[:200])
        messages.success(request, f"Item “{item.descricao}” atualizado: {item.get_status_display()}.")
        return redirect(_url_aba(pc, "checklist"))
    return render(request, "core/form.html", {
        "form": f, "titulo": "Atualizar item do checklist", "sobre": f"{pc.nome} · {item.grupo}", "subtitulo": item.descricao,
        "voltar": _url_aba(pc, "checklist"),
        "aviso": "Para marcar como <strong>Conferido</strong>, o documento correspondente precisa estar anexado.",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
@require_POST
def checklist_novo(request, pk):
    pc = get_object_or_404(ProjetoCarbono, pk=pk)
    f = NovoItemChecklistForm(request.POST)
    if f.is_valid():
        item = f.save(commit=False)
        item.projeto = pc
        item.ordem = (pc.checklist.order_by("-ordem").values_list("ordem", flat=True).first() or 0) + 1
        item.save()
        messages.success(request, "Item adicionado ao checklist.")
    else:
        messages.error(request, "Preencha grupo e descrição do item.")
    return redirect(_url_aba(pc, "checklist"))


# ---------------------------------------------------------------------------
# Formulários com documento (contratos, consentimentos, auditorias, emissões, transações)
# ---------------------------------------------------------------------------

def _form_documentado(request, pk, Form, modelo, aba, titulo, aviso, titulo_doc, obj_pk=None, pos_salvar=None):
    pc = get_object_or_404(ProjetoCarbono, pk=pk)
    obj = get_object_or_404(modelo, pk=obj_pk) if obj_pk else None
    f = Form(request.POST or None, request.FILES or None, instance=obj, projeto=pc)
    if request.method == "POST" and f.is_valid():
        with transaction.atomic():
            salvo = f.salvar(request.user, titulo_doc)
        if pos_salvar:
            pos_salvar(salvo, pc)
        messages.success(request, f"{modelo._meta.verbose_name.capitalize()} salvo(a).")
        return redirect(_url_aba(pc, aba))
    return render(request, "core/form.html", {
        "form": f, "titulo": titulo, "sobre": pc.nome, "voltar": _url_aba(pc, aba), "aviso": aviso,
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def contrato_form(request, pk, obj_pk=None):
    from .models import ContratoCarbono

    return _form_documentado(
        request, pk, ContratoForm, ContratoCarbono, "direitos", "Contrato de direitos de carbono",
        "Os direitos sobre os benefícios de carbono precisam estar documentados em contrato. Contrato <strong>assinado</strong> exige data e o documento anexado.",
        "Contrato de direitos de carbono", obj_pk,
    )


@permissoes.perfil_requerido(Perfil.ADMIN)
def consentimento_form(request, pk, obj_pk=None):
    from .models import Consentimento

    return _form_documentado(
        request, pk, ConsentimentoForm, Consentimento, "direitos", "Consentimento / autorização",
        "Consentimento <strong>vigente</strong> exige data e termo assinado anexado.", "Termo de consentimento", obj_pk,
    )


@permissoes.perfil_requerido(Perfil.ADMIN)
def auditoria_form(request, pk, obj_pk=None):
    return _form_documentado(
        request, pk, AuditoriaForm, Auditoria, "auditorias", "Validação ou verificação",
        "Registre aqui o processo conduzido pela <strong>entidade independente</strong>. Resultado aprovado exige o relatório emitido por ela. "
        "A quantidade verificada deve ser exatamente a que consta no relatório.",
        "Relatório de auditoria", obj_pk,
    )


def _apos_emissao(emissao, pc):
    registrar(emissao, HistoricoAlteracao.Acao.CRIACAO, f"Emissão de {emissao.quantidade} créditos no {emissao.registro}")
    notificar(administradores(), f"Emissão registrada: {emissao.quantidade} créditos", pc.nome, reverse("mercado:projeto", args=[pc.pk]) + "?aba=creditos")


@permissoes.perfil_requerido(Perfil.ADMIN)
def emissao_form(request, pk):
    return _form_documentado(
        request, pk, EmissaoForm, Emissao, "creditos", "Registrar emissão oficial de créditos",
        "Registre somente créditos <strong>efetivamente emitidos</strong> no registro oficial do padrão, com o extrato anexado. "
        "A quantidade não pode passar das remoções verificadas. Copie a faixa serial exatamente como consta no registro.",
        "Evidência de emissão", pos_salvar=_apos_emissao,
    )


@permissoes.perfil_requerido(Perfil.ADMIN)
def transacao_form(request, pk):
    return _form_documentado(
        request, pk, TransacaoForm, Transacao, "creditos", "Registrar venda, transferência ou aposentadoria",
        "Só créditos emitidos podem ser transacionados. O comprovante é obrigatório.", "Comprovante de transação",
    )


@permissoes.perfil_requerido(Perfil.ADMIN)
def distribuicao_form(request, pk):
    pc = get_object_or_404(ProjetoCarbono, pk=pk)
    f = DistribuicaoForm(request.POST or None, projeto=pc, initial={"data": date.today()})
    if request.method == "POST" and f.is_valid():
        d = f.save()
        if d.agricultor and d.agricultor.usuario:
            notificar([d.agricultor.usuario], "Repasse de receita de carbono registrado", d.descricao, reverse("mercado:projeto", args=[pc.pk]) + "?aba=creditos")
        messages.success(request, "Distribuição de receita registrada.")
        return redirect(_url_aba(pc, "creditos"))
    return render(request, "core/form.html", {"form": f, "titulo": "Registrar distribuição de receita", "sobre": pc.nome, "voltar": _url_aba(pc, "creditos")})


# ---------------------------------------------------------------------------
# Créditos (visão consolidada), auditoras e padrões
# ---------------------------------------------------------------------------

@login_required
def creditos(request):
    pcs = permissoes.projetos_carbono_visiveis(request.user)
    emissoes = Emissao.objects.filter(projeto__in=pcs).select_related("projeto", "documento")
    transacoes = Transacao.objects.filter(emissao__projeto__in=pcs).select_related("emissao__projeto", "documento")
    verificacoes = Auditoria.objects.filter(projeto__in=pcs, tipo=Auditoria.Tipo.VERIFICACAO).select_related("projeto", "entidade")
    return render(request, "mercado/creditos.html", {
        "emissoes": emissoes, "transacoes": transacoes, "verificacoes": verificacoes,
        "total_verificado": verificacoes.filter(resultado=Auditoria.Resultado.APROVADO).aggregate(t=Sum("quantidade_verificada_tco2e"))["t"] or 0,
        "total_emitido": emissoes.aggregate(t=Sum("quantidade"))["t"] or 0,
        "total_comercializado": transacoes.aggregate(t=Sum("quantidade"))["t"] or 0,
        "distribuido": DistribuicaoReceita.objects.filter(transacao__emissao__projeto__in=pcs).aggregate(t=Sum("valor"))["t"] or 0,
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def auditoras(request):
    return render(request, "mercado/auditoras.html", {"auditoras": EntidadeAuditora.objects.all(), "padroes": PadraoCertificacao.objects.all()})


@permissoes.perfil_requerido(Perfil.ADMIN)
def auditora_form(request, pk=None):
    obj = get_object_or_404(EntidadeAuditora, pk=pk) if pk else None
    f = EntidadeAuditoraForm(request.POST or None, instance=obj)
    if request.method == "POST" and f.is_valid():
        f.save()
        messages.success(request, "Entidade auditora salva.")
        return redirect("mercado:auditoras")
    return render(request, "core/form.html", {
        "form": f, "titulo": "Entidade auditora", "sobre": "Módulo 05", "voltar": reverse("mercado:auditoras"),
        "aviso": "A plataforma não valida acreditações. Informe onde a acreditação pode ser conferida (ex.: lista oficial do padrão).",
    })


@permissoes.perfil_requerido(Perfil.ADMIN)
def padrao_form(request, pk=None):
    obj = get_object_or_404(PadraoCertificacao, pk=pk) if pk else None
    f = PadraoForm(request.POST or None, instance=obj)
    if request.method == "POST" and f.is_valid():
        f.save()
        messages.success(request, "Padrão de certificação salvo.")
        return redirect("mercado:auditoras")
    return render(request, "core/form.html", {"form": f, "titulo": "Padrão de certificação", "sobre": "Módulo 05", "voltar": reverse("mercado:auditoras")})
