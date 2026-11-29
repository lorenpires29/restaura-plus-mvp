/* Restaura+ · padrões dos gráficos (Chart.js) */
(function () {
  "use strict";
  if (!window.Chart) return;

  const PALETA = ["#22603f", "#b9d531", "#3f9262", "#c69b5b", "#4f8fa3", "#8dbf59", "#1d4f3a", "#e6d28f", "#a86b12", "#9fc9a9"];
  Chart.defaults.font.family = '"Inter", "Segoe UI", system-ui, sans-serif';
  Chart.defaults.font.size = 12;
  Chart.defaults.color = "#68756e";
  Chart.defaults.borderColor = "#eceee8";
  Chart.defaults.plugins.legend.labels.boxWidth = 10;
  Chart.defaults.plugins.legend.labels.boxHeight = 10;
  Chart.defaults.plugins.legend.position = "bottom";
  Chart.defaults.plugins.tooltip.backgroundColor = "#0f2e22";
  Chart.defaults.plugins.tooltip.padding = 10;
  Chart.defaults.plugins.tooltip.cornerRadius = 4;
  Chart.defaults.maintainAspectRatio = false;
  Chart.defaults.elements.bar.borderRadius = 2;
  Chart.defaults.elements.line.tension = 0.25;
  Chart.defaults.elements.point.radius = 3;

  const brl = (v) => "R$ " + Number(v).toLocaleString("pt-BR", { maximumFractionDigits: 0 });
  const numero = (v, c) => Number(v).toLocaleString("pt-BR", { maximumFractionDigits: c === undefined ? 1 : c });

  function dados(id) {
    const el = document.getElementById(id);
    return el ? JSON.parse(el.textContent) : null;
  }

  function vazio(canvas, texto) {
    const caixa = canvas.parentElement;
    caixa.innerHTML = '<div class="vazio" style="padding:60px 10px"><p>' + texto + "</p></div>";
  }

  function criar(idCanvas, config, textoVazio) {
    const c = document.getElementById(idCanvas);
    if (!c) return null;
    const temDados = config.data.datasets.some((d) => d.data && d.data.some((v) => v !== null && v !== 0 && v !== undefined));
    if (!temDados) {
      vazio(c, textoVazio || "Ainda não há dados suficientes para este gráfico.");
      return null;
    }
    return new Chart(c, config);
  }

  window.RestauraGrafico = { PALETA, brl, numero, dados, criar };
})();
