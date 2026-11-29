"""Montagem dos relatórios em PDF (reportlab, sem dependências de sistema)."""
from io import BytesIO

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape as _escape_xml

SUBSTITUICOES = {"₂": "2", "→": "->", "≤": "<=", "≥": ">="}


def escape(texto):
    """Escapa XML e troca caracteres que a fonte Helvetica padrão não desenha."""
    texto = _escape_xml(str(texto))
    for de, para in SUBSTITUICOES.items():
        texto = texto.replace(de, para)
    return texto

FLORESTA = colors.HexColor("#22603f")
FLORESTA_ESCURO = colors.HexColor("#0f2e22")
LIMA = colors.HexColor("#b9d531")
BORDA = colors.HexColor("#dfe3da")
FUNDO = colors.HexColor("#f3f6f1")
MUDO = colors.HexColor("#68756e")
DEMO = colors.HexColor("#8a5a00")
DEMO_FUNDO = colors.HexColor("#fff4d6")

NATUREZAS = {
    "ESTIMADO": "ESTIMADO: resultado preliminar calculado pela plataforma. Não é crédito de carbono.",
    "VERIFICADO": "VERIFICADO: confirmado em relatório de verificação de entidade independente.",
    "EMITIDO": "EMITIDO: crédito emitido e registrado oficialmente, com evidência documental.",
    "COMERCIALIZADO": "COMERCIALIZADO: venda, transferência ou aposentadoria registrada com comprovante.",
    "REGISTRO": "REGISTRO: informação cadastral ou de campo registrada por usuário identificado.",
    "FINANCEIRO": "FINANCEIRO: registro de apoio e aplicação. A plataforma não movimenta recursos.",
}


def _fmt(valor, casas=2):
    if valor is None or valor == "":
        return "—"
    try:
        texto = f"{float(valor):,.{casas}f}"
    except (TypeError, ValueError):
        return str(valor)
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


def brl(valor):
    return "—" if valor is None else f"R$ {_fmt(valor, 2)}"


def num(valor, casas=0):
    return _fmt(valor, casas)


def data(d, formato="%d/%m/%Y"):
    return d.strftime(formato) if d else "—"


