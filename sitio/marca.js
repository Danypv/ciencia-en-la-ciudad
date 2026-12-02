// Menú de la cabecera de DE+ en pantallas pequeñas: el botón de tres barras lo abre y lo cierra.
document.querySelectorAll(".boton-menu").forEach((boton) => {
  const menu = document.getElementById(boton.getAttribute("aria-controls"));
  if (!menu) return;
  const cerrar = () => {
    menu.classList.remove("abierto");
    boton.setAttribute("aria-expanded", "false");
    boton.setAttribute("aria-label", "Abrir menú");
  };
  boton.addEventListener("click", () => {
    const abrir = !menu.classList.contains("abierto");
    menu.classList.toggle("abierto", abrir);
    boton.setAttribute("aria-expanded", String(abrir));
    boton.setAttribute("aria-label", abrir ? "Cerrar menú" : "Abrir menú");
  });
  menu.addEventListener("click", (e) => { if (e.target.closest("a")) cerrar(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") cerrar(); });
});
