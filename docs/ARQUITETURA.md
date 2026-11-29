# Arquitetura do Restaura+ (MVP v2)

## Visão geral

Monólito Django com templates no servidor. Um único processo atende as telas, as regras de negócio, os PDFs e as integrações.
A escolha prioriza um MVP que roda em qualquer máquina com Python, sem build de front-end, e que pode crescer para API depois.

```
Navegador ── Django (views + templates) ── ORM ── SQLite (padrão) / PostgreSQL
                  │                                   └─ PostGIS: caminho de evolução (ver abaixo)
                  ├─ apps/monitoramento/services ── Copernicus Sentinel-2 (CDSE) · INPE focos
                  ├─ apps/relatorios ── reportlab (PDF)
                  └─ STORAGES ── disco local (media/) ou S3 compatível
Front: CSS próprio + Leaflet (mapas) + Chart.js (gráficos), servidos localmente em static/vendor
```

| Camada | Tecnologia | Observação |
|---|---|---|
| Backend | Python 3.12, Django 6 | Funciona com Django 5.1 ou superior |
| Banco | SQLite por padrão; PostgreSQL via `DATABASE_URL` | Ver "PostGIS" abaixo |
| Front | Django Templates, CSS próprio, fonte Inter local | Sem framework JS nem etapa de build |
| Mapas | Leaflet 1.9 + Leaflet.draw | Base Esri World Imagery e OpenStreetMap |
| Gráficos | Chart.js 4 | |
| PDF | reportlab | Sem dependências de sistema |
| Geo | `apps/core/geo.py` (Python puro) | Área geodésica aproximada, ponto em polígono, distância |

## Estrutura de pastas

```
mvp/
  config/            settings (lê .env), urls
  apps/
    core/            usuário e perfis, base comum, documentos, histórico, notificações, permissões, painel, geo
    propriedades/    agricultores, propriedades, zonas de uso do solo, diagnóstico, plano, espécies, atividades
    monitoramento/   leituras NDVI, alertas e tratamentos, visitas, evidências, services/ (sentinel, inpe)
    carbono/         metodologia, plantios, inventários, medições, estimativas, calculo.py
    financiamento/   instituições, projetos, plano de aplicação, aportes, desembolsos, marcos
    mercado/         padrões, auditoras, projetos de carbono, etapas, checklist, contratos, consentimentos,
                     auditorias, emissões, transações, distribuição de receitas
    relatorios/      9 relatórios PDF
  templates/         base.html + uma pasta por app
  static/            css/app.css, js/ (app, mapas, gráficos), vendor/ (Leaflet, Chart.js, Inter)
  docs/              esta documentação
```

## Modelo de dados (principais relações)

```
Usuario (perfil) ─┬─ 1:1 ─ Agricultor ─ 1:N ─ Propriedade ─┬─ ZonaUsoSolo, DiagnosticoAmbiental, PlanoRestauracao ─ PlanoEspecie ─ Especie
                  └─ N:1 ─ Instituicao                      ├─ Atividade, Documento, Evidencia
                                                            ├─ LeituraVegetacao, Alerta ─ TratamentoAlerta, VisitaTecnica
                                                            ├─ Plantio, Inventario ─ MedicaoArvore, EstimativaCarbono ─ Metodologia
                                                            └─ N:N técnicos (Usuario)
ProjetoRestauracao ─ N:N Propriedade ─┬─ ItemPlanoAplicacao
                                      ├─ Aporte (Instituicao, finalidade, propriedade opcional)
                                      ├─ Desembolso (comprovante = Documento), MarcoExecucao
                                      └─ ProjetoCarbono ─ N:N Propriedade
                                            ├─ PadraoCertificacao, EntidadeAuditora (validadora)
                                            ├─ RegistroEtapa (1..11), ItemChecklist, ContratoCarbono, Consentimento
                                            ├─ Auditoria (validação | verificação) ─ Emissao ─ Transacao ─ DistribuicaoReceita
HistoricoAlteracao (todas as entidades importantes) · Notificacao (por usuário)
```

Correspondência com a lista do prompt: "Verificações" são `Auditoria` com tipo VERIFICACAO; "Créditos" são os lotes de `Emissao`;
"Ocorrências" são `Alerta` com fonte de campo (vistoria, agricultor, manual); "Imagens e evidências" são `Evidencia`;
"Polígonos" ficam em `Propriedade.geometria` e `ZonaUsoSolo.geometria` (GeoJSON).

