/* SoftFix — Utilidades JS ligeras (Tema, Zoom Galería, PIN Toggle, Cámara Web) */

async function toggleQuickTheme() {
  const html = document.documentElement;
  const next = html.getAttribute("data-theme") === "oscuro" ? "claro" : "oscuro";
  html.setAttribute("data-theme", next);
  try {
    await fetch("/configuracion/preferencias-rapidas", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ tema: next }),
    });
  } catch (e) { /* modo offline o sin sesión */ }
}

function togglePinVisibility(inputId, btn) {
  const input = document.getElementById(inputId);
  if (!input) return;
  if (input.type === "password") {
    input.type = "text";
    if (btn) btn.textContent = "🙈 Ocultar";
  } else {
    input.type = "password";
    if (btn) btn.textContent = "👁 Ver";
  }
}

function openImageZoom(src, caption) {
  const modal = document.getElementById("zoomModal");
  const img = document.getElementById("zoomModalImg");
  const cap = document.getElementById("zoomModalCap");
  if (!modal || !img) return;
  img.src = src;
  if (cap) cap.textContent = caption || "";
  modal.classList.add("open");
}

function closeImageZoom() {
  const modal = document.getElementById("zoomModal");
  if (modal) modal.classList.remove("open");
}

document.addEventListener("keydown", (ev) => {
  if (ev.key === "Escape") closeImageZoom();
});
