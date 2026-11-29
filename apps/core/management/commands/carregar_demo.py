"""Cria a base de DEMONSTRAÇÃO do Restaura+.

Uso:  python manage.py carregar_demo
Apaga TODOS os dados do banco e recria pessoas, propriedades, projetos e registros
fictícios, todos marcados como demonstrativos. Nenhum dado representa caso real.
"""
import random
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from io import BytesIO

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from apps.carbono.calculo import gerar_estimativa
from apps.carbono.models import Inventario, MedicaoArvore, Metodologia, Plantio
from apps.core import geo
from apps.core.models import Documento, Notificacao, Perfil, Usuario
from apps.financiamento.models import (
    Aporte, Desembolso, Finalidade, Instituicao, ItemPlanoAplicacao, MarcoExecucao, ProjetoRestauracao,
)
from apps.mercado.checklist_padrao import criar_checklist_padrao
from apps.mercado.models import (
    Consentimento, ContratoCarbono, EntidadeAuditora, Etapa, ItemChecklist, PadraoCertificacao, ProjetoCarbono, RegistroEtapa,
)
from apps.monitoramento.models import Alerta, FonteDado, LeituraVegetacao, TratamentoAlerta, VisitaTecnica
from apps.propriedades.models import (
    Agricultor, Atividade, DiagnosticoAmbiental, Especie, PlanoEspecie, PlanoRestauracao, Propriedade, ZonaUsoSolo,
)

SENHA = "restaura2026"
AVISO_DENSIDADE = "VALOR DEMONSTRATIVO: conferir no Global Wood Density Database (Zanne et al., 2009) antes de uso real"


def pdf_demo(titulo, linhas=()):
    """PDF de uma página, claramente marcado como documento demonstrativo sem valor legal."""
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    largura, altura = A4
    c.setFillColorRGB(1, 0.96, 0.84)
    c.rect(0, altura - 90, largura, 90, stroke=0, fill=1)
    c.setFillColorRGB(0.54, 0.35, 0)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(40, altura - 50, "DOCUMENTO DEMONSTRATIVO · FICTICIO")
    c.setFont("Helvetica", 10)
    c.drawString(40, altura - 70, "Criado para a demonstracao do Restaura+. Sem valor legal. Nao representa pessoa, imovel ou contrato real.")
    c.setFillColorRGB(0.06, 0.18, 0.13)
    c.setFont("Helvetica-Bold", 13)
    c.drawString(40, altura - 130, titulo.encode("latin-1", "replace").decode("latin-1"))
    c.setFont("Helvetica", 10)
    y = altura - 160
    for linha in linhas:
        c.drawString(40, y, str(linha).encode("latin-1", "replace").decode("latin-1"))
        y -= 16
    c.showPage()
    c.save()
    return ContentFile(buffer.getvalue(), name="demonstrativo.pdf")


def dt(d, h=10):
    return timezone.make_aware(datetime.combine(d, time(h, 0)))


