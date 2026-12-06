/* Ẹ̀rí review screen: small progressive enhancements. Every page works without this file.
   No inline scripts or styles (the Content-Security-Policy forbids them); positions are set through the DOM. */
(() => {
  "use strict";
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));
  const store = {
    get(k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set(k, v) { try { localStorage.setItem(k, v); } catch (e) { /* private mode */ } }
  };

  /* show/hide the reviewer key */
  $$("[data-reveal]").forEach(btn => {
    const input = document.getElementById(btn.dataset.reveal);
    if (!input) return;
    btn.hidden = false;
    btn.addEventListener("click", () => {
      const show = input.type === "password";
      input.type = show ? "text" : "password";
      btn.textContent = show ? btn.dataset.hide : btn.dataset.show;
    });
  });

  /* searching state: keep the form, show what is happening while the server works */
  $$("form[data-searching]").forEach(form => {
    form.addEventListener("submit", () => {
      const box = form.querySelector(".searching");
      if (box) box.hidden = false;
      $$("button[type=submit]", form).forEach(b => { b.disabled = true; });
    });
  });

  /* Back button: the browser may restore the page as it was left, with the search still "running" */
  window.addEventListener("pageshow", e => {
    if (!e.persisted) return;
    $$("form[data-searching]").forEach(form => {
      const box = form.querySelector(".searching");
      if (box) box.hidden = true;
      $$("button[type=submit]", form).forEach(b => { b.disabled = false; });
    });
  });

  /* drop, paste, choose, camera, preview */
  const drop = document.querySelector("[data-drop]");
  if (drop) {
    const form = drop.closest("form");
    const file = drop.querySelector("[data-file]");
    const camera = drop.querySelector("[data-camera]");
    const empty = drop.querySelector(".drop-empty");
    const preview = drop.querySelector(".drop-preview");
    const img = drop.querySelector("[data-preview]");
    const fileError = form.querySelector("[data-file-error]");
    form.querySelector("[data-camera-label]").hidden = false;
    let url = null;
    const ok = f => f && /^image\/(jpeg|png|webp)$/.test(f.type);
    const use = f => {
      if (!f) return;
      fileError.hidden = ok(f);
      if (!ok(f)) { file.value = ""; empty.hidden = false; preview.hidden = true; return; }
      const dt = new DataTransfer();
      dt.items.add(f);
      file.files = dt.files;
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(f);
      img.src = url;
      empty.hidden = true;
      preview.hidden = false;
      preview.querySelector("button[type=submit]").focus();
    };
    file.addEventListener("change", () => use(file.files[0]));
    if (camera) camera.addEventListener("change", () => use(camera.files[0]));
    ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", e => use(e.dataTransfer.files[0]));
    document.addEventListener("paste", e => {
      const item = Array.from((e.clipboardData && e.clipboardData.items) || []).find(i => i.type.startsWith("image/"));
      if (item) { e.preventDefault(); use(item.getAsFile()); }
    });
    form.addEventListener("submit", e => { if (!file.files.length) e.preventDefault(); });
  }

  /* evidence stage: place matched points, toggle them, switch views on phones */
  const stage = document.querySelector("[data-stage]");
  if (stage) {
    const place = shot => {
      const im = shot.querySelector("img");
      if (im && im.naturalHeight > im.naturalWidth * 1.25) shot.classList.add("tall");
      $$(".pt", shot).forEach(pt => {
        pt.style.left = pt.dataset.x + "%";
        pt.style.top = pt.dataset.y + "%";
        pt.classList.add("placed");
      });
    };
    $$(".shot", stage).forEach(shot => {
      const im = shot.querySelector("img");
      if (!im) return;
      if (im.complete && im.naturalWidth) place(shot);
      else im.addEventListener("load", () => place(shot), { once: true });
      im.addEventListener("error", () => {
        const box = document.createElement("div");
        box.className = "shot-missing";
        box.textContent = im.alt;
        shot.replaceWith(box);
      }, { once: true });
    });

    const toggle = document.querySelector("[data-points-toggle]");
    const setPts = on => {
      stage.classList.toggle("pts-on", on);
      if (toggle) toggle.setAttribute("aria-pressed", String(on));
      store.set("eri.points", on ? "1" : "0");
    };
    setPts(store.get("eri.points") !== "0");
    if (toggle) { toggle.hidden = false; toggle.addEventListener("click", () => setPts(stage.classList.contains("pts-on") === false)); }

    const seg = document.querySelector("[data-seg]");
    if (seg) {
      seg.hidden = false;
      $$("button", seg).forEach(b => b.addEventListener("click", () => {
        stage.dataset.view = b.dataset.view;
        $$("button", seg).forEach(x => x.setAttribute("aria-pressed", String(x === b)));
      }));
    }
  }
})();
