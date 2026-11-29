"""Testes de integração: permissões, dados pessoais, painel e relatórios, sobre a base de demonstração."""
import io
import shutil
import tempfile

from django.core.management import call_command
from django.test import TestCase, override_settings

from apps.core import geo
from apps.financiamento.models import Aporte, ProjetoRestauracao
from apps.monitoramento.models import Alerta
from apps.propriedades.models import Propriedade

MEDIA_TESTE = tempfile.mkdtemp(prefix="restaura-testes-")
SENHA = "restaura2026"


@override_settings(MEDIA_ROOT=MEDIA_TESTE)
class BaseDemo(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("carregar_demo", "--sem-apagar", stdout=io.StringIO())
        cls.vereda = Propriedade.objects.get(nome="Sítio Vereda Nova")
        cls.capao = Propriedade.objects.get(nome="Fazenda Capão Alto")
        cls.pantanal = ProjetoRestauracao.objects.get(nome__startswith="Recuperação de Capões")

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TESTE, ignore_errors=True)

    def entrar(self, usuario):
        self.assertTrue(self.client.login(username=usuario, password=SENHA))


class PermissoesTest(BaseDemo):
    def test_agricultor_ve_so_a_propria_propriedade(self):
        self.entrar("agricultor")
        r = self.client.get("/propriedades/")
        self.assertContains(r, "Sítio Vereda Nova")
        self.assertNotContains(r, "Fazenda Capão Alto")
        self.assertEqual(self.client.get(f"/propriedades/{self.capao.pk}/").status_code, 404)

    def test_tecnico_ve_so_propriedades_atribuidas(self):
        self.entrar("tecnico2")
        r = self.client.get("/propriedades/")
        self.assertContains(r, "Recanto do Teles Pires")
        self.assertNotContains(r, "Sítio Vereda Nova")

    def test_investidor_nao_acessa_monitoramento_nem_cadastros(self):
        self.entrar("investidor")
        self.assertEqual(self.client.get("/monitoramento/alertas/").status_code, 403)
        self.assertEqual(self.client.get("/propriedades/agricultores/").status_code, 403)
        self.assertEqual(self.client.get("/usuarios/").status_code, 403)

    def test_cpf_restrito_para_investidor_e_visivel_para_admin(self):
        cpf = self.vereda.agricultor.cpf_cnpj
        self.entrar("investidor")
        r = self.client.get(f"/propriedades/{self.vereda.pk}/")
        self.assertEqual(r.status_code, 200)
        self.assertNotContains(r, cpf)
        self.assertContains(r, "restrito")
        self.client.logout()
        self.entrar("admin")
        self.assertContains(self.client.get(f"/propriedades/{self.vereda.pk}/"), cpf)

    def test_documento_confidencial_bloqueado_para_investidor(self):
        doc = self.vereda.documentos.filter(confidencial=True).first()
        self.entrar("investidor")
        self.assertEqual(self.client.get(f"/documentos/{doc.pk}/baixar/").status_code, 404)
        self.client.logout()
        self.entrar("agricultor")
        self.assertEqual(self.client.get(f"/documentos/{doc.pk}/baixar/").status_code, 200)

    def test_anonimo_vai_para_login(self):
        r = self.client.get("/")
        self.assertEqual(r.status_code, 302)
        self.assertIn("/entrar/", r["Location"])


class PainelTest(BaseDemo):
    def test_painel_reflete_banco_e_novo_aporte(self):
        from apps.core.indicadores import calcular
        from apps.core.models import Usuario

        admin = Usuario.objects.get(username="admin")
        antes = calcular(admin)["fin"]["captado"]
        self.entrar("investidor")
        r = self.client.post(f"/financiamento/{self.pantanal.pk}/aporte/", {
            "projeto": self.pantanal.pk, "valor": "25000", "data": "2026-11-28", "finalidade": "MUDAS", "modalidade": "DOACAO",
            "confirmacao": "on",
        })
        self.assertEqual(r.status_code, 302)
        depois = calcular(admin)["fin"]["captado"]
        self.assertEqual(depois - antes, 25000)
        self.assertTrue(admin.notificacoes.filter(titulo__startswith="Novo aporte").exists())

    def test_painel_abre_para_todos_os_perfis(self):
        for u in ["admin", "investidor", "agricultor", "tecnico"]:
            self.client.logout()
            self.entrar(u)
            self.assertEqual(self.client.get("/").status_code, 200, u)


