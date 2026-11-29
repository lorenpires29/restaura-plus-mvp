/* Restaura+ · comportamento da interface (sem dependências) */
(function () {
  "use strict";
  const app = document.querySelector(".app");

  // Sidebar recolhível (preferência salva no navegador)
  if (app && localStorage.getItem("sidebar-recolhida") === "1" && window.innerWidth > 920) {
    app.classList.add("recolhida");
  }
  document.querySelectorAll("[data-recolher]").forEach((b) =>
    b.addEventListener("click", () => {
      if (window.innerWidth <= 920) {
        app.classList.toggle("menu-aberto");
      } else {
        app.classList.toggle("recolhida");
        localStorage.setItem("sidebar-recolhida", app.classList.contains("recolhida") ? "1" : "0");
        setTimeout(() => window.dispatchEvent(new Event("resize")), 220);
      }
    })
  );
  document.querySelectorAll(".sombra-movel").forEach((s) => s.addEventListener("click", () => app.classList.remove("menu-aberto")));

  // Menus suspensos
  document.querySelectorAll("[data-suspenso]").forEach((botao) => {
    const alvo = document.getElementById(botao.dataset.suspenso);
    botao.addEventListener("click", (e) => {
      e.stopPropagation();
      document.querySelectorAll(".suspenso.aberto").forEach((s) => s !== alvo && s.classList.remove("aberto"));
      alvo.classList.toggle("aberto");
    });
  });
  document.addEventListener("click", (e) => {
    document.querySelectorAll(".suspenso.aberto").forEach((s) => {
      if (!s.contains(e.target)) s.classList.remove("aberto");
    });
  });

  // Toasts
  window.toast = function (texto, tipo) {
    let area = document.querySelector(".toasts");
    if (!area) {
      area = document.createElement("div");
      area.className = "toasts";
      document.body.appendChild(area);
    }
    const t = document.createElement("div");
    t.className = "toast " + (tipo || "");
    t.setAttribute("role", "status");
    const icone = tipo === "erro" ? '<path d="M12 3 2 20h20L12 3Z"/><path d="M12 10v4"/><path d="M12 17h.01"/>' : '<path d="m5 12 5 5 9-10"/>';
    t.innerHTML = '<svg class="ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">' + icone + "</svg><span></span><button aria-label=\"Fechar\">×</button>";
    t.querySelector("span").textContent = texto;
    t.querySelector("button").addEventListener("click", () => fechar(t));
    area.appendChild(t);
    setTimeout(() => fechar(t), tipo === "erro" ? 9000 : 5000);
  };
  function fechar(t) {
    t.classList.add("saindo");
    setTimeout(() => t.remove(), 260);
  }
  document.querySelectorAll(".toasts .toast").forEach((t) => {
    t.querySelector("button")?.addEventListener("click", () => fechar(t));
    setTimeout(() => fechar(t), t.classList.contains("erro") ? 9000 : 5000);
  });

  // Modais (<dialog>)
  document.querySelectorAll("[data-abrir-modal]").forEach((b) =>
    b.addEventListener("click", (e) => {
      e.preventDefault();
      const d = document.getElementById(b.dataset.abrirModal);
      if (!d) return;
      if (b.dataset.acao) {
        const f = d.querySelector("form");
        if (f) f.action = b.dataset.acao;
      }
      if (b.dataset.texto) {
        const alvo = d.querySelector("[data-texto-alvo]");
        if (alvo) alvo.textContent = b.dataset.texto;
      }
      d.showModal();
    })
  );
  document.querySelectorAll("dialog.modal").forEach((d) => {
    d.querySelectorAll("[data-fechar]").forEach((b) => b.addEventListener("click", () => d.close()));
    d.addEventListener("click", (e) => {
      if (e.target === d) d.close();
    });
    if (d.dataset.abrirAoCarregar === "1") d.showModal();
  });

  // Filtros: enviar ao trocar seleção
  document.querySelectorAll("form.filtros select").forEach((s) => s.addEventListener("change", () => s.form.submit()));

  // Evitar envio duplo
  document.querySelectorAll("form").forEach((f) =>
    f.addEventListener("submit", () => {
      const b = f.querySelector("button[type=submit]:not([data-livre])");
      if (b) setTimeout(() => (b.disabled = true), 0);
    })
  );
})();
