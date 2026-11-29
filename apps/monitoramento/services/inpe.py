"""Adaptador para os focos de calor do INPE (Programa Queimadas).

O INPE publica arquivos CSV diários de focos no servidor de dados do Programa
Queimadas. O endereço fica em INPE_FOCOS_CSV_URL ({data} = AAAAMMDD) para
poder ser corrigido sem mexer no código.

Situação: implementado, mas DESLIGADO por padrão (INPE_FOCOS_ATIVO=false).
Na máquina de desenvolvimento o servidor não respondeu (tempo esgotado), então
o endereço e o layout das colunas precisam ser CONFERIDOS antes do uso.
O leitor aceita nomes de coluna alternativos para lat/lon/data/satélite.

Um foco de calor é uma detecção térmica por satélite. Ele vira um alerta do tipo
"Possível foco de calor", nunca "incêndio".
"""
import csv
import io
import logging
from datetime import date, datetime, timezone as dt_tz

import requests
from django.conf import settings
from django.utils import timezone

from apps.core import geo

log = logging.getLogger("apps.monitoramento")

COLUNAS = {
    "lat": ("lat", "latitude"),
    "lon": ("lon", "longitude"),
    "data": ("data_hora_gmt", "datahora", "data_hora", "data_pas", "data"),
    "satelite": ("satelite", "satellite"),
    "id": ("id", "foco_id"),
}


class IntegracaoNaoConfigurada(Exception):
    pass


class ErroIntegracao(Exception):
    pass


def _coluna(cabecalho, chave):
    normal = {c.strip().lower(): c for c in cabecalho}
    for candidato in COLUNAS[chave]:
        if candidato in normal:
            return normal[candidato]
    return None


def _data_hora(texto):
    for formato in ("%Y-%m-%d %H:%M:%S", "%Y/%m/%d %H:%M:%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M"):
        try:
            return datetime.strptime(texto.strip(), formato).replace(tzinfo=dt_tz.utc)
        except (ValueError, AttributeError):
            continue
    return None


class ServicoFocosINPE:
    nome = "INPE · focos de calor (Programa Queimadas)"

    @property
    def configurado(self):
        return settings.INPE_FOCOS_ATIVO and bool(settings.INPE_FOCOS_CSV_URL)

    def situacao(self):
        if self.configurado:
            return {"estado": "configurado", "texto": "Importação habilitada. Endereço e colunas a conferir no primeiro uso."}
        return {
            "estado": "pendente",
            "texto": "Desligada. Defina INPE_FOCOS_ATIVO=true (dado público, sem credencial) após conferir o endereço.",
        }

    def baixar(self, dia: date):
        if not self.configurado:
            raise IntegracaoNaoConfigurada("Importação de focos do INPE desligada.")
        url = settings.INPE_FOCOS_CSV_URL.format(data=dia.strftime("%Y%m%d"))
        try:
            r = requests.get(url, timeout=60)
            r.raise_for_status()
        except requests.RequestException as exc:
            raise ErroIntegracao(f"Não foi possível baixar os focos do INPE ({url}): {exc}") from exc
        return url, r.content.decode("utf-8-sig", errors="replace")

    def ler_focos(self, conteudo_csv):
        leitor = csv.DictReader(io.StringIO(conteudo_csv))
        cab = leitor.fieldnames or []
        c_lat, c_lon = _coluna(cab, "lat"), _coluna(cab, "lon")
        if not c_lat or not c_lon:
            raise ErroIntegracao(f"Colunas de latitude/longitude não encontradas. Cabeçalho recebido: {cab}")
        c_data, c_sat, c_id = _coluna(cab, "data"), _coluna(cab, "satelite"), _coluna(cab, "id")
        focos = []
        for linha in leitor:
            try:
                lat, lon = float(linha[c_lat]), float(linha[c_lon])
            except (TypeError, ValueError):
                continue
            focos.append(
                {
                    "lat": lat,
                    "lon": lon,
                    "data": _data_hora(linha.get(c_data, "")) if c_data else None,
                    "satelite": (linha.get(c_sat) or "").strip() if c_sat else "",
                    "id": (linha.get(c_id) or "").strip() if c_id else "",
                }
            )
        return focos

    def cruzar_com_propriedades(self, focos, propriedades, raio_km=None):
        """Retorna [(propriedade, foco, distancia_km)] para focos dentro do raio de cada polígono."""
        raio = settings.INPE_RAIO_BUSCA_KM if raio_km is None else raio_km
        encontrados = []
        for p in propriedades:
            if not p.geometria:
                continue
            caixa = geo.bbox(p.geometria)
            margem = raio / 100 + 0.01
            for f in focos:
                if not (caixa[0] - margem <= f["lon"] <= caixa[2] + margem and caixa[1] - margem <= f["lat"] <= caixa[3] + margem):
                    continue
                d = geo.distancia_ao_poligono_km(f["lat"], f["lon"], p.geometria)
                if d <= raio:
                    encontrados.append((p, f, d))
        return encontrados

    def importar(self, dia: date, propriedades, usuario=None):
        """Baixa, cruza e cria alertas. Retorna (url, total_focos, alertas_criados)."""
        from apps.monitoramento.models import Alerta, FonteDado

        url, conteudo = self.baixar(dia)
        focos = self.ler_focos(conteudo)
        criados = []
        for p, f, d in self.cruzar_com_propriedades(focos, propriedades):
            ref = f"INPE {f['satelite']} {f['id'] or ''} {f['lat']:.5f},{f['lon']:.5f} {f['data'] or dia}".strip()
            if Alerta.objects.filter(propriedade=p, referencia_fonte=ref).exists():
                continue
            local = "dentro do polígono" if d == 0 else f"a {d:.1f} km do limite"
            criados.append(
                Alerta.objects.create(
                    propriedade=p,
                    tipo=Alerta.Tipo.FOCO_CALOR,
                    titulo=f"Possível foco de calor {local}",
                    descricao=(
                        f"Foco de calor detectado pelo satélite {f['satelite'] or 'não informado'} em {dia:%d/%m/%Y}, "
                        f"{local}. Detecção térmica: não confirma incêndio. Recomenda-se contato com o agricultor e vistoria."
                    ),
                    data=f["data"] or timezone.make_aware(datetime.combine(dia, datetime.min.time())),
                    latitude=round(f["lat"], 6),
                    longitude=round(f["lon"], 6),
                    fonte=FonteDado.INPE,
                    referencia_fonte=ref[:200],
                    prioridade=Alerta.Prioridade.ALTA if d == 0 else Alerta.Prioridade.MEDIA,
                    demonstrativo=False,
                    criado_por=usuario,
                )
            )
        return url, len(focos), criados


focos_inpe = ServicoFocosINPE()