class AporteTest(BaseDemo):
    def test_investidor_nao_registra_em_nome_de_outra_instituicao(self):
        from apps.financiamento.models import Instituicao

        outra = Instituicao.objects.exclude(usuarios__username="investidor").first()
        self.entrar("investidor")
        self.client.post(f"/financiamento/{self.pantanal.pk}/aporte/", {
            "instituicao": outra.pk, "projeto": self.pantanal.pk, "valor": "1000", "data": "2026-11-28",
            "finalidade": "GERAL", "modalidade": "DOACAO", "confirmacao": "on",
        })
        a = Aporte.objects.filter(projeto=self.pantanal).latest("criado_em")
        self.assertEqual(a.instituicao.usuarios.first().username, "investidor")

    def test_aporte_exige_confirmacao_de_registro(self):
        self.entrar("investidor")
        r = self.client.post(f"/financiamento/{self.pantanal.pk}/aporte/", {
            "projeto": self.pantanal.pk, "valor": "1000", "data": "2026-11-28", "finalidade": "GERAL", "modalidade": "DOACAO",
        })
        self.assertEqual(r.status_code, 200)
        self.assertFalse(Aporte.objects.filter(projeto=self.pantanal).exists())

    def test_investidor_nao_aporta_em_projeto_nao_publicado(self):
        ProjetoRestauracao.objects.filter(pk=self.pantanal.pk).update(publicado=False)
        self.entrar("investidor")
        r = self.client.get(f"/financiamento/{self.pantanal.pk}/aporte/")
        self.assertEqual(r.status_code, 404)


class RelatoriosTest(BaseDemo):
    def test_relatorios_geram_pdf(self):
        from apps.carbono.models import Inventario
        from apps.mercado.models import ProjetoCarbono

        self.entrar("admin")
        inv = Inventario.objects.first()
        pc = ProjetoCarbono.objects.first()
        p = self.vereda.pk
        pr = ProjetoRestauracao.objects.first().pk
        for url in [f"/relatorios/propriedade/{p}/perfil.pdf", f"/relatorios/propriedade/{p}/diagnostico.pdf", f"/relatorios/propriedade/{p}/plano.pdf",
                    f"/relatorios/propriedade/{p}/monitoramento.pdf", f"/relatorios/propriedade/{p}/carbono.pdf", f"/relatorios/inventario/{inv.pk}.pdf",
                    f"/relatorios/projeto/{pr}/prestacao-de-contas.pdf", f"/relatorios/projeto/{pr}/impacto.pdf", f"/relatorios/carbono/{pc.pk}/situacao-documental.pdf"]:
            r = self.client.get(url)
            self.assertEqual(r.status_code, 200, url)
            self.assertEqual(r["Content-Type"], "application/pdf")
            self.assertTrue(r.content.startswith(b"%PDF"), url)


class AlertaTest(BaseDemo):
    def test_tratamento_registra_historico(self):
        a = Alerta.objects.get(titulo__startswith="Queda do NDVI")
        self.entrar("tecnico")
        self.client.post(f"/monitoramento/alertas/{a.pk}/tratar/", {"status": "EM_ACOMPANHAMENTO", "comentario": "Vistoria agendada."})
        a.refresh_from_db()
        self.assertEqual(a.status, "EM_ACOMPANHAMENTO")
        self.assertEqual(a.tratamentos.count(), 1)

    def test_agricultor_nao_trata_alerta(self):
        a = Alerta.objects.get(titulo__startswith="Queda do NDVI")
        self.entrar("agricultor")
        r = self.client.post(f"/monitoramento/alertas/{a.pk}/tratar/", {"status": "RESOLVIDO", "comentario": "x"})
        self.assertEqual(r.status_code, 403)

    def test_foco_de_calor_manual_so_por_vistoria(self):
        from apps.monitoramento.forms import AlertaForm
        from apps.core.models import Usuario

        f = AlertaForm(data={"propriedade": self.vereda.pk, "tipo": "FOCO_CALOR", "titulo": "x", "data": "2026-11-01T10:00",
                             "prioridade": "ALTA", "fonte": "MANUAL", "descricao": "x"}, usuario=Usuario.objects.get(username="admin"))
        self.assertFalse(f.is_valid())
        self.assertIn("tipo", f.errors)


class GeoTest(TestCase):
    def test_area_de_retangulo(self):
        g = geo.retangulo(-15.4, -55.8, 1000, 1000)
        self.assertAlmostEqual(geo.area_ha(g), 100, delta=0.5)

    def test_ponto_no_poligono(self):
        g = geo.retangulo(-15.4, -55.8, 1000, 1000)
        self.assertTrue(geo.ponto_no_poligono(-15.4, -55.8, g))
        self.assertFalse(geo.ponto_no_poligono(-15.5, -55.8, g))
        self.assertAlmostEqual(geo.distancia_ao_poligono_km(-15.4, -55.8, g), 0)

    def test_validacao_de_poligono(self):
        self.assertIsNotNone(geo.validar_poligono({"type": "Point", "coordinates": [0, 0]}))
        self.assertIsNone(geo.validar_poligono(geo.retangulo(-15, -55, 100, 100)))
