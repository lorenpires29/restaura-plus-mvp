from django.apps import AppConfig, apps


class CoreConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.core"
    verbose_name = "Plataforma"

    def ready(self):
        from .historico import rastrear

        rastreados = [
            "core.Documento",
            "propriedades.Agricultor", "propriedades.Propriedade", "propriedades.DiagnosticoAmbiental",
            "propriedades.PlanoRestauracao", "propriedades.Atividade",
            "monitoramento.Alerta", "monitoramento.VisitaTecnica", "monitoramento.LeituraVegetacao",
            "carbono.Plantio", "carbono.Inventario", "carbono.EstimativaCarbono", "carbono.Metodologia",
            "financiamento.Instituicao", "financiamento.ProjetoRestauracao", "financiamento.Aporte",
            "financiamento.Desembolso",
            "mercado.ProjetoCarbono", "mercado.ContratoCarbono", "mercado.Consentimento", "mercado.Auditoria",
            "mercado.Emissao", "mercado.Transacao", "mercado.DistribuicaoReceita",
        ]
        rastrear(*[apps.get_model(r) for r in rastreados])
