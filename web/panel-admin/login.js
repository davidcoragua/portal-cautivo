/*
 * Propiedad: Asociación Civil Castillo de Chancay
 * Ruc: 20601172420
 * Desarrollado por: David Coragua
 * Versión: V1.0
 */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const form = $("form"), error = $("error"), btn = $("entrar"), txt = $("entrarTxt"), clave = $("clave"), ver = $("ver");

  // Saludo según la hora de Lima
  const hora = Number(new Intl.DateTimeFormat("es-PE", { hour: "numeric", hourCycle: "h23", timeZone: "America/Lima" }).format(new Date()));
  const saludo = hora < 12 ? "buenos días" : hora < 19 ? "buenas tardes" : "buenas noches";
  $("saludo").innerHTML = `Hola, ${saludo},<br>bienvenidos`;
  $("anio").textContent = new Date().getFullYear();

  ver.addEventListener("click", () => {
    const mostrar = clave.type === "password";
    clave.type = mostrar ? "text" : "password";
    ver.setAttribute("aria-pressed", String(mostrar));
    ver.setAttribute("aria-label", mostrar ? "Ocultar contraseña" : "Mostrar contraseña");
    clave.focus();
  });

  $("verAyuda").addEventListener("click", (e) => {
    const caja = $("ayuda");
    caja.hidden = !caja.hidden;
    e.currentTarget.setAttribute("aria-expanded", String(!caja.hidden));
  });

  // El código de colaborador se muestra en mayúsculas (CH0347)
  form.usuario.addEventListener("input", (e) => {
    const p = e.target.selectionStart;
    e.target.value = e.target.value.toUpperCase();
    e.target.setSelectionRange(p, p);
  });

  function mostrarError(msg) { error.textContent = msg; error.hidden = !msg; }
  form.addEventListener("input", () => mostrarError(""));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const usuario = form.usuario.value.trim();
    if (!usuario || !clave.value) return mostrarError("Ingresa tu código de colaborador y tu contraseña.");
    btn.disabled = true;
    txt.textContent = "Verificando…";
    btn.insertAdjacentHTML("afterbegin", '<span class="spinner" aria-hidden="true"></span>');
    try {
      const r = await fetch("/admin/api/login", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-Requested-With": "castillo-admin" },
        body: JSON.stringify({ usuario, clave: clave.value }),
        credentials: "same-origin",
      });
      const d = await r.json().catch(() => ({}));
      if (r.ok && d.ok) { location.replace("/admin/"); return; }
      mostrarError((d.error || "No se pudo iniciar sesión.").replace("Usuario o contraseña", "Código de colaborador o contraseña"));
      clave.select();
    } catch (_) {
      mostrarError("No hay conexión con el servidor.");
    }
    btn.disabled = false;
    txt.textContent = "Ingresar";
    btn.querySelector(".spinner")?.remove();
  });
})();
