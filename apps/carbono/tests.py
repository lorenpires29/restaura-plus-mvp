"""Testes do cálculo de carbono: fórmula, situações de dado insuficiente e separação entre estimado e crédito."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core import geo
from apps.propriedades.models import Agricultor, Especie, Propriedade

from .calculo import biomassa_arvore_kg, calcular, gerar_estimativa
from .models import EstimativaCarbono, Inventario, MedicaoArvore, Metodologia, Plantio


class CalculoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.met = Metodologia.objects.create(
            codigo="T", nome="Teste", descricao="-", equacao="-", referencias="-", limitacoes="-",
            parametros={"a": 0.0673, "b": 0.976, "fracao_carbono": 0.47, "razao_co2_c": 3.6667},
        )
        ag = Agricultor.objects.create(nome="Teste", cpf_cnpj="99900000000", municipio="Cuiabá")
        cls.p = Propriedade.objects.create(nome="P", agricultor=ag, municipio="Cuiabá", area_total_ha=100, area_degradada_ha=40,
                                           area_vegetacao_ha=40, area_restauracao_ha=30, geometria=geo.retangulo(-15, -56, 1000, 1000))
        cls.com_densidade = Especie.objects.create(nome_cientifico="A a", nome_popular="A", grupo="CLIMAX", densidade_madeira=Decimal("0.600"))
        cls.sem_densidade = Especie.objects.create(nome_cientifico="B b", nome_popular="B", grupo="PRODUTIVA")

    def inventario(self, d, arvores, area_amostrada="0.1", area_rep="10"):
        inv = Inventario.objects.create(propriedade=self.p, data=d, metodologia=self.met, area_amostrada_ha=Decimal(area_amostrada), area_representada_ha=Decimal(area_rep))
        for esp, dap, h in arvores:
            MedicaoArvore.objects.create(inventario=inv, especie=esp, dap_cm=Decimal(dap), altura_m=Decimal(h))
        return inv

    def test_equacao_chave_2014(self):
        # 0,0673 × (0,6 × 10² × 8)^0,976
        esperado = 0.0673 * (0.6 * 100 * 8) ** 0.976
        self.assertAlmostEqual(float(biomassa_arvore_kg(Decimal("0.6"), Decimal("10"), Decimal("8"), Decimal("0.0673"), Decimal("0.976"))), esperado, places=4)

    def test_estoque_extrapolado_para_area_representada(self):
        inv = self.inventario(date(2025, 1, 1), [(self.com_densidade, "10", "8")] * 10)
        r = calcular(inv)
        agb_kg = 0.0673 * (0.6 * 100 * 8) ** 0.976 * 10
        esperado = agb_kg / 1000 / 0.1 * 10 * 0.47 * 3.6667
        self.assertEqual(r["situacao"], EstimativaCarbono.Situacao.PRELIMINAR)
        self.assertAlmostEqual(float(r["estoque_tco2e"]), esperado, delta=0.05)

    def test_especie_sem_densidade_torna_parcial(self):
        inv = self.inventario(date(2025, 1, 1), [(self.com_densidade, "10", "8"), (self.sem_densidade, "10", "8")])
        r = calcular(inv)
        self.assertEqual(r["situacao"], EstimativaCarbono.Situacao.PARCIAL)
        self.assertEqual(r["arvores_excluidas"], 1)

    def test_sem_dados_validos_fica_indisponivel(self):
        inv = self.inventario(date(2025, 1, 1), [(self.sem_densidade, "10", "8")])
        e = gerar_estimativa(inv)
        self.assertEqual(e.situacao, EstimativaCarbono.Situacao.INDISPONIVEL)
        self.assertIsNone(e.estoque_tco2e)
        self.assertFalse(e.disponivel)

    def test_remocao_exige_inventario_anterior(self):
        e1 = gerar_estimativa(self.inventario(date(2025, 1, 1), [(self.com_densidade, "5", "4")] * 5))
        self.assertIsNone(e1.remocao_tco2e)
        e2 = gerar_estimativa(self.inventario(date(2026, 1, 1), [(self.com_densidade, "8", "6")] * 5))
        self.assertEqual(e2.remocao_tco2e, e2.estoque_tco2e - e1.estoque_tco2e)

    def test_estimativa_e_sempre_natureza_estimado(self):
        e = gerar_estimativa(self.inventario(date(2025, 1, 1), [(self.com_densidade, "5", "4")]))
        self.assertEqual(EstimativaCarbono.NATUREZA, "ESTIMADO")
        self.assertFalse(hasattr(e, "natureza"))  # não existe campo para "promover" a estimativa

    def test_plantio_nao_passa_da_area_de_restauracao(self):
        Plantio.objects.create(propriedade=self.p, especie=self.com_densidade, quantidade=10, data=date(2025, 1, 1), area_ha=Decimal("25"))
        excedente = Plantio(propriedade=self.p, especie=self.com_densidade, quantidade=10, data=date(2025, 2, 1), area_ha=Decimal("6"))
        with self.assertRaises(ValidationError):
            excedente.full_clean()

    def test_metodologia_exige_parametros(self):
        m = Metodologia(codigo="X", nome="X", descricao="-", equacao="-", referencias="-", limitacoes="-", parametros={"a": 1})
        with self.assertRaises(ValidationError):
            m.full_clean()
