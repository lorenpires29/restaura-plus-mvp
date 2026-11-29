# Restaura+ · MVP v2

## Demonstração online

Acesse a versão demonstrativa hospedada no Render: **[https://restaura-plus-demo.onrender.com](https://restaura-plus-demo.onrender.com)**.

- Ambiente: demonstração com dados fictícios.
- Usuário produtor: `agricultor`
- Senha: `restaura2026`
- Observação: no plano gratuito, o primeiro acesso após período de inatividade pode levar alguns instantes para iniciar.


MVP de entrada para produtores em projetos de restauração produtiva, criado para o Hackathon de Clima Cuiabá 2026 (Desafio 03 – Finanças verdes).

Nesta primeira versão, o produtor concentra em um só lugar o cadastro da propriedade, documentos, diagnóstico preliminar e acompanhamento. A organização de projetos coletivos vem depois; certificação e créditos não fazem parte do escopo do MVP.

Prompt de origem: [../prompts/mvp/plataforma-restauracao-carbono-mvp.md](../prompts/mvp/plataforma-restauracao-carbono-mvp.md).
O MVP v1 (React, só front) está arquivado em [_antigo/](_antigo/).

## Como rodar (Windows, macOS ou Linux)

Requisito: Python 3.11 ou superior. Não precisa de banco instalado: o padrão é SQLite.

```bash
cd mvp
python -m venv .venv
# Windows:  .venv\Scripts\activate     |  macOS/Linux:  source .venv/bin/activate
pip install -r requirements.txt
python manage.py migrate
python manage.py carregar_demo      # apaga o banco e carrega os dados de DEMONSTRAÇÃO
python manage.py runserver
```

Abra http://127.0.0.1:8000. A tela de login tem atalhos para as contas de demonstração.

| Usuário | Perfil | Quem é (fictício) |
|---|---|---|
| `admin` | Administrador | Ana Ribeiro, coordenação da plataforma (também acessa `/admin/`) |
| `investidor` | Investidor / Instituição | Carla Menezes, Fundação Vereda Viva |
| `investidor2` | Investidor / Instituição | Paulo Henrique Lacerda, Cooperativa de Crédito Raiz Forte |
| `agricultor` | Agricultor | José Aparecido Moraes, Sítio Vereda Nova (Chapada dos Guimarães) |
| `agricultor2` | Agricultor | Maria das Dores Silva, Fazenda Capão Alto (Poconé) |
| `tecnico` | Técnico ambiental | Marina Kato (4 propriedades) |
| `tecnico2` | Técnico ambiental | Rafael Duarte (Sinop e Alta Floresta) |

Senha de todos: `restaura2026`.

Testes: `python manage.py test apps` (40 testes de permissões, cálculo de carbono, regras financeiras, fluxo de certificação e PDFs).

## O que tem

| Módulo | Telas principais |
|---|---|
| 01 · Propriedades | Lista com busca/filtros/paginação; cadastro com desenho do polígono no mapa; detalhe com 8 abas (visão geral, mapa, diagnóstico, plano, monitoramento, carbono, documentos, investimentos); status com justificativa; agricultores com CPF protegido |
| 02 · Monitoramento | Mapa geral (cor por status ou NDVI, camadas de uso do solo e alertas); alertas com histórico de tratamento; ocorrências de campo; visitas técnicas; fotos; comparação de períodos; consulta Sentinel-2; importação de focos do INPE |
| 03 · Carbono | Painel separando ESTIMADO, VERIFICADO, EMITIDO e COMERCIALIZADO; plantios; inventários com medições de DAP e altura; recálculo da estimativa; espécies; metodologia documentada |
| 04 · Financiamento | Oportunidades; página do projeto com valor solicitado, captado e pendente, plano de aplicação, aportes, desembolsos e histórico; registro de aporte por modal; instituições; transparência financeira |
| 05 · Mercado de carbono | Fluxo de 11 etapas com requisitos que bloqueiam o avanço; checklist documental; contratos de direitos e consentimentos; validações e verificações; emissões; transações; distribuição de receitas |
| Painel e gestão | Indicadores ambientais, financeiros e de certificação, 6 gráficos e mapa; 9 relatórios PDF; usuários; histórico de alterações; página de integrações |

## Documentação

- [docs/ARQUITETURA.md](docs/ARQUITETURA.md): arquitetura, modelo de dados, permissões e decisões
- [docs/INTEGRACOES.md](docs/INTEGRACOES.md): o que é real, o que depende de credencial e o que é demonstrativo
- [docs/ROTEIRO-DEMO.md](docs/ROTEIRO-DEMO.md): roteiro da apresentação ao vivo
- [docs/PITCH-MVP.md](docs/PITCH-MVP.md): narrativa curta e escopo da primeira versão
- [docs/METODOLOGIA-CARBONO.md](docs/METODOLOGIA-CARBONO.md): como a estimativa é calculada e seus limites

## Avisos

- Todo dado da base de demonstração é **fictício** e aparece com o selo DEMONSTRAÇÃO (nas telas e nos PDFs).
- A plataforma **não** é certificadora, **não** intermedeia investimentos e **não** promete retorno financeiro.
- O NDVI não é medida de carbono, e um foco de calor não é incêndio confirmado.
