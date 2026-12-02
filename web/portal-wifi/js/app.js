/* =========================================================
   Portal Cautivo · El Castillo de Chancay
   ========================================================= */

/* ---------- CONFIGURACIÓN (ajustar según el controlador WiFi) ---------- */
const CONFIG = {
  // Endpoint del servidor del portal (server/server.js). null = demo sin servidor.
  submitUrl: "/api/registro",
  // A dónde ir tras conectarse si el controlador no envía ?url=
  redirectUrl: "https://www.google.com",
  // Segundos antes de redirigir automáticamente (0 = no redirigir)
  redirectSeconds: 10,
};

(() => {
  "use strict";

  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => [...c.querySelectorAll(s)];
  const form = $("#portal");
  const steps = $$(".step");
  const merlons = $$(".merlon");
  const flag = $("#flag");
  const params = Object.fromEntries(new URLSearchParams(location.search));
  let current = 0;

  const vibrate = (p) => { try { navigator.vibrate && navigator.vibrate(p); } catch (_) {} };

  /* =========================================================
     Galería de fondo
     ========================================================= */
  const slides = $$(".bg__slide");
  const caption = $("#caption");
  const dots = $("#dots");
  let slideIdx = 0, slideTimer;

  slides.forEach((_, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.tabIndex = -1;
    b.addEventListener("click", () => { showSlide(i); restartSlides(); });
    dots.appendChild(b);
  });

  // Carga la versión 4K (assets/img/4k/<data-hd>) si existe; si no, se queda la imagen normal
  function loadHd(i) {
    const s = slides[(i + slides.length) % slides.length];
    if (!s || !s.dataset.hd || s.dataset.hdState) return;
    if (new URLSearchParams(location.search).get("hd") === "0") return; // ?hd=0 → fotos originales (para comparar)
    s.dataset.hdState = "loading";
    const src = new URL("assets/img/4k/" + s.dataset.hd + (s.dataset.hdV ? "?v=" + s.dataset.hdV : ""), document.baseURI).href;
    const img = new Image();
    img.decoding = "async";
    img.onload = () => {
      const done = () => { s.style.setProperty("--hd", `url("${src}")`); s.classList.add("is-hd"); s.dataset.hdState = "ok"; };
      img.decode ? img.decode().then(done, done) : done();
    };
    img.onerror = () => { s.dataset.hdState = "none"; };
    img.src = src;
  }

  function showSlide(i) {
    loadHd(i);
    loadHd(i + 1);
    slides[slideIdx].classList.remove("is-active");
    dots.children[slideIdx].classList.remove("is-active");
    slideIdx = (i + slides.length) % slides.length;
    slides[slideIdx].classList.add("is-active");
    dots.children[slideIdx].classList.add("is-active");
    caption.style.opacity = 0;
    setTimeout(() => { caption.textContent = slides[slideIdx].dataset.caption; caption.style.opacity = 1; }, 300);
  }
  function restartSlides() {
    clearInterval(slideTimer);
    slideTimer = setInterval(() => showSlide(slideIdx + 1), 6000);
  }
  dots.children[0].classList.add("is-active");
  loadHd(0);
  loadHd(1);
  restartSlides();

  /* =========================================================
     Validaciones
     ========================================================= */
  const NAME_RE = /^[A-Za-zÁÉÍÓÚÜÑáéíóúüñ' -]{2,}$/;
  const EMAIL_RE = /^[^\s@]+@[^\s@]+\.[a-z]{2,}$/i;
  const DOMAINS = ["gmail.com", "hotmail.com", "outlook.com", "yahoo.com", "icloud.com", "live.com", "yahoo.es", "outlook.es", "hotmail.es"];

  const docRules = {
    DNI: { label: "Número de DNI", max: 8, mode: "numeric", re: /^\d{8}$/, msg: "El DNI tiene 8 dígitos" },
    CE:  { label: "Carné de extranjería", max: 12, mode: "numeric", re: /^\d{9,12}$/, msg: "Ingresa entre 9 y 12 dígitos" },
    PAS: { label: "Número de pasaporte", max: 12, mode: "text", re: /^[A-Za-z0-9]{6,12}$/, msg: "Entre 6 y 12 letras o números" },
  };
  const docType = () => form.tipoDoc.value;

  const validators = {
    nombre: (v) => NAME_RE.test(v.trim()) ? "" : (v.trim() ? "Usa solo letras, por favor" : "¿Cómo te llamas?"),
    apellido: (v) => NAME_RE.test(v.trim()) ? "" : (v.trim() ? "Usa solo letras, por favor" : "Tu apellido, noble visitante"),
    documento: (v) => {
      const r = docRules[docType()];
      if (!v) return "Necesitamos tu documento para abrir la puerta";
      return r.re.test(v) ? "" : r.msg;
    },
    correo: (v) => !v ? "Escribe tu correo" : EMAIL_RE.test(v.trim()) ? "" : "Ese correo no parece válido",
    celular: (v) => {
      const d = v.replace(/\D/g, "");
      if (!d) return "Escribe tu número de celular";
      if (form.prefijo.value === "+51") return /^9\d{8}$/.test(d) ? "" : "En Perú son 9 dígitos y empieza con 9";
      if (form.prefijo.value === "other") return /^\d{8,15}$/.test(d) ? "" : "Incluye el código de tu país (solo números)";
      return /^\d{6,14}$/.test(d) ? "" : "Revisa el número";
    },
  };

  function fieldOf(input) { return input.closest(".field"); }

  function setFieldState(input, error, show) {
    const f = fieldOf(input);
    const errEl = $(".field__error", f);
    const valid = !error;
    f.classList.toggle("is-valid", valid);
    if (show) {
      f.classList.toggle("is-invalid", !valid);
      errEl.textContent = error;
      input.setAttribute("aria-invalid", String(!valid));
    } else if (valid) {
      f.classList.remove("is-invalid");
      errEl.textContent = "";
      input.removeAttribute("aria-invalid");
    }
    return valid;
  }

  function shake(el) {
    el.classList.remove("shake");
    void el.offsetWidth;
    el.classList.add("shake");
    vibrate([30, 40, 30]);
  }

  // Validación en vivo (muestra el error solo después de salir del campo)
  Object.keys(validators).forEach((name) => {
    const input = form.elements[name];
    input.addEventListener("input", () => {
      setFieldState(input, validators[name](input.value), fieldOf(input).classList.contains("is-invalid"));
    });
    input.addEventListener("blur", () => {
      if (input.value) setFieldState(input, validators[name](input.value), true);
    });
  });

  // Capitalizar nombres al salir
  ["nombre", "apellido"].forEach((n) => {
    form.elements[n].addEventListener("blur", (e) => {
      e.target.value = e.target.value.trim().replace(/\s+/g, " ").toLowerCase()
        .replace(/(^|[\s'-])(\p{L})/gu, (m, a, b) => a + b.toUpperCase());
    });
  });

  /* ---------- Documento ---------- */
  const dni = $("#dni");
  const dniCounter = $("#dniCounter");
  function applyDocRule() {
    const r = docRules[docType()];
    $("#dniLabel").textContent = r.label;
    dni.maxLength = r.max;
    dni.inputMode = r.mode;
    dni.value = docType() === "PAS" ? dni.value.replace(/[^a-z0-9]/gi, "").toUpperCase() : dni.value.replace(/\D/g, "");
    dni.value = dni.value.slice(0, r.max);
    updateCounter();
    if (dni.value) setFieldState(dni, validators.documento(dni.value), true);
  }
  function updateCounter() {
    dniCounter.textContent = `${dni.value.length}/${docRules[docType()].max}`;
  }
  $$('input[name="tipoDoc"]').forEach((r) => r.addEventListener("change", () => { applyDocRule(); dni.focus(); }));
  dni.addEventListener("input", () => {
    const clean = docType() === "PAS" ? dni.value.replace(/[^a-z0-9]/gi, "").toUpperCase() : dni.value.replace(/\D/g, "");
    if (clean !== dni.value) dni.value = clean;
    updateCounter();
    if (docType() === "DNI" && dni.value.length === 8 && !validators.documento(dni.value)) {
      setFieldState(dni, "", true);
      vibrate(15);
    }
  }, true);

  /* ---------- Celular ---------- */
  const cel = $("#celular");
  cel.addEventListener("input", () => {
    const clean = cel.value.replace(/[^\d ]/g, "");
    if (clean !== cel.value) cel.value = clean;
  }, true);
  form.prefijo.addEventListener("change", () => {
    $('label[for="celular"]').textContent = form.prefijo.value === "other" ? "Código de país + número" : "Celular";
    if (cel.value) setFieldState(cel, validators.celular(cel.value), true);
    cel.focus();
  });

  /* ---------- Sugerencia de correo (¿quisiste decir...?) ---------- */
  const email = $("#correo");
  const sug = $("#emailSuggest");
  function lev(a, b) {
    const m = Array.from({ length: a.length + 1 }, (_, i) => [i]);
    for (let j = 1; j <= b.length; j++) m[0][j] = j;
    for (let i = 1; i <= a.length; i++)
      for (let j = 1; j <= b.length; j++)
        m[i][j] = Math.min(m[i - 1][j] + 1, m[i][j - 1] + 1, m[i - 1][j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    return m[a.length][b.length];
  }
  function checkEmailTypo() {
    const v = email.value.trim().toLowerCase();
    const at = v.lastIndexOf("@");
    sug.hidden = true;
    if (at < 1) return;
    const domain = v.slice(at + 1);
    if (!domain || DOMAINS.includes(domain)) return;
    let best = null, bestD = 3;
    DOMAINS.forEach((d) => { const dist = lev(domain, d); if (dist < bestD) { bestD = dist; best = d; } });
    if (best) {
      const fixed = v.slice(0, at + 1) + best;
      sug.innerHTML = `¿Quisiste decir <b></b>?`;
      sug.querySelector("b").textContent = fixed;
      sug.dataset.value = fixed;
      sug.hidden = false;
    }
  }
  email.addEventListener("blur", checkEmailTypo);
  email.addEventListener("input", () => { if (!sug.hidden) checkEmailTypo(); });
  sug.addEventListener("click", () => {
    email.value = sug.dataset.value;
    sug.hidden = true;
    setFieldState(email, validators.correo(email.value), true);
    vibrate(15);
  });

  /* ---------- Procedencia ---------- */
  const regionWrap = $("#regionWrap");
  const paisWrap = $("#paisWrap");
  const origenError = $("#origenError");
  $$('input[name="origen"]').forEach((r) => r.addEventListener("change", () => {
    regionWrap.hidden = r.value !== "region";
    paisWrap.hidden = r.value !== "pais";
    origenError.textContent = "";
    $(".chips").classList.remove("shake");
    vibrate(12);
    if (r.value === "pais") setTimeout(() => form.pais.focus(), 50);
  }));

  form.region.addEventListener("change", () => { origenError.textContent = ""; });
  form.pais.addEventListener("input", () => { origenError.textContent = ""; });
  form.terminos.addEventListener("change", () => { if (form.terminos.checked) $("#terminosError").textContent = ""; });

  function origenValue() {
    const o = form.origen.value;
    if (o === "region") return form.region.value || "";
    if (o === "pais") return form.pais.value.trim();
    return o || "";
  }
  // local = Chancay/Huaral/Huacho/Lima · region = otra región del Perú · pais = extranjero
  const origenTipo = () => (form.origen.value === "region" || form.origen.value === "pais") ? form.origen.value : "local";

  /* =========================================================
     Navegación entre pasos
     ========================================================= */
  function validateStep(n) {
    let ok = true, firstBad = null;
    const check = (name) => {
      const input = form.elements[name];
      const valid = setFieldState(input, validators[name](input.value), true);
      if (!valid) { ok = false; firstBad = firstBad || input; }
    };
    if (n === 1) { check("nombre"); check("apellido"); }
    if (n === 2) check("documento");
    if (n === 3) { check("correo"); check("celular"); }
    if (n === 4) {
      const o = form.origen.value;
      if (!o) { origenError.textContent = "Elige de dónde nos visitas"; shake($(".chips")); ok = false; }
      else if (!origenValue()) {
        origenError.textContent = o === "region" ? "Selecciona tu región" : "Escribe tu país";
        ok = false; firstBad = o === "region" ? form.region : form.pais;
      } else origenError.textContent = "";

      const tErr = $("#terminosError");
      if (!form.terminos.checked) { tErr.textContent = "Debes aceptar los términos para conectarte"; if (ok) shake($(".check")); ok = false; }
      else tErr.textContent = "";
    }
    if (firstBad) { shake(fieldOf(firstBad)); firstBad.focus(); }
    return ok;
  }

  function goTo(n, back = false) {
    const prev = steps[current];
    prev.classList.remove("is-active", "is-back");
    current = n;
    const next = steps[current];
    next.classList.toggle("is-back", back);
    next.classList.add("is-active");

    // Almenas y bandera
    merlons.forEach((m, i) => {
      m.classList.toggle("is-done", i < current - 1 || current === 5);
      m.classList.toggle("is-current", i === current - 1 && current < 5);
    });
    const flagPos = Math.min(Math.max(current - 1, 0), 3);
    flag.style.left = `${flagPos * 44 + 4}px`;
    flag.style.opacity = current === 0 ? 0 : 1;

    // Saludo personalizado
    const name = form.nombre.value.trim().split(" ")[0];
    $$("[data-name-greet]").forEach((el) => { el.textContent = name ? `¡Un gusto, ${name}!` : "¡Un gusto!"; });

    // Foco al primer campo (en escritorio; en móvil solo si ya venía escribiendo)
    const first = $("input:not([type=radio]):not([type=checkbox]), select", next);
    if (first && current > 0 && current < 4) setTimeout(() => first.focus({ preventScroll: true }), 350);

    if (window.innerWidth < 900) $("#card").scrollIntoView({ behavior: "smooth", block: "start" });
  }

  form.addEventListener("click", (e) => {
    if (e.target.closest("[data-next]")) {
      if (current === 0 || validateStep(current)) { vibrate(10); goTo(current + 1); }
    } else if (e.target.closest("[data-prev]")) {
      goTo(current - 1, true);
    }
  });

  // Enter avanza al siguiente campo / paso
  form.addEventListener("keydown", (e) => {
    if (e.key !== "Enter" || e.target.tagName === "BUTTON" || e.target.tagName === "A") return;
    if (current >= 4) return; // en el último paso, Enter envía
    e.preventDefault();
    const fields = $$("input:not([type=radio]):not([type=checkbox])", steps[current]);
    const i = fields.indexOf(e.target);
    if (i > -1 && i < fields.length - 1) fields[i + 1].focus();
    else $("[data-next]", steps[current]).click();
  });

  /* =========================================================
     Envío
     ========================================================= */
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (current !== 4) return;
    if (!validateStep(4)) return;

    const btn = $("#submitBtn");
    btn.classList.add("is-loading");
    btn.disabled = true;

    const data = {
      nombre: form.nombre.value.trim(),
      apellido: form.apellido.value.trim(),
      tipoDocumento: docType(),
      documento: form.documento.value.trim(),
      correo: form.correo.value.trim().toLowerCase(),
      celular: (form.prefijo.value === "other" ? "+" : form.prefijo.value) + form.celular.value.replace(/\D/g, ""),
      procedenciaTipo: origenTipo(),
      procedencia: origenValue(),
      aceptaTerminos: true,
      aceptaPromociones: form.promos.checked,
      fecha: new Date().toISOString(),
      // Parámetros que suele enviar el controlador (UniFi, Omada, MikroTik...)
      dispositivo: { mac: params.id || params.mac || params.clientMac || null, ap: params.ap || params.apMac || null, ssid: params.ssid || null },
    };

    let out = null;
    try {
      if (CONFIG.submitUrl) {
        const res = await fetch(CONFIG.submitUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(data),
        });

        try { out = await res.json(); } catch (_) {}
        if (!res.ok || !out || !out.ok) {
          const e = new Error((out && out.error) || "HTTP " + res.status);
          e.userMessage = out && out.error;
          throw e;
        }
      } else {
        console.info("[Modo demo] Datos del visitante:", data);
        await new Promise((r) => setTimeout(r, 900));
      }
      celebrate(data, out);
    } catch (err) {
      console.error(err);
      btn.classList.remove("is-loading");
      btn.disabled = false;
      $("#terminosError").textContent = err.userMessage || "Uy, el puente se atascó. Revisa tu señal e inténtalo otra vez.";
      shake(btn);
    }
  });

  /* =========================================================
     Celebración final
     ========================================================= */
  const TIPS = [
    ["🌅 Tip del castillo", "El mejor atardecer se ve desde la cubierta del barco. ¡No te lo pierdas!"],
    ["🕰️ ¿Sabías que…?", "La Torre del Reloj está inspirada en el Big Ben de Londres."],
    ["🎨 Tip del castillo", "Levanta la mirada en el Salón de los Frescos: cada bóveda cuenta una historia."],
    ["📸 Reto del día", "Tómate una foto con los caballeros de la entrada y etiquétanos."],
    ["🌊 Tip del castillo", "Baja a los miradores frente al mar y siente la brisa del Pacífico."],
  ];

  function celebrate(data, out) {
    if (out && out.minutos) {
      const m = out.minutos, txt = m >= 60 ? `${Math.round(m / 60 * 10) / 10} horas` : `${m} minutos`;
      $(".step--done .step__lead").textContent = `Ya estás conectado al WiFi del castillo por ${txt}. ¡Disfruta tu visita!`;
    }
    const gate = $("#gate");
    $("#doneName").textContent = data.nombre.split(" ")[0];
    const [t, d] = TIPS[Math.floor(Math.random() * TIPS.length)];
    $("#tip").innerHTML = "<strong></strong><span></span>";
    $("#tip strong").textContent = t;
    $("#tip span").textContent = d;

    const wanted = params.url || params.redirect || params.dst || "";
    const target = /^https?:\/\//i.test(wanted) ? wanted : CONFIG.redirectUrl;
    $("#continueBtn").href = target;

    gate.classList.add("is-closing");
    vibrate([20, 60, 20]);
    setTimeout(() => {
      goTo(5);
      gate.classList.remove("is-closing");
      gate.classList.add("is-opening");
      confetti();
      vibrate([40, 30, 80]);
      setTimeout(() => gate.classList.remove("is-opening"), 1300);
      startRedirect(target);
    }, 650);
  }

  function startRedirect(target) {
    let s = CONFIG.redirectSeconds;
    if (!s) return;
    const msg = $("#redirectMsg");
    const tick = () => {
      msg.textContent = `Te llevaremos a internet en ${s} s…`;
      if (s-- <= 0) { location.href = target; return; }
      setTimeout(tick, 1000);
    };
    tick();
  }

  /* ---------- Confeti ---------- */
  function confetti() {
    const cv = $("#confetti");
    const ctx = cv.getContext("2d");
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = innerWidth * dpr; cv.height = innerHeight * dpr;
    ctx.scale(dpr, dpr);
    const colors = ["#d4a640", "#7a4a1f", "#d32f2f", "#ffffff", "#2fc0d2", "#f1cd6e"];
    const parts = Array.from({ length: 160 }, () => ({
      x: innerWidth / 2 + (Math.random() - .5) * 120,
      y: innerHeight * .45,
      vx: (Math.random() - .5) * 14,
      vy: -Math.random() * 15 - 5,
      w: 6 + Math.random() * 6, h: 8 + Math.random() * 8,
      r: Math.random() * Math.PI, vr: (Math.random() - .5) * .3,
      c: colors[(Math.random() * colors.length) | 0],
    }));
    const start = performance.now();
    (function frame(now) {
      ctx.clearRect(0, 0, innerWidth, innerHeight);
      parts.forEach((p) => {
        p.vy += .38; p.vx *= .99; p.x += p.vx; p.y += p.vy; p.r += p.vr;
        ctx.save(); ctx.translate(p.x, p.y); ctx.rotate(p.r);
        ctx.fillStyle = p.c; ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h * Math.cos(p.r * 2));
        ctx.restore();
      });
      if (now - start < 4000) requestAnimationFrame(frame);
      else ctx.clearRect(0, 0, innerWidth, innerHeight);
    })(start);
  }

  /* ---------- Términos ---------- */
  document.addEventListener("click", (e) => {
    if (e.target.closest("[data-open-terms]")) {
      e.preventDefault();
      const d = $("#terms");
      d.showModal ? d.showModal() : alert(d.innerText);
    }
  });

  // Estado inicial de la bandera
  flag.style.opacity = 0;
})();