class Command(BaseCommand):
    help = "Apaga o banco e carrega a base de DEMONSTRAÇÃO (dados fictícios)."

    def add_arguments(self, parser):
        parser.add_argument("--sem-apagar", action="store_true", help="Não apaga o banco antes (falha se já houver dados).")

    def handle(self, *args, **opcoes):
        if not opcoes["sem_apagar"]:
            call_command("flush", interactive=False, verbosity=0)
        self.rnd = random.Random(2026)
        with transaction.atomic():
            self._usuarios()
            self._catalogos()
            self._propriedades()
            self._monitoramento()
            self._carbono()
            self._financiamento()
            self._mercado()
            self._notificacoes()
        self.stdout.write(self.style.SUCCESS("Base de demonstração carregada."))
        self.stdout.write("Usuários (senha para todos: %s): admin, investidor, investidor2, agricultor, agricultor2, tecnico, tecnico2" % SENHA)

    # ------------------------------------------------------------------ usuários
    def _usuario(self, username, nome, sobrenome, perfil, **extra):
        u = Usuario(username=username, first_name=nome, last_name=sobrenome, perfil=perfil, email=f"{username}@exemplo.org", **extra)
        u.set_password(SENHA)
        u.save()
        return u

    def _usuarios(self):
        self.admin = self._usuario("admin", "Ana", "Ribeiro", Perfil.ADMIN, is_staff=True, is_superuser=True, cargo="Coordenação da plataforma")
        self.tec1 = self._usuario("tecnico", "Marina", "Kato", Perfil.TECNICO, cargo="Engenheira florestal")
        self.tec2 = self._usuario("tecnico2", "Rafael", "Duarte", Perfil.TECNICO, cargo="Técnico agroflorestal")
        self.u_agr1 = self._usuario("agricultor", "José Aparecido", "Moraes", Perfil.AGRICULTOR)
        self.u_agr2 = self._usuario("agricultor2", "Maria das Dores", "Silva", Perfil.AGRICULTOR)

    # ------------------------------------------------------------------ catálogos
    def _catalogos(self):
        self.met = Metodologia.objects.create(
            codigo="RP-ALOM-01",
            nome="Estimativa preliminar alométrica de biomassa acima do solo",
            versao="1.0",
            descricao=(
                "Metodologia interna da plataforma para estimar o estoque de carbono na biomassa acima do solo das áreas em "
                "restauração, a partir de inventário de campo com diâmetro (DAP) e altura das árvores. Serve para planejamento e "
                "acompanhamento. Não é metodologia aprovada por padrão de certificação."
            ),
            equacao=(
                "1. Biomassa por árvore (kg) = a × (ρ × D² × H)^b  [Chave et al., 2014, eq. 4]\n"
                "   ρ = densidade da madeira (g/cm³); D = DAP (cm); H = altura total (m)\n"
                "2. Biomassa (t/ha) = Σ biomassa das árvores vivas ÷ 1000 ÷ área amostrada (ha)\n"
                "3. Estoque (tCO₂e) = biomassa (t/ha) × área representada (ha) × fração de carbono × (44/12)\n"
                "4. Remoção estimada = estoque atual − estoque do inventário anterior da mesma propriedade"
            ),
            parametros={"a": 0.0673, "b": 0.976, "fracao_carbono": 0.47, "razao_co2_c": 3.6667},
            referencias=(
                "Chave, J. et al. (2014). Improved allometric models to estimate the aboveground biomass of tropical trees. "
                "Global Change Biology, 20(10), 3177–3190. (coeficientes a = 0,0673 e b = 0,976)\n"
                "IPCC (2006). 2006 IPCC Guidelines for National Greenhouse Gas Inventories, vol. 4, cap. 4, tabela 4.3 "
                "(fração de carbono padrão 0,47 para biomassa lenhosa tropical).\n"
                "44/12: razão entre as massas molares de CO₂ e de C."
            ),
            limitacoes=(
                "Considera só a biomassa acima do solo: raízes, solo, serapilheira e madeira morta ficam de fora.\n"
                "A equação pantropical foi ajustada sobretudo com árvores de florestas; a aplicabilidade a mudas jovens e a espécies "
                "de Cerrado e Pantanal deve ser CONFERIDA com especialista.\n"
                "As densidades da madeira da base de demonstração são valores demonstrativos, a conferir.\n"
                "Não calcula incerteza nem desconto por risco de não permanência. Sem inventário anterior, a remoção é indisponível."
            ),
            aprovada_por_padrao=False,
        )
        dados = [
            ("Dipteryx alata", "Baru", "CLIMAX", "castanha (baru)", "0.900"),
            ("Hymenaea stigonocarpa", "Jatobá-do-cerrado", "CLIMAX", "fruto, farinha", "0.800"),
            ("Handroanthus ochraceus", "Ipê-amarelo-do-cerrado", "SECUNDARIA", "madeira, paisagismo", "0.850"),
            ("Caryocar brasiliense", "Pequi", "PRODUTIVA", "fruto (pequi)", None),
            ("Inga edulis", "Ingá-de-metro", "PIONEIRA", "fruto, adubação verde", "0.580"),
            ("Cecropia pachystachya", "Embaúba", "PIONEIRA", "", "0.380"),
            ("Bertholletia excelsa", "Castanha-do-brasil", "CLIMAX", "castanha", "0.650"),
            ("Theobroma cacao", "Cacau", "PRODUTIVA", "fruto (cacau)", "0.420"),
            ("Swietenia macrophylla", "Mogno", "CLIMAX", "madeira (manejo futuro)", "0.550"),
            ("Enterolobium contortisiliquum", "Tamboril", "PIONEIRA", "sombra, adubação", "0.450"),
            ("Myracrodruon urundeuva", "Aroeira", "SECUNDARIA", "madeira, mel", "0.950"),
        ]
        self.esp = {}
        for cientifico, popular, grupo, uso, dens in dados:
            self.esp[popular] = Especie.objects.create(
                nome_cientifico=cientifico, nome_popular=popular, grupo=grupo, uso_produtivo=uso,
                densidade_madeira=Decimal(dens) if dens else None, fonte_densidade=AVISO_DENSIDADE if dens else "",
            )

    # ------------------------------------------------------------------ propriedades
    def _propriedades(self):
        especs = [
            # chave, nome, agricultor, cpf, município, bioma, lat, lon, total, degradada, vegetação, restauração, status, técnico, car
            ("vereda", "Sítio Vereda Nova", ("José Aparecido Moraes", self.u_agr1, "Associação de Produtores do Rio Quilombo"), "99900000101",
             "Chapada dos Guimarães", "CERRADO", -15.402, -55.831, 100, 38, 45, 30, "EM_RESTAURACAO", self.tec1, "MT-DEMO-0001"),
            ("bomjardim", "Chácara Bom Jardim", ("Benedita Rosa Arruda", None, "Cooperativa da Agricultura Familiar do Coxipó"), "99900000202",
             "Cuiabá", "CERRADO", -15.478, -56.012, 42, 15, 18, 12, "EM_MONITORAMENTO", self.tec1, "MT-DEMO-0002"),
            ("capao", "Fazenda Capão Alto", ("Maria das Dores Silva", self.u_agr2, "Colônia de Pescadores e Produtores"), "99900000303",
             "Poconé", "PANTANAL", -16.331, -56.702, 180, 40, 110, 35, "APROVADA", self.tec1, "MT-DEMO-0003"),
            ("telespires", "Sítio Recanto do Teles Pires", ("Valdecir Antônio Weber", None, "Associação Agroflorestal Teles Pires"), "99900000404",
             "Sinop", "TRANSICAO", -11.948, -55.421, 85, 30, 42, 25, "EM_RESTAURACAO", self.tec2, "MT-DEMO-0004"),
            ("serraazul", "Lote 14 · Gleba Serra Azul", ("Francisca Lima dos Santos", None, "Associação dos Produtores da Gleba Serra Azul"), "99900000505",
             "Alta Floresta", "AMAZONIA", -9.951, -56.148, 60, 26, 28, 20, "EM_ANALISE", self.tec2, ""),
            ("mirim", "Sítio Paraguai Mirim", ("Antônio Carlos Ferraz", None, ""), "99900000606",
             "Cáceres", "PANTANAL", -16.118, -57.602, 70, 22, 35, 15, "CADASTRADA", self.tec1, "MT-DEMO-0006"),
        ]
        self.p = {}
        self.agr = {}
        for (chave, nome, (agr_nome, agr_user, assoc), cpf, mun, bioma, lat, lon, total, deg, veg, rest, status, tec, car) in especs:
            a = Agricultor.objects.create(
                usuario=agr_user, nome=agr_nome, cpf_cnpj=cpf, telefone="(65) 90000-0000", email="", municipio=mun, uf="MT",
                associacao=assoc, tipo_produtor="AGRICULTURA_FAMILIAR" if total < 120 else "PEQUENO",
                observacoes="Pessoa fictícia (DEMONSTRAÇÃO). CPF fictício.",
            )
            self.agr[chave] = a
            largura = (total * 10000 * 1.5) ** 0.5
            altura = total * 10000 / largura
            g = geo.retangulo(lat, lon, largura, altura)
            p = Propriedade.objects.create(
                nome=nome, agricultor=a, municipio=mun, uf="MT", bioma=bioma, codigo_car=car, latitude=Decimal(str(lat)), longitude=Decimal(str(lon)),
                geometria=g, area_total_ha=Decimal(total), area_degradada_ha=Decimal(deg), area_vegetacao_ha=Decimal(veg),
                area_restauracao_ha=Decimal(rest), status=status, criado_por=self.admin,
                descricao=f"Propriedade fictícia em {mun} criada para a demonstração. Polígono ilustrativo, não corresponde a imóvel real.",
            )
            p.tecnicos.add(tec)
            self.p[chave] = p
            # zonas: faixas verticais de vegetação, área degradada (com subárea em restauração) e produção
            x0 = -largura / 2
            w_veg = largura * veg / total
            w_deg = largura * deg / total
            w_out = largura - w_veg - w_deg
            ZonaUsoSolo.objects.create(propriedade=p, classe="VEGETACAO", fonte="Delimitação manual (demonstração)",
                                       geometria=geo.retangulo(lat, lon, w_veg, altura, (x0 + w_veg / 2, 0)))
            h_rest = altura * rest / deg
            ZonaUsoSolo.objects.create(propriedade=p, classe="DEGRADADA", fonte="Delimitação manual (demonstração)",
                                       geometria=geo.retangulo(lat, lon, w_deg, altura - h_rest, (x0 + w_veg + w_deg / 2, h_rest / 2)))
            ZonaUsoSolo.objects.create(propriedade=p, classe="RESTAURACAO", fonte="Delimitação manual (demonstração)",
                                       geometria=geo.retangulo(lat, lon, w_deg, h_rest, (x0 + w_veg + w_deg / 2, -(altura - h_rest) / 2)))
            if w_out > 1:
                ZonaUsoSolo.objects.create(propriedade=p, classe="PRODUCAO", fonte="Delimitação manual (demonstração)",
                                           geometria=geo.retangulo(lat, lon, w_out, altura, (largura / 2 - w_out / 2, 0)))
            Documento.objects.create(
                titulo=f"CAR · {nome}" if car else f"Declaração de posse · {nome}", categoria="CAR" if car else "FUNDIARIO",
                arquivo=pdf_demo(f"{'Recibo de inscrição no CAR' if car else 'Declaração de posse'} · {nome}", [f"Município: {mun}/MT", f"Responsável: {agr_nome}", f"Área declarada: {total} ha"]),
                situacao="APROVADO" if status not in ("CADASTRADA", "EM_ANALISE") else "PENDENTE",
                data_documento=date(2025, 8, 1), propriedade=p, confidencial=True, criado_por=self.admin,
            )

        # pendências de documentação da propriedade em análise
        Documento.objects.filter(propriedade=self.p["serraazul"]).update(
            situacao="REJEITADO", descricao="Declaração sem assinatura das confrontações. CAR ainda não inscrito."
        )

        # diagnósticos
        diag = {
            "vereda": ("ALTO", "MEDIO", "Solo arenoso com sinais de compactação por pisoteio e erosão laminar em 8 ha.", "Nascente de vereda protegida parcialmente; buritis remanescentes.", "Cerrado sentido restrito em 45 ha; área degradada com braquiária.", "Pastagem extensiva por 20 anos.", "Fogo recorrente em 2019 e 2021 (relato do agricultor).", "Cercar a APP, controlar braquiária e implantar SAF com espécies frutíferas nativas (baru, pequi, jatobá)."),
            "bomjardim": ("MODERADO", "ALTO", "Latossolo com boa estrutura; pequenas voçorocas na estrada interna.", "Córrego intermitente.", "Cerradão em regeneração.", "Horta e pastagem.", "Sem registro de fogo nos últimos 5 anos.", "Regeneração natural assistida com enriquecimento."),
            "capao": ("MODERADO", "ALTO", "Solo hidromórfico sujeito a inundação sazonal.", "Baía permanente e corixo.", "Mata ciliar e capões preservados.", "Pecuária extensiva tradicional.", "Focos no entorno em anos de seca severa.", "Restaurar capões degradados com espécies tolerantes a alagamento; manter aceiros na seca."),
            "telespires": ("ALTO", "MEDIO", "Argissolo exposto após abandono de lavoura.", "Igarapé com mata ciliar estreita.", "Floresta de transição em 42 ha.", "Lavoura anual até 2021.", "Sem fogo recente.", "SAF com cacau, castanha e mogno; recompor mata ciliar."),
            "serraazul": ("SEVERO", "BAIXO", "Solo exposto e compactado.", "Nascente sem proteção.", "Floresta ombrófila em 28 ha.", "Pastagem degradada.", "Queimada em 2020.", "Regularizar documentação antes do plano; isolar a nascente."),
        }
        for chave, (nivel, pot, solo, agua, veg, uso, fogo, rec) in diag.items():
            DiagnosticoAmbiental.objects.create(
                propriedade=self.p[chave], data=date(2025, 7, 15) if chave != "serraazul" else date(2026, 8, 20),
                responsavel=self.p[chave].tecnicos.first(), nivel_degradacao=nivel, potencial_regeneracao=pot, solo=solo,
                recursos_hidricos=agua, vegetacao_remanescente=veg, historico_uso=uso, historico_fogo=fogo, recomendacoes=rec,
            )

        # planos
        planos = {
            "vereda": ("SAF de frutíferas nativas do Cerrado", "SAF", 30, 2023, 186000, [("Baru", 2400), ("Pequi", 1800), ("Jatobá-do-cerrado", 1500), ("Ipê-amarelo-do-cerrado", 900), ("Embaúba", 1400)]),
            "bomjardim": ("Regeneração assistida com enriquecimento", "ENRIQUECIMENTO", 12, 2024, 54000, [("Aroeira", 900), ("Jatobá-do-cerrado", 700), ("Ingá-de-metro", 800)]),
            "capao": ("Restauração de capões e mata ciliar", "PLANTIO_TOTAL", 35, 2026, 142000, [("Tamboril", 3000), ("Ingá-de-metro", 2500), ("Jatobá-do-cerrado", 1200)]),
            "telespires": ("SAF cacau-castanha com mata ciliar", "SAF", 25, 2024, 168000, [("Cacau", 5000), ("Castanha-do-brasil", 900), ("Mogno", 600), ("Ingá-de-metro", 2200)]),
            "mirim": ("Recomposição de APP", "NUCLEACAO", 15, 2027, 61000, [("Tamboril", 1200), ("Ingá-de-metro", 1000)]),
        }
        self.planos = {}
        for chave, (titulo, modelo, area, ano, custo, especies) in planos.items():
            pl = PlanoRestauracao.objects.create(
                propriedade=self.p[chave], titulo=titulo, modelo=modelo, area_ha=area, objetivo=f"Restaurar {area} ha com geração de renda a partir de espécies nativas produtivas.",
                cronograma="Preparo do solo no fim da seca (set–out); plantio no início das chuvas (nov–jan); manutenção trimestral por 3 anos.",
                data_inicio=date(ano, 10, 1), data_fim=date(ano + 3, 12, 31), custo_estimado=custo,
                status="EM_EXECUCAO" if ano <= 2024 else ("APROVADO" if chave == "capao" else "RASCUNHO"),
            )
            for nome, qtd in especies:
                PlanoEspecie.objects.create(plano=pl, especie=self.esp[nome], quantidade_mudas=qtd)
            self.planos[chave] = pl

        # plantios
        plantios = [
            ("vereda", "2023-11-20", "Baru", 1200, 6), ("vereda", "2023-11-22", "Embaúba", 900, 4), ("vereda", "2023-12-05", "Pequi", 800, 4),
            ("vereda", "2024-12-02", "Jatobá-do-cerrado", 900, 5), ("vereda", "2024-12-10", "Ipê-amarelo-do-cerrado", 600, 3),
            ("vereda", "2025-11-18", "Baru", 900, 3), ("vereda", "2025-11-25", "Pequi", 700, 3),
            ("bomjardim", "2024-11-15", "Aroeira", 600, 4), ("bomjardim", "2024-11-20", "Jatobá-do-cerrado", 500, 3), ("bomjardim", "2025-12-01", "Ingá-de-metro", 600, 2),
            ("telespires", "2024-01-10", "Cacau", 2500, 8), ("telespires", "2024-01-15", "Ingá-de-metro", 1500, 4), ("telespires", "2024-01-20", "Castanha-do-brasil", 400, 3),
            ("telespires", "2025-01-12", "Mogno", 350, 3), ("telespires", "2025-12-08", "Cacau", 1200, 3),
        ]
        for chave, d, esp, qtd, area in plantios:
            Plantio.objects.create(propriedade=self.p[chave], plano=self.planos[chave], especie=self.esp[esp], quantidade=qtd,
                                   data=date.fromisoformat(d), area_ha=Decimal(area), responsavel="Mutirão da associação")

        # atividades
        atividades = [
            ("vereda", "CERCAMENTO", "2023-09-10", "Cercamento de 2,1 km para isolar a APP da vereda."),
            ("vereda", "PREPARO", "2023-10-20", "Roçada da braquiária e coveamento em 6 ha."),
            ("vereda", "ACEIRO", "2024-07-05", "Aceiro de 6 m no limite com a pastagem vizinha."),
            ("vereda", "MANUTENCAO", "2025-03-12", "Coroamento e replantio de 180 mudas mortas."),
            ("vereda", "COLHEITA", "2026-09-02", "Primeira colheita de baru das árvores remanescentes, 120 kg."),
            ("bomjardim", "MANUTENCAO", "2025-02-18", "Controle de formigas e coroamento."),
            ("capao", "CAPACITACAO", "2026-06-10", "Oficina de prevenção de fogo com a brigada comunitária."),
            ("telespires", "IRRIGACAO", "2024-08-15", "Irrigação de salvamento do cacau na estiagem."),
            ("telespires", "MANUTENCAO", "2026-04-20", "Poda de formação do cacau e desbaste do ingá."),
            ("serraazul", "OUTRO", "2026-08-20", "Visita inicial e levantamento documental."),
        ]
        for chave, tipo, d, desc in atividades:
            Atividade.objects.create(propriedade=self.p[chave], tipo=tipo, data=date.fromisoformat(d), descricao=desc, responsavel=self.agr[chave].nome)

    # ------------------------------------------------------------------ monitoramento
    def _monitoramento(self):
        series = {
            # chave: (início, ndvi base, ganho anual na área de restauração)
            "vereda": (date(2023, 8, 1), 0.34, 0.07),
            "bomjardim": (date(2024, 8, 1), 0.42, 0.05),
            "capao": (date(2025, 2, 1), 0.55, 0.0),
            "telespires": (date(2023, 11, 1), 0.38, 0.08),
            "serraazul": (date(2026, 2, 1), 0.46, 0.0),
        }
        for chave, (inicio, base, ganho) in series.items():
            p = self.p[chave]
            d = inicio
            while d <= date(2026, 10, 31):
                anos = (d - inicio).days / 365
                sazonal = -0.08 if d.month in (7, 8, 9) else (0.04 if d.month in (1, 2, 3) else 0)
                rest = min(0.78, base - 0.12 + ganho * anos + sazonal + self.rnd.uniform(-0.02, 0.02))
                media = min(0.82, base + ganho * anos * 0.4 + sazonal + self.rnd.uniform(-0.015, 0.015))
                if chave == "vereda" and d == date(2026, 8, 1):
                    rest -= 0.07  # queda que gerou alerta
                LeituraVegetacao.objects.create(
                    propriedade=p, data=d, ndvi_medio=Decimal(f"{media:.3f}"), ndvi_area_restauracao=Decimal(f"{rest:.3f}"),
                    cobertura_vegetal_pct=Decimal(f"{min(95, max(5, media * 110)):.1f}"), nuvens_pct=Decimal(f"{self.rnd.choice([2, 4, 8, 12, 35]) if d.month in (1, 2) else self.rnd.choice([0, 1, 3, 5]):.1f}"),
                    fonte=FonteDado.DEMONSTRACAO, observacao="Série demonstrativa: não é consulta ao satélite.",
                )
                mes = d.month + 3
                d = date(d.year + (mes - 1) // 12, (mes - 1) % 12 + 1, 1)

        def alerta(chave, tipo, titulo, desc, d, fonte, prioridade, status, dlat=0.0, dlon=0.0, tratamentos=()):
            p = self.p[chave]
            a = Alerta.objects.create(
                propriedade=p, tipo=tipo, titulo=titulo, descricao=desc, data=dt(d, 14), latitude=p.latitude + Decimal(str(dlat)),
                longitude=p.longitude + Decimal(str(dlon)), fonte=fonte, referencia_fonte="Registro demonstrativo", prioridade=prioridade,
                status=status, responsavel=p.tecnicos.first() if status != "NOVO" else None,
            )
            anterior = "NOVO"
            for novo, texto in tratamentos:
                TratamentoAlerta.objects.create(alerta=a, usuario=p.tecnicos.first(), status_anterior=anterior, status_novo=novo, comentario=texto)
                anterior = novo
            return a

        alerta("capao", "FOCO_CALOR", "Possível foco de calor a 1,2 km do limite",
               "Detecção térmica demonstrativa a nordeste da propriedade, em período de estiagem. Não confirma incêndio.",
               date(2026, 9, 14), FonteDado.DEMONSTRACAO, "ALTA", "EM_ACOMPANHAMENTO", 0.009, 0.008,
               [("EM_ACOMPANHAMENTO", "Contato com a agricultora por telefone: fumaça vista na fazenda vizinha. Brigada comunitária avisada; aceiro revisado.")])
        alerta("vereda", "ALTERACAO_COBERTURA", "Queda do NDVI na área em restauração",
               "NDVI da área em restauração caiu 0,07 em relação ao esperado para a estação. Pode ser estresse hídrico, mortalidade de mudas ou manejo.",
               date(2026, 8, 20), FonteDado.DEMONSTRACAO, "MEDIA", "NOVO")
        self.alerta_serra = alerta("serraazul", "VISTORIA", "Vistoria de limites e nascente",
               "Conferir in loco os limites declarados e a situação da nascente antes da aprovação.",
               date(2026, 10, 2), FonteDado.MANUAL, "MEDIA", "NOVO")
        alerta("telespires", "ATENCAO", "Estiagem prolongada: risco elevado de fogo",
               "Mais de 60 dias sem chuva. Recomendado reforçar aceiros e suspender uso de fogo no entorno.",
               date(2025, 8, 25), FonteDado.MANUAL, "MEDIA", "RESOLVIDO",
               tratamentos=[("EM_ACOMPANHAMENTO", "Aceiros reforçados com a associação."), ("RESOLVIDO", "Retorno das chuvas em outubro; nenhuma ocorrência.")])
        alerta("bomjardim", "ATENCAO", "Gado na área em restauração",
               "Relato da agricultora: cerca rompida no limite sul, gado vizinho pisoteando mudas.",
               date(2026, 10, 28), FonteDado.AGRICULTOR, "MEDIA", "EM_ACOMPANHAMENTO",
               tratamentos=[("EM_ACOMPANHAMENTO", "Material para reparo da cerca solicitado ao projeto.")])
        alerta("mirim", "FOCO_CALOR", "Possível foco de calor no entorno",
               "Detecção térmica demonstrativa a 2 km da propriedade.", date(2025, 9, 3), FonteDado.DEMONSTRACAO, "BAIXA", "DESCARTADO", 0.015, -0.012,
               [("DESCARTADO", "Vistoria remota e contato com o proprietário: queima controlada licenciada em propriedade vizinha, sem atingir a área.")])

        visitas = [
            ("vereda", self.tec1, "2025-07-15", "DIAGNOSTICO", "Diagnóstico inicial e definição das parcelas permanentes.", "Instalar 2 parcelas de 500 m²."),
            ("vereda", self.tec1, "2025-10-08", "INVENTARIO", "Primeiro inventário das parcelas P1 e P2.", ""),
            ("vereda", self.tec1, "2026-10-06", "INVENTARIO", "Segundo inventário. Mortalidade baixa; baru com bom crescimento.", "Replantio pontual de pequi."),
            ("bomjardim", self.tec1, "2026-09-12", "INVENTARIO", "Inventário da área enriquecida.", ""),
            ("capao", self.tec1, "2026-09-16", "OCORRENCIA", "Verificação do possível foco: fumaça na vizinha, sem fogo na área.", "Manter aceiro limpo até as chuvas."),
            ("telespires", self.tec2, "2025-11-04", "INVENTARIO", "Primeiro inventário do SAF.", ""),
            ("telespires", self.tec2, "2026-10-14", "INVENTARIO", "Segundo inventário do SAF. Cacau em produção inicial.", "Adubação de cobertura."),
            ("serraazul", self.tec2, "2026-08-20", "DIAGNOSTICO", "Levantamento inicial: nascente desprotegida, documentação incompleta.", "Regularizar CAR."),
        ]
        for chave, tec, d, obj, obs, rec in visitas:
            VisitaTecnica.objects.create(propriedade=self.p[chave], tecnico=tec, data=date.fromisoformat(d), objetivo=obj, observacoes=obs, recomendacoes=rec)

    # ------------------------------------------------------------------ carbono
    def _carbono(self):
        def inventario(chave, d, tecnico, especies, n_por_parcela, crescimento, base=None, area_rep=None):
            p = self.p[chave]
            inv = Inventario.objects.create(
                propriedade=p, data=date.fromisoformat(d), responsavel=tecnico, metodologia=self.met, numero_parcelas=2,
                area_amostrada_ha=Decimal("0.1000"), area_representada_ha=Decimal(area_rep or p.area_plantada_ha),
                observacoes="Parcelas permanentes de 500 m² (demonstração).",
            )
            arvores = []
            if base is None:
                for parcela in ("P1", "P2"):
                    for i in range(n_por_parcela):
                        esp = self.rnd.choice(especies)
                        dap = self.rnd.uniform(*crescimento["dap"])
                        h = self.rnd.uniform(*crescimento["h"])
                        arvores.append((parcela, f"{parcela}-{i + 1:03d}", esp, dap, h, self.rnd.random() > 0.05))
            else:
                for (parcela, plaq, esp, dap, h, viva) in base:
                    viva2 = viva and self.rnd.random() > 0.03
                    arvores.append((parcela, plaq, esp, dap + self.rnd.uniform(*crescimento["dap"]), h + self.rnd.uniform(*crescimento["h"]), viva2))
            for parcela, plaq, esp, dap, h, viva in arvores:
                MedicaoArvore.objects.create(inventario=inv, especie=self.esp[esp], parcela=parcela, plaqueta=plaq,
                                             dap_cm=Decimal(f"{dap:.1f}"), altura_m=Decimal(f"{h:.1f}"), viva=viva)
            gerar_estimativa(inv, usuario=tecnico)
            return arvores

        b = inventario("vereda", "2025-10-08", self.tec1, ["Baru", "Baru", "Embaúba", "Pequi", "Jatobá-do-cerrado", "Ipê-amarelo-do-cerrado"], 22,
                       {"dap": (2.5, 7.5), "h": (1.8, 4.5)}, area_rep=Decimal("22"))
        inventario("vereda", "2026-10-06", self.tec1, None, 0, {"dap": (0.8, 2.6), "h": (0.4, 1.3)}, base=b, area_rep=Decimal("28"))
        b = inventario("telespires", "2025-11-04", self.tec2, ["Cacau", "Cacau", "Ingá-de-metro", "Castanha-do-brasil", "Mogno"], 24,
                       {"dap": (2.0, 8.0), "h": (1.5, 5.0)}, area_rep=Decimal("18"))
        inventario("telespires", "2026-10-14", self.tec2, None, 0, {"dap": (0.9, 3.0), "h": (0.5, 1.6)}, base=b, area_rep=Decimal("21"))
        inventario("bomjardim", "2026-09-12", self.tec1, ["Aroeira", "Jatobá-do-cerrado", "Ingá-de-metro"], 18, {"dap": (1.5, 5.5), "h": (1.2, 3.5)}, area_rep=Decimal("9"))

    # ------------------------------------------------------------------ financiamento
    def _financiamento(self):
        self.inst = {
            "fundacao": Instituicao.objects.create(nome="Fundação Vereda Viva", tipo="FUNDACAO", responsavel="Carla Menezes", email="contato@exemplo.org", telefone="(65) 3000-0000",
                                                   descricao="Fundação fictícia (DEMONSTRAÇÃO) dedicada à conservação do Cerrado e do Pantanal."),
            "cooperativa": Instituicao.objects.create(nome="Cooperativa de Crédito Raiz Forte", tipo="BANCO", responsavel="Paulo Henrique Lacerda", email="credito@exemplo.org",
                                                      descricao="Cooperativa de crédito fictícia (DEMONSTRAÇÃO). Linhas de crédito rural contratadas fora da plataforma."),
            "empresa": Instituicao.objects.create(nome="Horizonte Agroalimentos S.A.", tipo="EMPRESA", responsavel="Luciana Prado", email="esg@exemplo.org",
                                                  descricao="Empresa fictícia (DEMONSTRAÇÃO) com programa de patrocínio ESG em cadeias do Cerrado."),
        }
        self._usuario("investidor", "Carla", "Menezes", Perfil.INVESTIDOR, instituicao=self.inst["fundacao"], cargo="Gerente de programas")
        self._usuario("investidor2", "Paulo Henrique", "Lacerda", Perfil.INVESTIDOR, instituicao=self.inst["cooperativa"], cargo="Gerente de crédito rural")

        def projeto(nome, resumo, desc, obj, props, valor, inicio, prazo, status, area, mudas, itens):
            pr = ProjetoRestauracao.objects.create(
                nome=nome, resumo=resumo, descricao=desc, objetivo=obj, valor_solicitado=Decimal(valor), data_inicio=inicio, prazo=prazo,
                status=status, publicado=True, meta_area_ha=Decimal(area), meta_mudas=mudas,
            )
            pr.propriedades.set([self.p[c] for c in props])
            for fin, descricao, v in itens:
                ItemPlanoAplicacao.objects.create(projeto=pr, finalidade=fin, descricao=descricao, valor_previsto=Decimal(v))
            return pr

        self.pr_a = projeto(
            "Corredor Verde Chapada–Cuiabá",
            "SAF de frutíferas nativas e regeneração assistida em duas propriedades familiares do Cerrado.",
            "Conecta fragmentos de Cerrado entre a Chapada dos Guimarães e a baixada cuiabana com sistemas agroflorestais de baru, pequi e jatobá, "
            "que geram renda com frutos e castanhas enquanto recuperam a cobertura vegetal.",
            "Financiar mudas, preparo do solo, cercamento, assistência técnica e monitoramento de 42 ha em restauração produtiva.",
            ["vereda", "bomjardim"], 420000, date(2023, 9, 1), date(2027, 12, 31), "EM_EXECUCAO", 42, 12500,
            [("MUDAS", "Mudas nativas e frutíferas", 110000), ("SOLO", "Preparo do solo e controle de braquiária", 70000),
             ("EQUIPAMENTOS", "Cercas, ferramentas e caixa d'água", 60000), ("ASSISTENCIA", "Assistência técnica por 4 anos", 90000),
             ("MONITORAMENTO", "Inventários e monitoramento", 40000), ("CERTIFICACAO", "Preparação documental para certificação", 50000)],
        )
        self.pr_b = projeto(
            "Agroflorestas do Teles Pires e Alta Floresta",
            "SAF de cacau e castanha com recomposição de mata ciliar na transição Amazônia-Cerrado.",
            "Implanta sistemas agroflorestais em áreas de lavoura abandonada e pastagem degradada no norte de Mato Grosso, combinando cacau, "
            "castanha-do-brasil e espécies madeireiras nativas.",
            "Financiar a implantação de 45 ha de SAF, irrigação de salvamento e assistência técnica.",
            ["telespires", "serraazul"], 380000, date(2023, 11, 1), date(2027, 6, 30), "EM_EXECUCAO", 45, 14000,
            [("SAF", "Implantação de SAF", 160000), ("MUDAS", "Mudas de cacau clonal e nativas", 80000), ("INSUMOS", "Adubos e calcário", 50000),
             ("ASSISTENCIA", "Assistência técnica", 60000), ("MONITORAMENTO", "Monitoramento e inventários", 30000)],
        )
        self.pr_c = projeto(
            "Recuperação de Capões e Matas Ciliares do Pantanal",
            "Restauração de capões e matas ciliares degradados em propriedades tradicionais do Pantanal mato-grossense.",
            "Recupera capões de mata e margens de corixos em Poconé e Cáceres com espécies tolerantes ao alagamento, e fortalece a prevenção "
            "de incêndios com aceiros e brigadas comunitárias.",
            "Financiar mudas, plantio, aceiros e capacitação de brigadas em 50 ha.",
            ["capao", "mirim"], 260000, date(2026, 10, 1), date(2029, 3, 31), "CAPTANDO", 50, 8900,
            [("MUDAS", "Mudas nativas do Pantanal", 70000), ("RECUPERACAO", "Plantio e recuperação de áreas", 90000),
             ("EQUIPAMENTOS", "Equipamentos de brigada e aceiros", 45000), ("ASSISTENCIA", "Assistência técnica e capacitação", 55000)],
        )

        aportes = [
            (self.pr_a, "fundacao", None, 150000, "2023-09-15", "GERAL", "DOACAO", "Termo de doação TD-DEMO-01"),
            (self.pr_a, "empresa", "vereda", 80000, "2024-05-10", "MUDAS", "PATROCINIO", "Contrato de patrocínio CP-DEMO-07"),
            (self.pr_a, "empresa", None, 40000, "2025-06-02", "MONITORAMENTO", "PATROCINIO", "Aditivo CP-DEMO-07/1"),
            (self.pr_b, "cooperativa", "telespires", 100000, "2023-12-05", "SAF", "CREDITO", "Cédula rural (externa) CR-DEMO-114"),
            (self.pr_b, "fundacao", None, 60000, "2025-03-20", "ASSISTENCIA", "DOACAO", "Termo de doação TD-DEMO-04"),
        ]
        for pr, inst, prop, valor, d, fin, mod, ref in aportes:
            Aporte.objects.create(instituicao=self.inst[inst], projeto=pr, propriedade=self.p[prop] if prop else None, valor=Decimal(valor),
                                  data=date.fromisoformat(d), finalidade=fin, modalidade=mod, referencia_contrato=ref, criado_por=self.admin)

        desembolsos = [
            (self.pr_a, "vereda", "EQUIPAMENTOS", "Cercamento da APP (2,1 km)", 21500, "2023-09-25", "Casa do Campo Materiais (fictícia)"),
            (self.pr_a, "vereda", "SOLO", "Roçada e coveamento 6 ha", 14800, "2023-10-22", "Mutirão da associação"),
            (self.pr_a, "vereda", "MUDAS", "Mudas safra 2023/24 (2.900)", 26100, "2023-11-10", "Viveiro Comunitário Quilombo (fictício)"),
            (self.pr_a, "vereda", "ASSISTENCIA", "Assistência técnica 2024", 22000, "2024-02-01", "Técnica responsável"),
            (self.pr_a, "vereda", "MUDAS", "Mudas safra 2024/25 (1.500)", 15000, "2024-11-20", "Viveiro Comunitário Quilombo (fictício)"),
            (self.pr_a, "bomjardim", "MUDAS", "Mudas para enriquecimento (1.100)", 11000, "2024-11-05", "Viveiro Comunitário Quilombo (fictício)"),
            (self.pr_a, "bomjardim", "SOLO", "Contenção de voçorocas", 9800, "2024-09-18", "Mutirão da associação"),
            (self.pr_a, None, "MONITORAMENTO", "Inventários 2025 e 2026", 12000, "2026-10-10", "Técnica responsável"),
            (self.pr_a, None, "ASSISTENCIA", "Assistência técnica 2025–2026", 30000, "2025-02-01", "Técnica responsável"),
            (self.pr_a, "vereda", "MUDAS", "Mudas safra 2025/26 (1.600)", 17600, "2025-11-05", "Viveiro Comunitário Quilombo (fictício)"),
            (self.pr_b, "telespires", "SAF", "Implantação SAF 8 ha", 48000, "2024-01-05", "Associação Agroflorestal (fictícia)"),
            (self.pr_b, "telespires", "MUDAS", "Mudas de cacau clonal (2.500)", 22500, "2023-12-20", "Viveiro Norte Verde (fictício)"),
            (self.pr_b, "telespires", "INSUMOS", "Calcário e adubação", 9800, "2024-02-10", "Agropecuária Teles Pires (fictícia)"),
            (self.pr_b, "telespires", "ASSISTENCIA", "Assistência técnica 2024–2025", 14700, "2024-03-01", "Técnico responsável"),
        ]
        for pr, prop, fin, desc, valor, d, fav in desembolsos:
            doc = Documento.objects.create(
                titulo=f"Comprovante · {desc}", categoria="COMPROVANTE", projeto_restauracao=pr, data_documento=date.fromisoformat(d),
                arquivo=pdf_demo(f"Comprovante de despesa · {desc}", [f"Projeto: {pr.nome}", f"Valor: R$ {valor:,.2f}", f"Favorecido: {fav}"]),
                situacao="APROVADO", criado_por=self.admin,
            )
            Desembolso.objects.create(projeto=pr, propriedade=self.p[prop] if prop else None, finalidade=fin, descricao=desc, valor=Decimal(valor),
                                      data=date.fromisoformat(d), favorecido=fav, comprovante=doc, criado_por=self.admin)

        marcos = [
            (self.pr_a, "2023-09-15", "Início do projeto", "Assinatura dos termos com a fundação e a associação."),
            (self.pr_a, "2023-12-05", "Primeiro plantio concluído", "2.900 mudas plantadas em 14 ha no Sítio Vereda Nova."),
            (self.pr_a, "2025-10-08", "Primeiro inventário de campo", "Parcelas permanentes instaladas e medidas."),
            (self.pr_a, "2026-09-02", "Primeira colheita de baru", "Renda inicial para a família a partir das árvores remanescentes."),
            (self.pr_b, "2024-01-20", "SAF implantado", "8 ha de cacau, ingá e castanha no Recanto do Teles Pires."),
            (self.pr_b, "2026-08-20", "Lote 14 em análise", "Documentação fundiária com pendências; plano aguarda regularização."),
            (self.pr_c, "2026-10-01", "Projeto publicado", "Aberto ao registro de apoio das instituições parceiras."),
        ]
        for pr, d, t, desc in marcos:
            MarcoExecucao.objects.create(projeto=pr, data=date.fromisoformat(d), titulo=t, descricao=desc)

    # ------------------------------------------------------------------ mercado de carbono
    def _mercado(self):
        vcs = PadraoCertificacao.objects.create(
            nome="Verra VCS", organizacao="Verra", site="https://verra.org", permite_agrupamento=True,
            descricao="Verified Carbon Standard, programa de certificação de reduções e remoções de emissões mantido pela Verra.",
            observacoes="CONFERIR: o VCS prevê projetos agrupados (grouped projects). Conferir as regras e a metodologia vigentes de florestamento/restauração antes de estruturar.",
            demonstrativo=False,
        )
        pv = PadraoCertificacao.objects.create(
            nome="Plan Vivo", organizacao="Plan Vivo Foundation", site="https://www.planvivo.org", permite_agrupamento=True,
            descricao="Padrão voltado a projetos de pequenos produtores e comunidades, com ênfase em repartição de benefícios.",
            observacoes="CONFERIR: versão vigente do padrão (PV Climate) e requisitos de repartição de benefícios.",
            demonstrativo=False,
        )
        EntidadeAuditora.objects.create(
            nome="Auditora Exemplo Ltda. (fictícia)",
            acreditacoes="DEMONSTRAÇÃO: entidade fictícia. Em uso real, informar a acreditação e o link da lista oficial de auditoras do padrão.",
            contato="auditoria@exemplo.org",
        )

        def registrar_etapas(pc, etapas):
            for etapa, d, obs in etapas:
                RegistroEtapa.objects.create(projeto=pc, etapa=etapa, data=date.fromisoformat(d), responsavel=self.admin, observacao=obs)

        def doc(pc, titulo, categoria, situacao="APROVADO", confidencial=False):
            return Documento.objects.create(titulo=titulo, categoria=categoria, projeto_carbono=pc, situacao=situacao, confidencial=confidencial,
                                            arquivo=pdf_demo(titulo, [f"Projeto: {pc.nome}"]), criado_por=self.admin, data_documento=date(2026, 5, 1))

        # Projeto 1: em preparação para certificação (etapa 3)
        pc1 = ProjetoCarbono.objects.create(
            nome="Carbono Corredor Verde Chapada–Cuiabá", padrao=vcs, metodologia=self.met, projeto_restauracao=self.pr_a,
            descricao="Estruturação de projeto agrupado de remoção de carbono por restauração produtiva nas propriedades do Corredor Verde.",
            etapa=Etapa.DOCUMENTACAO, elegibilidade="ELEGIVEL", responsavel=self.admin, duracao_anos=30,
            analise_elegibilidade="Análise preliminar interna: áreas degradadas há mais de 10 anos (relato e diagnóstico), sem supressão de vegetação nativa recente, "
                                  "documentação fundiária regular. Elegibilidade definitiva a confirmar na validação independente.",
        )
        pc1.propriedades.set([self.p["vereda"], self.p["bomjardim"]])
        criar_checklist_padrao(pc1)
        registrar_etapas(pc1, [(1, "2025-11-10", "Projeto cadastrado."), (2, "2026-02-15", "Análise de elegibilidade iniciada."),
                               (3, "2026-05-20", "Elegibilidade preliminar positiva; documentação em preparação.")])
        conferidos = {
            "Comprovação de posse ou propriedade de cada área": doc(pc1, "Matrículas e declarações de posse (consolidado)", "FUNDIARIO", confidencial=True),
            "CAR ativo de cada propriedade": doc(pc1, "Recibos do CAR das propriedades", "CAR"),
            "Histórico de uso do solo da área (imagens e declarações), conforme exigência do padrão": doc(pc1, "Histórico de uso do solo 2010–2025", "TECNICO"),
            "Consentimento livre, prévio e informado dos participantes": None,
            "Plano de monitoramento (parcelas, frequência, responsáveis)": doc(pc1, "Plano de monitoramento v0.3", "TECNICO", situacao="PENDENTE"),
        }
        for item in pc1.checklist.all():
            if item.descricao in conferidos:
                d = conferidos[item.descricao]
                if d is None:
                    item.status = ItemChecklist.Status.PENDENTE
                    item.observacao = "Falta o termo da Chácara Bom Jardim."
                elif d.situacao == "PENDENTE":
                    item.status, item.documento = ItemChecklist.Status.ENVIADO, d
                else:
                    item.status, item.documento = ItemChecklist.Status.APROVADO, d
                item.save()
        ContratoCarbono.objects.create(
            projeto=pc1, propriedade=self.p["vereda"], titular_direitos="Agricultor, com cessão ao projeto agrupado dos direitos de comercialização",
            percentual_agricultor=Decimal("60"), status="ASSINADO", data_assinatura=date(2026, 6, 10), vigencia_ate=date(2056, 6, 10),
            documento=doc(pc1, "Contrato de direitos de carbono · Sítio Vereda Nova", "CONTRATO", confidencial=True),
        )
        ContratoCarbono.objects.create(
            projeto=pc1, propriedade=self.p["bomjardim"], titular_direitos="Agricultora, com cessão ao projeto agrupado dos direitos de comercialização",
            percentual_agricultor=Decimal("60"), status="EM_NEGOCIACAO", observacoes="Minuta em revisão pela assessoria jurídica da cooperativa.",
        )
        Consentimento.objects.create(projeto=pc1, agricultor=self.agr["vereda"], tipo="CLPI", status="VIGENTE", data=date(2026, 6, 10),
                                     documento=doc(pc1, "Termo de consentimento · José Aparecido Moraes", "CONSENTIMENTO", confidencial=True))
        Consentimento.objects.create(projeto=pc1, agricultor=self.agr["bomjardim"], tipo="CLPI", status="PENDENTE")

        # Projeto 2: documentação pendente (etapa 2)
        pc2 = ProjetoCarbono.objects.create(
            nome="Carbono Agroflorestal Teles Pires", padrao=pv, metodologia=self.met, projeto_restauracao=self.pr_b,
            descricao="Projeto de pequenos produtores com SAF de cacau e castanha no norte de Mato Grosso.",
            etapa=Etapa.ELEGIBILIDADE, elegibilidade="EM_ANALISE", responsavel=self.admin, duracao_anos=25,
            analise_elegibilidade="Pendências: o Lote 14 ainda não tem CAR inscrito e a declaração de posse está incompleta.",
        )
        pc2.propriedades.set([self.p["telespires"], self.p["serraazul"]])
        criar_checklist_padrao(pc2)
        registrar_etapas(pc2, [(1, "2026-03-05", "Projeto cadastrado."), (2, "2026-08-25", "Análise de elegibilidade com pendências documentais.")])
        for item in pc2.checklist.all():
            if item.descricao.startswith("Comprovação de posse"):
                item.status = ItemChecklist.Status.REJEITADO
                item.documento = doc(pc2, "Declarações de posse (Lote 14 incompleta)", "FUNDIARIO", situacao="REJEITADO", confidencial=True)
                item.observacao = "Declaração do Lote 14 sem assinatura das confrontações."
                item.save()
            elif item.descricao.startswith("CAR ativo"):
                item.status = ItemChecklist.Status.PENDENTE
                item.observacao = "Lote 14 sem inscrição no CAR."
                item.save()

    # ------------------------------------------------------------------ notificações
    def _notificacoes(self):
        Notificacao.objects.create(usuario=self.admin, titulo="Alerta: Queda do NDVI na área em restauração", texto="Sítio Vereda Nova · Alteração na cobertura vegetal",
                                   link=f"/monitoramento/alertas/{Alerta.objects.get(titulo__startswith='Queda').pk}/")
        Notificacao.objects.create(usuario=self.admin, titulo="Ocorrência registrada pela agricultora", texto="Chácara Bom Jardim · Gado na área em restauração",
                                   link=f"/monitoramento/alertas/{Alerta.objects.get(titulo__startswith='Gado').pk}/")
        Notificacao.objects.create(usuario=self.u_agr1, titulo="Inventário de outubro registrado", texto="Estimativa de carbono atualizada (ESTIMADO).",
                                   link=f"/propriedades/{self.p['vereda'].pk}/?aba=carbono")
        investidor = Usuario.objects.get(username="investidor")
        Notificacao.objects.create(usuario=investidor, titulo="Nova oportunidade publicada", texto="Recuperação de Capões e Matas Ciliares do Pantanal",
                                   link=f"/financiamento/{self.pr_c.pk}/")
        Notificacao.objects.create(usuario=self.tec2, titulo="Vistoria pendente", texto="Lote 14 · Gleba Serra Azul", link=f"/monitoramento/alertas/{self.alerta_serra.pk}/")
