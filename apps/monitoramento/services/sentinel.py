"""Adaptador para o Copernicus Data Space Ecosystem (Sentinel-2 L2A).

Usa as APIs públicas do Sentinel Hub hospedadas no CDSE:
- token OAuth2 (client credentials): COPERNICUS_TOKEN_URL
- Statistical API: {COPERNICUS_SH_URL}/api/v1/statistics  → NDVI médio por intervalo
- Process API:     {COPERNICUS_SH_URL}/api/v1/process     → imagem (cor verdadeira ou NDVI)

Situação: implementado a partir da documentação pública, mas NÃO testado
com credenciais reais (a equipe ainda não tem conta). Sem credenciais, nenhum
pedido é feito e as telas informam "integração não configurada".
Credenciais: https://shapps.dataspace.copernicus.eu/dashboard/ (OAuth clients).
"""
import logging
import time
from datetime import date

import requests
from django.conf import settings

from apps.core import geo

log = logging.getLogger("apps.monitoramento")

EVALSCRIPT_NDVI_ESTATISTICA = """//VERSION=3
function setup() {
  return {
    input: [{ bands: ["B04", "B08", "SCL", "dataMask"] }],
    output: [
      { id: "ndvi", bands: 1, sampleType: "FLOAT32" },
      { id: "dataMask", bands: 1 }
    ]
  };
}
function evaluatePixel(s) {
  // SCL 3 = sombra de nuvem, 8/9 = nuvem, 10 = cirrus: excluídos da média
  const nuvem = [3, 8, 9, 10].includes(s.SCL);
  const ndvi = (s.B08 - s.B04) / (s.B08 + s.B04);
  return { ndvi: [ndvi], dataMask: [s.dataMask && !nuvem ? 1 : 0] };
}
"""

EVALSCRIPT_COR_VERDADEIRA = """//VERSION=3
function setup() { return { input: ["B02", "B03", "B04"], output: { bands: 3 } }; }
function evaluatePixel(s) { return [2.5 * s.B04, 2.5 * s.B03, 2.5 * s.B02]; }
"""

EVALSCRIPT_NDVI_IMAGEM = """//VERSION=3
function setup() { return { input: ["B04", "B08", "dataMask"], output: { bands: 4 } }; }
function evaluatePixel(s) {
  const v = (s.B08 - s.B04) / (s.B08 + s.B04);
  if (v < 0.2) return [0.75, 0.55, 0.35, s.dataMask];
  if (v < 0.4) return [0.85, 0.85, 0.45, s.dataMask];
  if (v < 0.6) return [0.55, 0.75, 0.35, s.dataMask];
  return [0.12, 0.45, 0.22, s.dataMask];
}
"""


class IntegracaoNaoConfigurada(Exception):
    pass


class ErroIntegracao(Exception):
    pass


class ServicoSentinel2:
    nome = "Copernicus Sentinel-2 (CDSE)"
    _token = None
    _expira = 0.0

    @property
    def configurado(self):
        return bool(settings.COPERNICUS_CLIENT_ID and settings.COPERNICUS_CLIENT_SECRET)

    def situacao(self):
        if self.configurado:
            return {"estado": "configurado", "texto": "Credenciais presentes. Consulta real habilitada (não testada pela equipe)."}
        return {
            "estado": "pendente",
            "texto": "Sem credenciais. Defina COPERNICUS_CLIENT_ID e COPERNICUS_CLIENT_SECRET no .env.",
        }

    # ------------------------------------------------------------------
    def _obter_token(self):
        if not self.configurado:
            raise IntegracaoNaoConfigurada("Integração com o Sentinel-2 não configurada.")
        if self._token and time.time() < self._expira - 30:
            return self._token
        try:
            r = requests.post(
                settings.COPERNICUS_TOKEN_URL,
                data={
                    "grant_type": "client_credentials",
                    "client_id": settings.COPERNICUS_CLIENT_ID,
                    "client_secret": settings.COPERNICUS_CLIENT_SECRET,
                },
                timeout=30,
            )
            r.raise_for_status()
        except requests.RequestException as exc:
            raise ErroIntegracao(f"Falha ao autenticar no Copernicus: {exc}") from exc
        dados = r.json()
        ServicoSentinel2._token = dados["access_token"]
        ServicoSentinel2._expira = time.time() + float(dados.get("expires_in", 300))
        return self._token

    def _post(self, caminho, corpo, aceitar="application/json"):
        token = self._obter_token()
        try:
            r = requests.post(
                f"{settings.COPERNICUS_SH_URL}{caminho}",
                json=corpo,
                headers={"Authorization": f"Bearer {token}", "Accept": aceitar},
                timeout=120,
            )
            r.raise_for_status()
        except requests.RequestException as exc:
            raise ErroIntegracao(f"Falha na consulta ao Sentinel-2: {exc}") from exc
        return r

    # ------------------------------------------------------------------
    def estatisticas_ndvi(self, geometria, inicio: date, fim: date, intervalo="P10D"):
        """Retorna lista de dicts {inicio, fim, ndvi_medio, amostras, sem_dado} vindos da Statistical API."""
        g = geo.carregar(geometria)
        corpo = {
            "input": {
                "bounds": {"geometry": g, "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
                "data": [{"type": "sentinel-2-l2a", "dataFilter": {"mosaickingOrder": "leastCC"}}],
            },
            "aggregation": {
                "timeRange": {"from": f"{inicio.isoformat()}T00:00:00Z", "to": f"{fim.isoformat()}T23:59:59Z"},
                "aggregationInterval": {"of": intervalo},
                "evalscript": EVALSCRIPT_NDVI_ESTATISTICA,
                "resx": 0.0001,
                "resy": 0.0001,
            },
        }
        resposta = self._post("/api/v1/statistics", corpo).json()
        saida = []
        for item in resposta.get("data", []):
            stats = item.get("outputs", {}).get("ndvi", {}).get("bands", {}).get("B0", {}).get("stats", {})
            media = stats.get("mean")
            if media in (None, "NaN"):
                continue
            saida.append(
                {
                    "inicio": item["interval"]["from"][:10],
                    "fim": item["interval"]["to"][:10],
                    "ndvi_medio": float(media),
                    "amostras": stats.get("sampleCount"),
                    "sem_dado": stats.get("noDataCount"),
                }
            )
        return saida

    def imagem(self, geometria, inicio: date, fim: date, tipo="cor", largura=768):
        """PNG da área (cor verdadeira ou NDVI classificado), mosaico com menor cobertura de nuvens."""
        g = geo.carregar(geometria)
        caixa = geo.bbox(g)
        proporcao = (caixa[3] - caixa[1]) / max(caixa[2] - caixa[0], 1e-9)
        corpo = {
            "input": {
                "bounds": {"bbox": list(caixa), "properties": {"crs": "http://www.opengis.net/def/crs/OGC/1.3/CRS84"}},
                "data": [
                    {
                        "type": "sentinel-2-l2a",
                        "dataFilter": {
                            "timeRange": {"from": f"{inicio.isoformat()}T00:00:00Z", "to": f"{fim.isoformat()}T23:59:59Z"},
                            "mosaickingOrder": "leastCC",
                        },
                    }
                ],
            },
            "output": {
                "width": largura,
                "height": max(64, int(largura * proporcao)),
                "responses": [{"identifier": "default", "format": {"type": "image/png"}}],
            },
            "evalscript": EVALSCRIPT_COR_VERDADEIRA if tipo == "cor" else EVALSCRIPT_NDVI_IMAGEM,
        }
        return self._post("/api/v1/process", corpo, aceitar="image/png").content


sentinel2 = ServicoSentinel2()
