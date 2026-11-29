"""Processamento geográfico simples em Python puro.

Os polígonos são guardados como GeoJSON (WGS84, EPSG:4326). As funções abaixo
bastam para áreas de propriedades rurais (alguns km²). Na migração para PostGIS,
estes cálculos passam para o banco (ST_Area em geography, ST_Contains etc.).
"""
import json
import math

RAIO_TERRA_M = 6_371_008.8


def carregar(geometria):
    if not geometria:
        return None
    if isinstance(geometria, str):
        try:
            geometria = json.loads(geometria)
        except (TypeError, ValueError):
            return None
    if geometria.get("type") == "Feature":
        geometria = geometria.get("geometry")
    if geometria and geometria.get("type") == "FeatureCollection":
        feats = geometria.get("features") or []
        geometria = feats[0]["geometry"] if feats else None
    return geometria


def aneis(geometria):
    """Retorna a lista de anéis externos (lon, lat) de Polygon ou MultiPolygon."""
    g = carregar(geometria)
    if not g:
        return []
    if g["type"] == "Polygon":
        return [g["coordinates"][0]]
    if g["type"] == "MultiPolygon":
        return [poligono[0] for poligono in g["coordinates"]]
    return []


def validar_poligono(geometria):
    """Devolve mensagem de erro ou None."""
    g = carregar(geometria)
    if not g:
        return "Geometria vazia ou em formato inválido (esperado GeoJSON)."
    if g.get("type") not in {"Polygon", "MultiPolygon"}:
        return "A delimitação precisa ser um polígono."
    for anel in aneis(g):
        if len(anel) < 4:
            return "O polígono precisa de pelo menos três vértices."
        for lon, lat, *_ in anel:
            if not (-180 <= lon <= 180 and -90 <= lat <= 90):
                return "Há coordenadas fora do intervalo válido."
    return None


def _area_anel_m2(anel):
    if len(anel) < 4:
        return 0.0
    lat0 = math.radians(sum(p[1] for p in anel) / len(anel))
    pontos = [
        (math.radians(lon) * RAIO_TERRA_M * math.cos(lat0), math.radians(lat) * RAIO_TERRA_M)
        for lon, lat, *_ in anel
    ]
    soma = 0.0
    for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
        soma += x1 * y2 - x2 * y1
    return abs(soma) / 2.0


def area_ha(geometria):
    return round(sum(_area_anel_m2(a) for a in aneis(geometria)) / 10_000, 2)


def centroide(geometria):
    pontos = [p for anel in aneis(geometria) for p in anel[:-1]]
    if not pontos:
        return None
    return (sum(p[1] for p in pontos) / len(pontos), sum(p[0] for p in pontos) / len(pontos))  # (lat, lon)


def bbox(geometria):
    pontos = [p for anel in aneis(geometria) for p in anel]
    if not pontos:
        return None
    lons = [p[0] for p in pontos]
    lats = [p[1] for p in pontos]
    return (min(lons), min(lats), max(lons), max(lats))


def ponto_no_poligono(lat, lon, geometria):
    for anel in aneis(geometria):
        dentro = False
        j = len(anel) - 1
        for i in range(len(anel)):
            xi, yi = anel[i][0], anel[i][1]
            xj, yj = anel[j][0], anel[j][1]
            if (yi > lat) != (yj > lat) and lon < (xj - xi) * (lat - yi) / ((yj - yi) or 1e-12) + xi:
                dentro = not dentro
            j = i
        if dentro:
            return True
    return False


def distancia_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dphi = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * RAIO_TERRA_M * math.asin(math.sqrt(a)) / 1000


def distancia_ao_poligono_km(lat, lon, geometria):
    """Distância aproximada do ponto ao polígono (0 se estiver dentro)."""
    if ponto_no_poligono(lat, lon, geometria):
        return 0.0
    menor = None
    for anel in aneis(geometria):
        for p_lon, p_lat, *_ in anel:
            d = distancia_km(lat, lon, p_lat, p_lon)
            menor = d if menor is None else min(menor, d)
    return menor if menor is not None else float("inf")


def retangulo(lat_centro, lon_centro, largura_m, altura_m, deslocamento_m=(0, 0)):
    """Gera um polígono retangular (usado nos dados demonstrativos)."""
    dlat = altura_m / 2 / 111_320
    dlon = largura_m / 2 / (111_320 * math.cos(math.radians(lat_centro)))
    clat = lat_centro + deslocamento_m[1] / 111_320
    clon = lon_centro + deslocamento_m[0] / (111_320 * math.cos(math.radians(lat_centro)))
    anel = [
        [round(clon - dlon, 6), round(clat - dlat, 6)],
        [round(clon + dlon, 6), round(clat - dlat, 6)],
        [round(clon + dlon, 6), round(clat + dlat, 6)],
        [round(clon - dlon, 6), round(clat + dlat, 6)],
        [round(clon - dlon, 6), round(clat - dlat, 6)],
    ]
    return {"type": "Polygon", "coordinates": [anel]}
