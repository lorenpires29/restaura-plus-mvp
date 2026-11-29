"""Checklist de referência criado com cada projeto de carbono.

Lista montada pela equipe a partir de requisitos comuns de preparação de projetos
florestais. NÃO é a lista oficial de nenhum padrão: deve ser CONFERIDA e ajustada
com a entidade validadora e com as regras vigentes do padrão escolhido.
"""
from .models import ItemChecklist

ITENS = [
    ("Elegibilidade e titularidade", "Comprovação de posse ou propriedade de cada área", True),
    ("Elegibilidade e titularidade", "CAR ativo de cada propriedade", True),
    ("Elegibilidade e titularidade", "Histórico de uso do solo da área (imagens e declarações), conforme exigência do padrão", True),
    ("Direitos e salvaguardas", "Contratos de direitos sobre o carbono assinados com cada agricultor", True),
    ("Direitos e salvaguardas", "Consentimento livre, prévio e informado dos participantes", True),
    ("Direitos e salvaguardas", "Regra de repartição de benefícios acordada e documentada", True),
    ("Direitos e salvaguardas", "Mecanismo de reclamações e comunicação com os participantes", False),
    ("Documentação técnica", "Documento de concepção do projeto (PDD) no modelo do padrão", True),
    ("Documentação técnica", "Metodologia oficial aplicável definida com a validadora", True),
    ("Documentação técnica", "Linha de base e análise de adicionalidade", True),
    ("Documentação técnica", "Análise de risco de não permanência", True),
    ("Documentação técnica", "Plano de monitoramento (parcelas, frequência, responsáveis)", True),
    ("Monitoramento", "Relatório de monitoramento do período a verificar", False),
]


def criar_checklist_padrao(projeto):
    for ordem, (grupo, descricao, obrigatorio) in enumerate(ITENS, start=1):
        ItemChecklist.objects.create(projeto=projeto, grupo=grupo, descricao=descricao, obrigatorio=obrigatorio, ordem=ordem)
