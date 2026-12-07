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

  /* light/dark: change at once and save in the background, so a chosen photo or typed text isn't lost */
  const theme = document.querySelector("[data-theme-form]");
  if (theme) theme.addEventListener("submit", e => {
    e.preventDefault();
    const data = new URLSearchParams(new FormData(theme));
    data.set("theme", e.submitter.value);
    document.documentElement.dataset.theme = e.submitter.value;
    theme.querySelector(e.submitter.value === "dark" ? ".to-light" : ".to-dark").focus();
    fetch(theme.action, { method: "POST", body: data, redirect: "manual", keepalive: true }).catch(() => {});
  });

  /* searching state: keep the form, show what is happening while the server works */
  $$("form[data-searching]").forEach(form => {
    form.addEventListener("submit", () => {
      const box = form.querySelector(".searching");
      if (box) box.hidden = false;
      $$("button[type=submit]", form).forEach(b => { b.disabled = true; });
      const still = (box || form.closest("section") || form).querySelector("[data-still]");
      if (still) setTimeout(() => { still.textContent = still.dataset.text; }, 4000);
    });
  });

  /* Back button: the browser may restore the page as it was left, with the search still "running" */
  window.addEventListener("pageshow", e => {
    if (!e.persisted) return;
    $$("[data-still]").forEach(p => { p.textContent = ""; });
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
    const fail = why => { fileError.textContent = why ? fileError.dataset[why] : ""; fileError.hidden = !why; };
    let url = null;
    const ok = f => f && /^image\/(jpeg|png|webp)$/.test(f.type);
    const use = f => {
      if (!f) return;
      const why = !ok(f) ? "notImage" : f.size > 15 * 1024 * 1024 ? "tooBig" : "";
      fail(why);
      if (why) { file.value = ""; empty.hidden = false; preview.hidden = true; return; }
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
    camera.addEventListener("change", () => use(camera.files[0]));
    ["dragenter", "dragover"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach(t => drop.addEventListener(t, e => { e.preventDefault(); drop.classList.remove("over"); }));
    drop.addEventListener("drop", e => use(e.dataTransfer.files[0]));
    document.addEventListener("paste", e => {
      const item = Array.from((e.clipboardData && e.clipboardData.items) || []).find(i => i.type.startsWith("image/"));
      if (item) { e.preventDefault(); use(item.getAsFile()); }
    });
    form.addEventListener("submit", e => { if (!file.files.length) e.preventDefault(); });

    /* Take photo: ask for the camera, show it live, and turn one frame into the chosen file. Never records sound,
       sends nothing by itself, and switches the camera off as soon as the view closes. */
    const take = drop.querySelector("[data-take-photo]");
    const cam = document.querySelector("[data-cam]");
    const video = cam.querySelector("[data-cam-video]");
    const shoot = cam.querySelector("[data-cam-shoot]");
    const swap = cam.querySelector("[data-cam-switch]");
    let stream = null;
    const stop = () => {
      if (stream) stream.getTracks().forEach(t => t.stop());
      stream = null;
      video.srcObject = null;
      shoot.disabled = true;
    };
    const start = async deviceId => {
      stop();
      const want = deviceId ? { deviceId: { exact: deviceId } } : { facingMode: { ideal: "environment" } };
      const s = await navigator.mediaDevices.getUserMedia({
        audio: false, video: { ...want, width: { ideal: 1920 }, height: { ideal: 1080 } } });
      if (document.hidden || (deviceId && !cam.open)) { s.getTracks().forEach(t => t.stop()); return; }  // left meanwhile
      stream = s;
      s.getVideoTracks()[0].addEventListener("ended", () => { if (stream === s) { cam.close(); fail("busy"); } });
      video.srcObject = s;
      if (!cam.open) cam.showModal();
    };
    const cameras = async () => (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "videoinput");
    const explain = err => {
      if (cam.open) cam.close();
      stop();
      fail(err.name === "NotAllowedError" || err.name === "SecurityError" ? "denied"
        : err.name === "NotFoundError" ? "none" : "busy");
    };
    take.hidden = false;
    take.addEventListener("click", async () => {
      fail("");
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {       // not https or localhost
        if (matchMedia("(pointer: coarse)").matches) camera.click();               // the phone's own camera app
        else fail("insecure");
        return;
      }
      take.disabled = true;
      try {
        await start();
        swap.hidden = (await cameras()).length < 2;
      } catch (err) { explain(err); } finally { take.disabled = false; }
    });
    swap.addEventListener("click", async () => {
      swap.disabled = true;
      try {
        const all = await cameras();
        const now = stream ? stream.getVideoTracks()[0].getSettings().deviceId : "";
        await start(all[(all.findIndex(d => d.deviceId === now) + 1) % all.length].deviceId);
      } catch (err) { explain(err); } finally { swap.disabled = false; }
    });
    video.addEventListener("loadeddata", () => { shoot.disabled = false; shoot.focus(); });
    shoot.addEventListener("click", () => {
      const c = document.createElement("canvas");
      c.width = video.videoWidth;
      c.height = video.videoHeight;
      c.getContext("2d").drawImage(video, 0, 0);
      cam.close();
      c.toBlob(b => { if (b) use(new File([b], "photo.jpg", { type: "image/jpeg" })); else fail("busy"); }, "image/jpeg", 0.92);
    });
    cam.querySelector("[data-cam-cancel]").addEventListener("click", () => cam.close());
    cam.addEventListener("close", stop);                                           // also Escape
    document.addEventListener("visibilitychange", () => { if (document.hidden && cam.open) cam.close(); });
    window.addEventListener("pagehide", stop);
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
