"""Testes de rastreabilidade financeira."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.core import geo
from apps.propriedades.models import Agricultor, Propriedade

from .models import Aporte, Desembolso, Instituicao, ItemPlanoAplicacao, ProjetoRestauracao


class RastreabilidadeTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        ag = Agricultor.objects.create(nome="Ag", cpf_cnpj="99900000000", municipio="Sinop")
        cls.prop = Propriedade.objects.create(nome="P", agricultor=ag, municipio="Sinop", area_total_ha=50, area_restauracao_ha=10, geometria=geo.retangulo(-12, -55, 700, 700))
        cls.outra = Propriedade.objects.create(nome="Fora", agricultor=ag, municipio="Sinop", area_total_ha=50)
        cls.inst = Instituicao.objects.create(nome="Inst", tipo="FUNDACAO", responsavel="R")
        cls.pr = ProjetoRestauracao.objects.create(nome="Pr", resumo="-", descricao="-", objetivo="-", valor_solicitado=Decimal("100000"),
                                                   prazo=date(2028, 1, 1), status="CAPTANDO", publicado=True)
        cls.pr.propriedades.add(cls.prop)
        ItemPlanoAplicacao.objects.create(projeto=cls.pr, finalidade="MUDAS", descricao="Mudas", valor_previsto=Decimal("40000"))

    def test_valores_captado_pendente_e_saldo(self):
        Aporte.objects.create(instituicao=self.inst, projeto=self.pr, valor=Decimal("30000"), data=date(2026, 1, 1), finalidade="MUDAS")
        Desembolso.objects.create(projeto=self.pr, finalidade="MUDAS", descricao="x", valor=Decimal("12000"), data=date(2026, 2, 1), favorecido="V")
        self.assertEqual(self.pr.valor_captado, Decimal("30000"))
        self.assertEqual(self.pr.valor_pendente, Decimal("70000"))
        self.assertEqual(self.pr.saldo_a_aplicar, Decimal("18000"))
        linha = self.pr.aplicacao_por_finalidade()[0]
        self.assertEqual((linha["previsto"], linha["aplicado"]), (Decimal("40000"), Decimal("12000")))

    def test_desembolso_nao_passa_do_captado(self):
        Aporte.objects.create(instituicao=self.inst, projeto=self.pr, valor=Decimal("5000"), data=date(2026, 1, 1), finalidade="GERAL")
        d = Desembolso(projeto=self.pr, finalidade="MUDAS", descricao="x", valor=Decimal("5000.01"), data=date(2026, 2, 1), favorecido="V")
        with self.assertRaises(ValidationError):
            d.full_clean()

    def test_aporte_para_propriedade_fora_do_projeto_e_rejeitado(self):
        a = Aporte(instituicao=self.inst, projeto=self.pr, propriedade=self.outra, valor=Decimal("100"), data=date(2026, 1, 1), finalidade="GERAL")
        with self.assertRaises(ValidationError):
            a.full_clean()

    def test_projeto_encerrado_nao_recebe_aporte(self):
        self.pr.status = "CONCLUIDO"
        self.pr.save()
        a = Aporte(instituicao=self.inst, projeto=self.pr, valor=Decimal("100"), data=date(2026, 1, 1), finalidade="GERAL")
        with self.assertRaises(ValidationError):
            a.full_clean()
