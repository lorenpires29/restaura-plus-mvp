# Integrações: o que é real e o que é demonstrativo

Regra do projeto: nenhuma integração é simulada. Sem configuração, a tela diz que ela não está ativa e não cria dados que pareçam vindos dela.
A situação atual de cada integração aparece no sistema em **Gestão → Integrações e dados** (`/integracoes/`).

| Integração | Situação | Credencial | Código |
|---|---|---|---|
| Mapas de base (Esri World Imagery e OpenStreetMap) | **Ativa** (precisa de internet) | Não | `static/js/mapas.js` |
| Copernicus Sentinel-2 L2A (CDSE): NDVI por polígono e imagens por período | **Implementada, não testada**: falta credencial | Sim, OAuth client do CDSE | `apps/monitoramento/services/sentinel.py` |
| INPE, focos de calor (Programa Queimadas) | **Implementada, desligada**: o endereço não respondeu na máquina de desenvolvimento (CONFERIR) | Não | `apps/monitoramento/services/inpe.py` |
| Armazenamento em nuvem (S3 compatível) | **Preparado**: hoje usa disco local | Sim | `config/settings.py` (`STORAGES`) |
| Registros de carbono (Verra Registry, registro Plan Vivo) | **Manual**: emissão registrada à mão, com extrato anexado | — | `apps/mercado/models.py` |
| PostgreSQL | **Preparado** via `DATABASE_URL` (exige `psycopg`) | Sim | `config/settings.py` |
| PostGIS | **Não implementado**: geometria em GeoJSON; ver ARQUITETURA.md | — | — |

## Sentinel-2 (Copernicus Data Space Ecosystem)

- Autenticação: OAuth2 *client credentials* em `COPERNICUS_TOKEN_URL`.
- NDVI: Statistical API (`/api/v1/statistics`), coleção `sentinel-2-l2a`, intervalos de 10 dias. Nuvem, sombra e cirrus são
  mascarados pela banda SCL (classes 3, 8, 9, 10).
- Imagens: Process API (`/api/v1/process`), cor verdadeira ou NDVI classificado, mosaico com menor cobertura de nuvens.
- Leituras salvas: fonte `SENTINEL2`, `demonstrativo=False` e identificador da consulta.
- Para ligar: preencher `COPERNICUS_CLIENT_ID` e `COPERNICUS_CLIENT_SECRET` no `.env` e reiniciar. Depois, em uma propriedade,
  ir em **Monitoramento → Consultar Sentinel-2**.
- CONFERIR no primeiro uso: formato da resposta da Statistical API e a resolução `resx/resy` em graus (0,0001 ≈ 10 m).

## INPE (focos de calor)

- Lê o CSV diário configurado em `INPE_FOCOS_CSV_URL` (`{data}` = AAAAMMDD) e aceita nomes de coluna alternativos para lat/lon/data/satélite.
- Cruza cada foco com os polígonos (dentro ou a até `INPE_RAIO_BUSCA_KM` do limite) e cria alertas **"Possível foco de calor"**,
  com o aviso de que a detecção térmica não confirma incêndio. Não duplica alertas já importados.
- Para ligar: confirmar o endereço público vigente no portal do Programa Queimadas e definir `INPE_FOCOS_ATIVO=true`.
  Depois, como administrador: **Mapa e vegetação → Importar focos**.

## O que é demonstrativo na base

Tudo o que `python manage.py carregar_demo` cria: pessoas, CPFs, propriedades, polígonos, leituras NDVI (fonte "DEMONSTRAÇÃO"),
alertas, inventários, densidades de madeira das espécies, aportes, desembolsos, contratos e documentos (PDFs marcados "DOCUMENTO
DEMONSTRATIVO · FICTÍCIO"). A entidade auditora é fictícia. Os padrões Verra VCS e Plan Vivo são reais, mas as observações sobre
suas regras estão marcadas para CONFERIR. Não há validação, verificação nem emissão registrada: nenhum crédito foi inventado.
