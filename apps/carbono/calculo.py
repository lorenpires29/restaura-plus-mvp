"""Estimativa preliminar de carbono a partir do inventário de campo.

Passos (os coeficientes vêm da Metodologia cadastrada):
1. Biomassa acima do solo por árvore (kg):  AGB = a · (ρ · D² · H) ^ b
   ρ = densidade da madeira (g/cm³), D = DAP (cm), H = altura (m).
   Com a = 0,0673 e b = 0,976, é a equação pantropical de Chave et al. (2014).
2. Biomassa por hectare = Σ AGB das árvores vivas / área amostrada.
3. Estoque (tCO₂e) = biomassa (t/ha) × área representada × fração de carbono × (44/12).
4. Remoção estimada = estoque atual − estoque do inventário anterior da mesma propriedade.

Regras de honestidade:
- Árvore sem densidade da madeira cadastrada fica de fora; a estimativa vira PARCIAL.
- Sem árvores válidas ou sem área amostrada, a estimativa é INDISPONÍVEL.
- Sem inventário anterior, a remoção fica indisponível (não se presume linha de base zero).
- Considera só biomassa acima do solo. Raízes, solo, serapilheira e madeira morta ficam fora.
"""
from decimal import ROUND_HALF_UP, Decimal

from django.db import transaction

from .models import EstimativaCarbono, Inventario


def _q(valor, casas="0.01"):
    return Decimal(valor).quantize(Decimal(casas), rounding=ROUND_HALF_UP)


def biomassa_arvore_kg(densidade, dap_cm, altura_m, a, b):
    produto = float(densidade) * float(dap_cm) ** 2 * float(altura_m)
    return Decimal(str(float(a) * produto ** float(b)))


def calcular(inventario: Inventario) -> dict:
    met = inventario.metodologia
    a, b = met.parametro("a"), met.parametro("b")
    fc, razao = met.parametro("fracao_carbono"), met.parametro("razao_co2_c")
    resultado = {
        "situacao": EstimativaCarbono.Situacao.INDISPONIVEL,
        "biomassa_t_ha": None,
        "estoque_tco2e": None,
        "arvores_consideradas": 0,
        "arvores_excluidas": 0,
        "mensagens": [],
        "memoria": {"metodologia": met.codigo, "parametros": met.parametros, "arvores": []},
    }
    if None in (a, b, fc, razao):
        resultado["mensagens"].append("Metodologia sem todos os parâmetros. Cálculo não realizado.")
        return resultado

    soma_kg = Decimal("0")
    sem_densidade = {}
    for m in inventario.medicoes.select_related("especie").filter(viva=True):
        if m.especie.densidade_madeira is None:
            resultado["arvores_excluidas"] += 1
            sem_densidade[m.especie.nome_popular] = sem_densidade.get(m.especie.nome_popular, 0) + 1
            continue
        kg = biomassa_arvore_kg(m.especie.densidade_madeira, m.dap_cm, m.altura_m, a, b)
        soma_kg += kg
        resultado["arvores_consideradas"] += 1
        resultado["memoria"]["arvores"].append(
            {"plaqueta": m.plaqueta, "especie": m.especie.nome_cientifico, "rho": str(m.especie.densidade_madeira),
             "dap_cm": str(m.dap_cm), "altura_m": str(m.altura_m), "agb_kg": str(_q(kg, "0.001"))}
        )

    if sem_densidade:
        lista = ", ".join(f"{nome} ({n})" for nome, n in sem_densidade.items())
        resultado["mensagens"].append(f"Árvores sem densidade da madeira cadastrada, fora do cálculo: {lista}.")

    if resultado["arvores_consideradas"] == 0:
        resultado["mensagens"].append("Nenhuma árvore viva com dados completos. Estimativa indisponível.")
        return resultado
    if not inventario.area_amostrada_ha:
        resultado["mensagens"].append("Área amostrada não informada. Estimativa indisponível.")
        return resultado

    biomassa_t_ha = soma_kg / Decimal("1000") / inventario.area_amostrada_ha
    estoque = biomassa_t_ha * inventario.area_representada_ha * fc * razao
    resultado.update(
        situacao=EstimativaCarbono.Situacao.PARCIAL if sem_densidade else EstimativaCarbono.Situacao.PRELIMINAR,
        biomassa_t_ha=_q(biomassa_t_ha, "0.001"),
        estoque_tco2e=_q(estoque),
    )
    resultado["memoria"].update(
        soma_agb_kg=str(_q(soma_kg, "0.001")),
        area_amostrada_ha=str(inventario.area_amostrada_ha),
        area_representada_ha=str(inventario.area_representada_ha),
    )
    return resultado


@transaction.atomic
def gerar_estimativa(inventario: Inventario, usuario=None) -> EstimativaCarbono:
    r = calcular(inventario)
    anterior = (
        EstimativaCarbono.objects.filter(propriedade=inventario.propriedade, data_referencia__lt=inventario.data)
        .exclude(inventario=inventario)
        .order_by("-data_referencia")
        .first()
    )
    remocao = None
    mensagens = list(r["mensagens"])
    if r["estoque_tco2e"] is not None:
        if anterior and anterior.estoque_tco2e is not None:
            remocao = r["estoque_tco2e"] - anterior.estoque_tco2e
            mensagens.append(
                f"Remoção = estoque atual − estoque de {anterior.data_referencia:%d/%m/%Y} ({anterior.estoque_tco2e} tCO₂e)."
            )
        else:
            mensagens.append("Remoção indisponível: é preciso um inventário anterior com estimativa válida.")
    mensagens.append("Natureza: ESTIMADO. Resultado preliminar, não é crédito de carbono.")

    EstimativaCarbono.objects.filter(inventario=inventario).delete()
    return EstimativaCarbono.objects.create(
        propriedade=inventario.propriedade,
        inventario=inventario,
        metodologia=inventario.metodologia,
        data_referencia=inventario.data,
        situacao=r["situacao"],
        biomassa_t_ha=r["biomassa_t_ha"],
        estoque_tco2e=r["estoque_tco2e"],
        remocao_tco2e=remocao,
        arvores_consideradas=r["arvores_consideradas"],
        arvores_excluidas=r["arvores_excluidas"],
        mensagem="\n".join(mensagens),
        memoria_calculo=r["memoria"],
        demonstrativo=inventario.demonstrativo,
        criado_por=usuario,
    )


def ultima_estimativa(propriedade):
    return propriedade.estimativas.order_by("-data_referencia").first()


def consolidar(propriedades):
    """Soma a estimativa mais recente de cada propriedade."""
    estoque = Decimal("0")
    remocao = Decimal("0")
    com_estimativa = 0
    com_remocao = 0
    for p in propriedades:
        e = ultima_estimativa(p)
        if e and e.estoque_tco2e is not None:
            estoque += e.estoque_tco2e
            com_estimativa += 1
            if e.remocao_tco2e is not None:
                remocao += e.remocao_tco2e
                com_remocao += 1
    return {
        "estoque_tco2e": estoque if com_estimativa else None,
        "remocao_tco2e": remocao if com_remocao else None,
        "propriedades_com_estimativa": com_estimativa,
        "propriedades_com_remocao": com_remocao,
    }