class RelatorioPDF:
    def __init__(self, titulo, identificacao, naturezas=("REGISTRO",), demonstrativo=False, usuario=None):
        self.titulo = titulo
        self.identificacao = identificacao
        self.naturezas = naturezas
        self.demonstrativo = demonstrativo
        self.usuario = usuario
        self.emitido = timezone.localtime()
        self.historia = []
        base = getSampleStyleSheet()
        self.e = {
            "titulo": ParagraphStyle("t", parent=base["Title"], fontName="Helvetica-Bold", fontSize=17, leading=21, textColor=FLORESTA_ESCURO, alignment=TA_LEFT, spaceAfter=2),
            "sub": ParagraphStyle("s", parent=base["Normal"], fontName="Helvetica", fontSize=9.5, leading=13, textColor=MUDO),
            "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=FLORESTA, spaceBefore=12, spaceAfter=6),
            "p": ParagraphStyle("p", parent=base["Normal"], fontName="Helvetica", fontSize=9, leading=12.5, textColor=colors.HexColor("#18241e")),
            "pm": ParagraphStyle("pm", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=11, textColor=MUDO),
            "cel": ParagraphStyle("c", parent=base["Normal"], fontName="Helvetica", fontSize=8, leading=10.5),
            "celb": ParagraphStyle("cb", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=8, leading=10.5, textColor=MUDO),
        }
        self._cabecalho()

    # ------------------------------------------------------------------ blocos
    def _cabecalho(self):
        self.historia.append(Paragraph("RESTAURA+ · PLATAFORMA DE RESTAURAÇÃO PRODUTIVA", ParagraphStyle("k", fontName="Helvetica-Bold", fontSize=7.5, textColor=FLORESTA, leading=10)))
        self.historia.append(Spacer(1, 3))
        self.historia.append(Paragraph(escape(self.titulo), self.e["titulo"]))
        self.historia.append(Paragraph(escape(self.identificacao), self.e["sub"]))
        self.historia.append(Spacer(1, 6))
        linhas = [[Paragraph("<b>Data de emissão</b>", self.e["cel"]), Paragraph(self.emitido.strftime("%d/%m/%Y %H:%M"), self.e["cel"]),
                   Paragraph("<b>Emitido por</b>", self.e["cel"]), Paragraph(escape(str(self.usuario or "—")), self.e["cel"])]]
        t = Table(linhas, colWidths=[28 * mm, 52 * mm, 24 * mm, 70 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), FUNDO), ("BOX", (0, 0), (-1, -1), 0.5, BORDA), ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4)]))
        self.historia.append(t)
        self.historia.append(Spacer(1, 6))
        texto = "<b>Natureza dos dados deste relatório.</b> " + " ".join(escape(NATUREZAS[n]) for n in self.naturezas if n in NATUREZAS)
        self.aviso(texto, fundo=colors.white)
        if self.demonstrativo:
            self.aviso("<b>DADOS DEMONSTRATIVOS.</b> Este relatório contém dados fictícios criados para demonstração. Não representam propriedades, pessoas ou resultados reais.", fundo=DEMO_FUNDO, cor=DEMO)

    def secao(self, titulo):
        self.historia.append(Paragraph(escape(titulo), self.e["h2"]))

    def paragrafo(self, texto, mudo=False):
        self.historia.append(Paragraph(escape(str(texto or "—")).replace("\n", "<br/>"), self.e["pm" if mudo else "p"]))
        self.historia.append(Spacer(1, 3))

    def aviso(self, html, fundo=FUNDO, cor=None):
        estilo = ParagraphStyle("a", parent=self.e["p"], textColor=cor or self.e["p"].textColor)
        for de, para in SUBSTITUICOES.items():
            html = html.replace(de, para)
        t = Table([[Paragraph(html, estilo)]], colWidths=[174 * mm])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), fundo), ("BOX", (0, 0), (-1, -1), 0.5, BORDA), ("LEFTPADDING", (0, 0), (-1, -1), 7), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        self.historia.append(t)
        self.historia.append(Spacer(1, 5))

    def dados(self, pares, colunas=2):
        """Pares (rótulo, valor) em grade."""
        celulas = []
        linha = []
        for rotulo, valor in pares:
            linha += [Paragraph(escape(rotulo), self.e["celb"]), Paragraph(escape(str(valor if valor not in (None, "") else "—")).replace("\n", "<br/>"), self.e["cel"])]
            if len(linha) == colunas * 2:
                celulas.append(linha)
                linha = []
        if linha:
            linha += [""] * (colunas * 2 - len(linha))
            celulas.append(linha)
        if not celulas:
            return
        largura = 174 * mm / colunas
        t = Table(celulas, colWidths=[largura * 0.38, largura * 0.62] * colunas)
        t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.3, BORDA), ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]))
        self.historia.append(t)
        self.historia.append(Spacer(1, 4))

    def tabela(self, cabecalho, linhas, larguras=None, direita=(), total=None):
        if not linhas:
            self.paragrafo("Nenhum registro.", mudo=True)
            return
        corpo = [[Paragraph(f"<b>{escape(c)}</b>", self.e["cel"]) for c in cabecalho]]
        for l in linhas:
            corpo.append([Paragraph(escape(str(v if v not in (None, "") else "—")), self.e["cel"]) for v in l])
        if total:
            corpo.append([Paragraph(f"<b>{escape(str(v))}</b>", self.e["cel"]) for v in total])
        if larguras:
            larguras = [w * mm for w in larguras]
        t = Table(corpo, colWidths=larguras, repeatRows=1)
        estilo = [
            ("BACKGROUND", (0, 0), (-1, 0), FUNDO), ("LINEBELOW", (0, 0), (-1, 0), 0.6, FLORESTA),
            ("LINEBELOW", (0, 1), (-1, -1), 0.3, BORDA), ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
        ]
        if total:
            estilo += [("BACKGROUND", (0, -1), (-1, -1), FUNDO), ("LINEABOVE", (0, -1), (-1, -1), 0.6, FLORESTA)]
        t.setStyle(TableStyle(estilo))
        self.historia.append(t)
        self.historia.append(Spacer(1, 6))

    def manter_junto(self, n):
        """Agrupa os últimos n elementos para não quebrar entre páginas."""
        bloco = self.historia[-n:]
        del self.historia[-n:]
        self.historia.append(KeepTogether(bloco))

    # ------------------------------------------------------------------ saída
    def _rodape(self, canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(BORDA)
        canvas.line(18 * mm, 14 * mm, 192 * mm, 14 * mm)
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUDO)
        canvas.drawString(18 * mm, 10 * mm, escape(f"Restaura+ · {self.titulo} · emitido em {self.emitido:%d/%m/%Y %H:%M}"))
        canvas.drawRightString(192 * mm, 10 * mm, f"Página {doc.page}")
        if self.demonstrativo:
            canvas.setFillColor(DEMO)
            canvas.setFont("Helvetica-Bold", 7)
            canvas.drawCentredString(105 * mm, 6 * mm, "CONTÉM DADOS DEMONSTRATIVOS (FICTÍCIOS)")
        canvas.setFillColor(FLORESTA)
        canvas.rect(0, 293 * mm, 210 * mm, 4 * mm, stroke=0, fill=1)
        canvas.restoreState()

    def gerar(self):
        self.historia.append(Spacer(1, 10))
        self.paragrafo(
            "A Restaura+ é uma ferramenta de gestão e registro. Não é certificadora, não intermedeia investimentos e não promete "
            "retorno financeiro. Validação e verificação de resultados de carbono cabem a entidades independentes qualificadas.",
            mudo=True,
        )
        buffer = BytesIO()
        doc = SimpleDocTemplate(buffer, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=20 * mm,
                                title=self.titulo, author="Restaura+", subject=self.identificacao)
        doc.build(self.historia, onFirstPage=self._rodape, onLaterPages=self._rodape)
        return buffer.getvalue()