Todo registro de domínio herda `RegistroBase`: criado/atualizado em, criado por e `demonstrativo`.

## Regras de negócio no código

| Regra | Onde |
|---|---|
| Estimativa nunca vira crédito: `EstimativaCarbono` não tem campo de natureza; créditos só existem em `Emissao` | `carbono/models.py`, `mercado/models.py` |
| Emissão exige verificação aprovada, evidência documental e quantidade ≤ verificado | `Emissao.clean` |
| Transação ≤ saldo do lote; venda exige preço; comprovante obrigatório | `Transacao.clean` |
| Etapa só avança com os requisitos atendidos (checklist, contratos, consentimentos, validadora, relatórios) | `ProjetoCarbono.requisitos_para`, view `avancar` |
| Contrato assinado e consentimento vigente exigem documento | `ContratoCarbono.clean`, `Consentimento.clean` |
| Aporte: instituição, valor, data, finalidade e projeto; propriedade precisa estar no projeto | `Aporte`, `Aporte.clean` |
| Desembolsos ≤ captado | `Desembolso.clean` |
| Plantios ≤ área destinada à restauração | `Plantio.clean` |
| Aprovação para participar ≠ aprovação para certificação (aviso na tela e no PDF) | `propriedades/views.py` |
| Foco de calor manual só por vistoria; satélite entra pela importação do INPE | `AlertaForm.clean` |
| Leitura com fonte DEMONSTRAÇÃO só em dado demonstrativo; Sentinel-2 exige identificador | `LeituraVegetacao.clean` |

## Permissões

Implementadas no servidor em `apps/core/permissoes.py`. Toda consulta passa por um recorte do perfil
(`propriedades_visiveis`, `projetos_visiveis`, `aportes_visiveis`, `projetos_carbono_visiveis`), e o objeto fora do recorte responde 404.

| Perfil | Vê | Faz |
|---|---|---|
| Administrador | Tudo | Tudo, inclusive usuários, status, certificação e financeiro |
| Agricultor | Suas propriedades e os projetos delas | Atualiza descrição e CAR, envia documentos e fotos, registra atividades, plantios e ocorrências |
| Investidor | Projetos publicados ou que apoia e as propriedades desses projetos (sem dados pessoais nem documentos confidenciais) | Registra aportes da própria instituição; acompanha transparência e relatórios |
| Técnico | Propriedades atribuídas | Diagnóstico, vistorias, inventários, medições, tratamento de alertas, zonas e plano |

Dados pessoais (CPF/CNPJ, contato) só aparecem para o administrador e o próprio agricultor. Cada visualização pelo administrador
e cada download de documento confidencial ficam no histórico.

## Histórico e rastreabilidade

`apps/core/historico.py` liga sinais de criação, alteração e exclusão nos modelos importantes e registra o autor, obtido pelo middleware.
Mudanças de status, etapas, tratamentos de alertas e acessos a dados restritos geram registros explícitos. A tela fica em `/historico/`.

## PostGIS: caminho de evolução

A máquina de desenvolvimento não tinha PostgreSQL, PostGIS nem GDAL (que o GeoDjango exige no Windows). Para o MVP rodar em
qualquer computador, as geometrias ficam em GeoJSON (`JSONField`) e o processamento geográfico é feito em Python (`core/geo.py`).
Para migrar:
1. Instalar PostgreSQL + PostGIS + GDAL e `psycopg`; definir `DATABASE_URL`.
2. Trocar o engine para `django.contrib.gis.db.backends.postgis` e adicionar `django.contrib.gis`.
3. Converter `geometria` para `MultiPolygonField(srid=4326)` com migração de dados (GeoJSON → `GEOSGeometry`).
4. Substituir as funções de `core/geo.py` por `Area`, `Contains` e `Distance` do banco.

## Evolução sugerida

- API REST (Django REST Framework) sobre os mesmos recortes de permissão, para app de campo offline.
- Fila de tarefas (Celery/RQ) para consultas periódicas ao Sentinel-2 e importação diária do INPE.
- Assinatura eletrônica de contratos e consentimentos.
