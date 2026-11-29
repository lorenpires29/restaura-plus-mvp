"""Testes das regras de certificação: nada avança, nada é emitido e nada é vendido sem evidência."""
from datetime import date
from decimal import Decimal

from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.test import TestCase, override_settings

from apps.core import geo
from apps.core.models import Documento, Perfil, Usuario
from apps.propriedades.models import Agricultor, Propriedade

from .checklist_padrao import criar_checklist_padrao
from .models import Auditoria, Consentimento, ContratoCarbono, Emissao, EntidadeAuditora, Etapa, PadraoCertificacao, ProjetoCarbono, Transacao


@override_settings(MEDIA_ROOT=__import__("tempfile").mkdtemp(prefix="restaura-mercado-"))
class FluxoCertificacaoTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = Usuario.objects.create_user("adm", password="restaura2026", perfil=Perfil.ADMIN)
        ag = Agricultor.objects.create(nome="Ag", cpf_cnpj="99900000000", municipio="Cuiabá")
        cls.prop = Propriedade.objects.create(nome="P", agricultor=ag, municipio="Cuiabá", area_total_ha=50, area_restauracao_ha=10, geometria=geo.retangulo(-15, -56, 700, 700))
        cls.padrao = PadraoCertificacao.objects.create(nome="Padrão teste", organizacao="Org", descricao="-")
        cls.auditora = EntidadeAuditora.objects.create(nome="Auditora teste", acreditacoes="-")
        cls.pc = ProjetoCarbono.objects.create(nome="PC", descricao="-", padrao=cls.padrao)
        cls.pc.propriedades.add(cls.prop)
        criar_checklist_padrao(cls.pc)

    def doc(self, titulo="d"):
        return Documento.objects.create(titulo=titulo, arquivo=ContentFile(b"%PDF-1.4", name="d.pdf"), projeto_carbono=self.pc)

    def test_nao_avanca_sem_elegibilidade(self):
        self.pc.etapa = Etapa.ELEGIBILIDADE
        ok, reqs = self.pc.pode_avancar()
        self.assertFalse(ok)
        self.assertIn("Análise de elegibilidade concluída como elegível", [d for a, d in reqs if not a])

    def test_submissao_exige_checklist_contratos_consentimento_e_validadora(self):
        self.pc.etapa = Etapa.DOCUMENTACAO
        self.pc.elegibilidade = "ELEGIVEL"
        ok, reqs = self.pc.pode_avancar()
        self.assertFalse(ok)
        pendentes = [d for a, d in reqs if not a]
        self.assertEqual(len(pendentes), 4)
        for item in self.pc.checklist.filter(obrigatorio=True):
            item.status, item.documento = "APROVADO", self.doc()
            item.save()
        ContratoCarbono.objects.create(projeto=self.pc, propriedade=self.prop, titular_direitos="Ag", percentual_agricultor=60, status="ASSINADO",
                                       data_assinatura=date(2026, 1, 1), documento=self.doc())
        Consentimento.objects.create(projeto=self.pc, agricultor=self.prop.agricultor, tipo="CLPI", status="VIGENTE", data=date(2026, 1, 1), documento=self.doc())
        self.pc.validadora = self.auditora
        ok, _ = self.pc.pode_avancar()
        self.assertTrue(ok)

    def test_checklist_conferido_exige_documento(self):
        item = self.pc.checklist.first()
        item.status = "APROVADO"
        with self.assertRaises(ValidationError):
            item.clean()

    def test_contrato_assinado_exige_documento(self):
        c = ContratoCarbono(projeto=self.pc, propriedade=self.prop, titular_direitos="Ag", percentual_agricultor=50, status="ASSINADO")
        with self.assertRaises(ValidationError):
            c.clean()

    def test_validacao_aprovada_exige_relatorio(self):
        a = Auditoria(projeto=self.pc, entidade=self.auditora, tipo="VALIDACAO", data_inicio=date(2026, 1, 1), resultado="APROVADO", data_conclusao=date(2026, 2, 1))
        with self.assertRaises(ValidationError):
            a.clean()

    def _verificacao(self, quantidade=Decimal("100")):
        return Auditoria.objects.create(projeto=self.pc, entidade=self.auditora, tipo="VERIFICACAO", data_inicio=date(2026, 1, 1),
                                        data_conclusao=date(2026, 3, 1), resultado="APROVADO", quantidade_verificada_tco2e=quantidade, documento=self.doc())

    def _emissao(self, verificacao, quantidade, documento=True):
        return Emissao(projeto=self.pc, verificacao=verificacao, registro="Registro teste", data_emissao=date(2026, 4, 1), quantidade=quantidade,
                       ano_safra_inicio=date(2025, 1, 1), ano_safra_fim=date(2025, 12, 31), identificador_serial="TESTE-1",
                       documento=self.doc() if documento else None)

    def test_emissao_nao_passa_do_verificado(self):
        v = self._verificacao(Decimal("100"))
        with self.assertRaises(ValidationError):
            self._emissao(v, 101).clean()
        self._emissao(v, 100).clean()

    def test_emissao_exige_verificacao_aprovada(self):
        v = self._verificacao()
        v.resultado = "COM_PENDENCIAS"
        v.save()
        with self.assertRaises(ValidationError):
            self._emissao(v, 10).clean()

    def test_emissao_exige_evidencia(self):
        v = self._verificacao()
        e = self._emissao(v, 10, documento=False)
        with self.assertRaises(ValidationError):
            e.clean()

    def test_transacao_nao_passa_do_saldo(self):
        v = self._verificacao()
        e = self._emissao(v, 50)
        e.save()
        Transacao.objects.create(emissao=e, tipo="VENDA", contraparte="X", quantidade=40, preco_unitario=Decimal("50"), data=date(2026, 5, 1), documento=self.doc())
        t = Transacao(emissao=e, tipo="VENDA", contraparte="Y", quantidade=11, preco_unitario=Decimal("50"), data=date(2026, 5, 2), documento=self.doc())
        with self.assertRaises(ValidationError):
            t.clean()

    def test_avanco_bloqueado_pela_view(self):
        self.client.login(username="adm", password="restaura2026")
        r = self.client.post(f"/mercado/{self.pc.pk}/avancar/", {"data": "2026-11-28"})
        self.assertEqual(r.status_code, 302)
        self.pc.refresh_from_db()
        self.assertEqual(self.pc.etapa, Etapa.CADASTRADO + 1)  # 1 → 2 só exige propriedade vinculada
        self.client.post(f"/mercado/{self.pc.pk}/avancar/", {"data": "2026-11-28"})
        self.pc.refresh_from_db()
        self.assertEqual(self.pc.etapa, Etapa.ELEGIBILIDADE)  # 2 → 3 bloqueado: elegibilidade não concluída
