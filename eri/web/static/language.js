/* Language menu: close it on Escape or a click elsewhere. Choosing a language is a plain form. */
(() => {
  "use strict";
  const menu = document.querySelector("[data-lang-menu]");
  if (!menu) return;
  document.addEventListener("click", e => { if (!menu.contains(e.target)) menu.open = false; });
  menu.addEventListener("keydown", e => {
    if (e.key === "Escape" && menu.open) { menu.open = false; menu.querySelector("summary").focus(); }
  });
})();
