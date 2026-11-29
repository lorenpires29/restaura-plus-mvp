/* Restaura+ · mapas com Leaflet
   Camadas de base públicas: OpenStreetMap e Esri World Imagery (mosaico de
   imagens com data variável, não controlada pela plataforma). */
(function () {
  "use strict";

  const CORES_STATUS = {
    CADASTRADA: "#8d978f", EM_ANALISE: "#a86b12", APROVADA: "#2a6478",
    EM_RESTAURACAO: "#3f9262", EM_MONITORAMENTO: "#22603f", SUSPENSA: "#b4382b",
  };
  const CORES_ZONA = {
    VEGETACAO: "#2f7a4f", DEGRADADA: "#c69b5b", RESTAURACAO: "#b9d531",
    PRODUCAO: "#e6d28f", APP: "#4f8fa3", OUTRO: "#d5d9cf",
  };
  const CORES_PRIORIDADE = { ALTA: "#b4382b", MEDIA: "#a86b12", BAIXA: "#68756e" };

  function bases() {
    return {
      "Satélite (Esri World Imagery)": L.tileLayer(
        "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}",
        { maxZoom: 19, attribution: "Imagens © Esri, Maxar, Earthstar Geographics" }
      ),
      "Mapa (OpenStreetMap)": L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
        maxZoom: 19,
        attribution: "© colaboradores do OpenStreetMap",
      }),
    };
  }

  function criar(el, opcoes) {
    opcoes = opcoes || {};
    const mapa = L.map(el, { zoomControl: true, scrollWheelZoom: opcoes.rolar !== false }).setView(opcoes.centro || [-13.5, -56], opcoes.zoom || 6);
    const b = bases();
    const inicial = opcoes.base === "mapa" ? b["Mapa (OpenStreetMap)"] : b["Satélite (Esri World Imagery)"];
    inicial.addTo(mapa);
    mapa._bases = b;
    L.control.scale({ imperial: false }).addTo(mapa);
    return mapa;
  }

  function ndviCor(v) {
    if (v === null || v === undefined) return "#8d978f";
    if (v < 0.2) return "#c69b5b";
    if (v < 0.4) return "#d9d873";
    if (v < 0.6) return "#8dbf59";
    return "#1f7338";
  }

  function popupPropriedade(p) {
    const ndvi = p.ndvi !== null && p.ndvi !== undefined ? p.ndvi.toFixed(2).replace(".", ",") : "sem leitura";
    return (
      "<h4>" + escapar(p.nome) + "</h4>" +
      '<div class="mudo">' + escapar(p.municipio) + " · " + escapar(p.status_rotulo) + "</div>" +
      "<div style=\"margin-top:6px\">Área total: <b>" + p.area_total + " ha</b><br>Em restauração: <b>" + p.area_restauracao + " ha</b><br>NDVI recente: <b>" + ndvi + "</b>" +
      (p.ndvi_fonte ? ' <span class="selo-demo">' + escapar(p.ndvi_fonte) + "</span>" : "") +
      (p.alertas ? '<br><span style="color:#b4382b">Alertas ativos: <b>' + p.alertas + "</b></span>" : "") +
      "</div>" +
      (p.url ? '<div style="margin-top:8px"><a href="' + p.url + '">Abrir propriedade →</a></div>' : "")
    );
  }

  function escapar(t) {
    return String(t == null ? "" : t).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
  }

  /** Desenha propriedades. dados = {propriedades:[{geometria,...}], zonas:[], alertas:[]} */
  function desenhar(mapa, dados, opcoes) {
    opcoes = opcoes || {};
    const grupos = {};
    const limites = [];

    const gProp = L.layerGroup();
    (dados.propriedades || []).forEach((p) => {
      let camada;
      const cor = opcoes.colorirPor === "ndvi" ? ndviCor(p.ndvi) : CORES_STATUS[p.status] || "#22603f";
      if (p.geometria) {
        camada = L.geoJSON(p.geometria, {
          style: { color: opcoes.colorirPor === "ndvi" ? "#ffffff" : cor, weight: 2, fillColor: cor, fillOpacity: opcoes.colorirPor === "ndvi" ? 0.55 : 0.18 },
        });
        limites.push(camada.getBounds());
      } else if (p.lat && p.lon) {
        camada = L.circleMarker([p.lat, p.lon], { radius: 8, color: "#fff", weight: 2, fillColor: cor, fillOpacity: 1 });
        limites.push(L.latLngBounds([p.lat, p.lon], [p.lat, p.lon]));
      }
      if (camada) {
        camada.bindPopup(popupPropriedade(p));
        camada.bindTooltip(p.nome, { direction: "top", sticky: true });
        gProp.addLayer(camada);
      }
      // marcador no centro: mantém a propriedade visível em zoom regional/estadual
      if (p.geometria && p.lat && p.lon) {
        const ponto = L.circleMarker([p.lat, p.lon], { radius: 7, color: "#fff", weight: 2, fillColor: cor === "#ffffff" ? "#22603f" : cor, fillOpacity: 1 });
        ponto.bindPopup(popupPropriedade(p));
        ponto.bindTooltip(p.nome, { direction: "top" });
        ponto._ehCentro = true;
        gProp.addLayer(ponto);
      }
      if (opcoes.rotulos !== false && p.lat && p.lon && !p.geometria) return;
    });
    gProp.addTo(mapa);
    grupos["Propriedades"] = gProp;
    function alternarCentros() {
      const longe = mapa.getZoom() < 13;
      gProp.eachLayer((l) => {
        if (!l._ehCentro) return;
        if (longe && !mapa.hasLayer(l) && mapa.hasLayer(gProp)) l.addTo(mapa);
        l.setStyle({ opacity: longe ? 1 : 0, fillOpacity: longe ? 1 : 0 });
        if (l._path) l._path.style.pointerEvents = longe ? "auto" : "none";
      });
    }
    mapa.on("zoomend", alternarCentros);
    mapa.whenReady(() => setTimeout(alternarCentros, 0));

    if (dados.zonas && dados.zonas.length) {
      const gZona = L.layerGroup();
      dados.zonas.forEach((z) => {
        L.geoJSON(z.geometria, {
          style: { color: CORES_ZONA[z.classe] || "#888", weight: 1, fillColor: CORES_ZONA[z.classe] || "#888", fillOpacity: 0.45, dashArray: z.classe === "RESTAURACAO" ? "4 3" : null },
        })
          .bindTooltip(z.rotulo + " · " + z.area + " ha", { sticky: true })
          .addTo(gZona);
      });
      if (opcoes.zonasVisiveis !== false) gZona.addTo(mapa);
      grupos["Uso do solo (zonas delimitadas)"] = gZona;
    }

    if (dados.alertas && dados.alertas.length) {
      const gAlerta = L.layerGroup();
      dados.alertas.forEach((a) => {
        if (!a.lat || !a.lon) return;
        const icone = L.divIcon({
          className: "",
          html: '<div class="marcador-alerta" style="background:' + (CORES_PRIORIDADE[a.prioridade] || "#a86b12") + '">!</div>',
          iconSize: [22, 22],
          iconAnchor: [11, 11],
        });
        L.marker([a.lat, a.lon], { icon: icone })
          .bindPopup(
            "<h4>" + escapar(a.titulo) + "</h4><div class=\"mudo\">" + escapar(a.tipo) + " · " + escapar(a.data) + "</div>" +
              "<div style=\"margin-top:4px\">Fonte: " + escapar(a.fonte) + "<br>Status: " + escapar(a.status) + "</div>" +
              (a.url ? '<div style="margin-top:8px"><a href="' + a.url + '">Abrir alerta →</a></div>' : "")
          )
          .addTo(gAlerta);
      });
      gAlerta.addTo(mapa);
      grupos["Alertas ativos"] = gAlerta;
    }

    L.control.layers(mapa._bases, grupos, { collapsed: window.innerWidth < 700 }).addTo(mapa);
    if (limites.length) {
      let total = limites[0];
      limites.slice(1).forEach((b) => (total = total.extend(b)));
      mapa.fitBounds(total.pad(opcoes.margem || 0.15), { maxZoom: opcoes.zoomMaximo || 15 });
    }
    return grupos;
  }

  /** Editor de polígono ligado a um <textarea> com GeoJSON. */
  function editor(el, campo, opcoes) {
    opcoes = opcoes || {};
    const mapa = criar(el, { centro: opcoes.centro, zoom: opcoes.zoom || 5 });
    const desenhados = new L.FeatureGroup().addTo(mapa);
    function carregar() {
      desenhados.clearLayers();
      if (!campo.value.trim()) return;
      try {
        const g = JSON.parse(campo.value);
        L.geoJSON(g, { style: { color: "#b9d531", weight: 2, fillOpacity: 0.2 } }).eachLayer((l) => desenhados.addLayer(l));
        if (desenhados.getLayers().length) mapa.fitBounds(desenhados.getBounds().pad(0.2));
      } catch (e) {
        /* GeoJSON inválido: o servidor valida e mostra o erro */
      }
    }
    carregar();
    if (L.Control.Draw) {
      L.drawLocal.draw.toolbar.buttons.polygon = "Desenhar a delimitação";
      L.drawLocal.draw.handlers.polygon.tooltip = { start: "Clique para iniciar o polígono.", cont: "Clique para continuar.", end: "Clique no primeiro ponto para fechar." };
      L.drawLocal.edit.toolbar.buttons = { edit: "Editar vértices", editDisabled: "Nada para editar", remove: "Apagar", removeDisabled: "Nada para apagar" };
      mapa.addControl(
        new L.Control.Draw({
          draw: { polygon: { allowIntersection: false, showArea: true, metric: ["ha"] }, polyline: false, rectangle: false, circle: false, marker: false, circlemarker: false },
          edit: { featureGroup: desenhados },
        })
      );
      function salvar() {
        const camadas = desenhados.getLayers();
        campo.value = camadas.length ? JSON.stringify(camadas[0].toGeoJSON().geometry) : "";
        campo.dispatchEvent(new Event("change"));
      }
      mapa.on(L.Draw.Event.CREATED, (e) => {
        desenhados.clearLayers();
        desenhados.addLayer(e.layer);
        salvar();
      });
      mapa.on(L.Draw.Event.EDITED, salvar);
      mapa.on(L.Draw.Event.DELETED, salvar);
    }
    campo.addEventListener("input", carregar);
    return mapa;
  }

  window.RestauraMapa = { criar, desenhar, editor, ndviCor, CORES_ZONA };
})();
