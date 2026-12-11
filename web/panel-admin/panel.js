/*
 * Propiedad: Asociación Civil Castillo de Chancay
 * Ruc: 20601172420
 * Desarrollado por: David Coragua
 * Versión: V1.0
 */
(() => {
  "use strict";
  const G = window.Graficos;
  const { fmt, esc } = G;
  const $ = (s, c = document) => c.querySelector(s);
  const $$ = (s, c = document) => [...c.querySelectorAll(s)];

  // Colores de gráficos de la guía visual (G.PALETA, en su orden)
  const [G1, G2, G3, G4, , , G7] = G.PALETA;
  const COLORES = { principal: G1, local: G2, region: G3, pais: G4 };
  const TIPO_TXT = { local: "Local", region: "Región", pais: "Extranjero" };
  const DIAS = ["Dom", "Lun", "Mar", "Mié", "Jue", "Vie", "Sáb"];
  const DIAS_LARGO = ["Domingo", "Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado"];
  const MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

  const estado = { desde: "", hasta: "", vista: "resumen", pagina: 1, ultimoDash: null, ultimasAntenas: null, calor: "horas" };

  /* ---------------- utilidades ---------------- */
  const hoyLima = () => new Date(Date.now() - 5 * 3600e3).toISOString().slice(0, 10);
  const sumarDias = (iso, n) => { const d = new Date(iso + "T12:00:00Z"); d.setUTCDate(d.getUTCDate() + n); return d.toISOString().slice(0, 10); };
  const fCorta = (iso) => { const [, m, d] = iso.split("-"); return `${+d} ${MESES[+m - 1]}`; };
  const fLarga = (iso) => { const [y, m, d] = iso.split("-"); return `${+d} ${MESES[+m - 1]} ${y}`; };
  function fHora(isoUtc) {
    if (!isoUtc) return "—";
    const d = new Date(isoUtc);
    return d.toLocaleString("es-PE", { timeZone: "America/Lima", day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
  }
  function hace(isoUtc) {
    const s = (Date.now() - new Date(isoUtc).getTime()) / 1000;
    if (s < 60) return "hace un momento";
    if (s < 3600) return `hace ${Math.floor(s / 60)} min`;
    if (s < 86400) return `hace ${Math.floor(s / 3600)} h`;
    if (s < 86400 * 30) return `hace ${Math.floor(s / 86400)} d`;
    return fHora(isoUtc);
  }
  const iniciales = (n, a) => (((n || "?")[0] || "?") + ((a || "")[0] || "")).toUpperCase();
  const celular = (c) => { const m = /^\+51(\d{3})(\d{3})(\d{3})$/.exec(c || ""); return m ? `+51 ${m[1]} ${m[2]} ${m[3]}` : c || ""; };

  async function api(url, opciones = {}) {
    const r = await fetch(url, { credentials: "same-origin", ...opciones,
      headers: { "X-Requested-With": "castillo-admin", ...(opciones.headers || {}) } });
    if (r.status === 401) { location.replace("/admin/login"); throw new Error("sesión"); }
    if (r.status === 403) {
      const d = await r.clone().json().catch(() => ({}));
      if (d.debeCambiar) { abrirModalClave(true); throw new Error("sesión"); }
    }
    if (!r.ok) throw new Error("HTTP " + r.status);
    return r.json();
  }
  function aviso(msg) {
    const t = document.createElement("div"); t.className = "toast"; t.textContent = msg;
    document.body.appendChild(t); setTimeout(() => t.remove(), 3000);
  }

  /* ---------------- sesión ---------------- */
  const AREA_CORTA = { soporte: "Soporte y Redes", comercial: "Área Comercial" };
  function aplicarPermisos(yo) {
    estado.yo = yo;
    const partes = (yo.nombre || yo.usuario).split(" ");
    const ini = iniciales(partes[0], partes[1]);
    $("#yoNombre").textContent = $("#yoNombre2").textContent = yo.nombre;
    $("#yoUsuario").textContent = `${String(yo.usuario).toUpperCase()} · ${AREA_CORTA[yo.rol] || yo.area}`;
    $("#yoArea").textContent = `${yo.usuario} · ${yo.area}`;
    $("#yoIni").textContent = $("#yoIni2").textContent = ini;
    const soporte = yo.rol === "soporte";
    $$("[data-solo='soporte']").forEach((el) => { el.hidden = !soporte; });
    document.body.classList.toggle("rol-comercial", !soporte);
  }
  $("#salir").addEventListener("click", async () => {
    try { await api("/admin/api/logout", { method: "POST" }); } catch (_) {}
    location.replace("/admin/login");
  });

  /* ---------------- menú lateral plegable y perfil ---------------- */
  const erp = $("#erp"), movil = matchMedia("(max-width: 900px)");
  const leerPref = (k) => { try { return localStorage.getItem("panel." + k); } catch (_) { return null; } };
  const guardarPref = (k, v) => { try { localStorage.setItem("panel." + k, v); } catch (_) { /* modo privado */ } };
  function ajustarMenu() {
    erp.classList.toggle("riel-ab", !movil.matches && leerPref("menu") !== "0");
    $("#btnRiel").setAttribute("aria-expanded", String(erp.classList.contains("riel-ab")));
  }
  $("#btnRiel").addEventListener("click", () => {
    const abierto = erp.classList.toggle("riel-ab");
    $("#btnRiel").setAttribute("aria-expanded", String(abierto));
    guardarPref("menu", abierto ? "1" : "0");
    setTimeout(() => window.dispatchEvent(new Event("resize")), 220);  // redibuja los gráficos al nuevo ancho
  });
  movil.addEventListener("change", ajustarMenu);
  ajustarMenu();

  const menuYo = $("#menuYo"), btnYo = $("#btnYo");
  const cerrarMenuYo = () => { menuYo.hidden = true; btnYo.setAttribute("aria-expanded", "false"); };
  btnYo.addEventListener("click", (e) => {
    e.stopPropagation();
    menuYo.hidden = !menuYo.hidden;
    btnYo.setAttribute("aria-expanded", String(!menuYo.hidden));
  });
  menuYo.addEventListener("click", (e) => { if (e.target.closest("button")) cerrarMenuYo(); });
  document.addEventListener("click", (e) => { if (!menuYo.hidden && !e.target.closest(".yo")) cerrarMenuYo(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !menuYo.hidden) { cerrarMenuYo(); btnYo.focus(); } });

  /* ---------------- periodo ---------------- */
  const chipsPeriodo = $$(".chip[data-dias]");
  function fijarPeriodo(dias) {
    estado.hasta = hoyLima();
    estado.desde = sumarDias(estado.hasta, -(dias - 1));
    $("#desde").value = estado.desde; $("#hasta").value = estado.hasta;
    chipsPeriodo.forEach((c) => c.classList.toggle("activo", +c.dataset.dias === dias));
  }
  chipsPeriodo.forEach((c) => c.addEventListener("click", () => { fijarPeriodo(+c.dataset.dias); recargar(); }));
  ["desde", "hasta"].forEach((id) => $("#" + id).addEventListener("change", () => {
    if (!$("#desde").value || !$("#hasta").value) return;
    estado.desde = $("#desde").value; estado.hasta = $("#hasta").value;
    chipsPeriodo.forEach((c) => c.classList.remove("activo"));
    recargar();
  }));
  $("#exportar").addEventListener("click", (e) => {
    e.preventDefault();
    location.href = `/admin/exportar.csv?desde=${estado.desde}&hasta=${estado.hasta}`;
  });

  /* ---------------- navegación: módulos y submódulos ---------------- */
  const TITULOS = {
    resumen: ["Resumen ejecutivo", "Cómo crece la comunidad conectada del castillo"],
    antenas: ["Antenas WiFi", "Dónde se conectan más los visitantes del castillo"],
    clientes: ["Clientes", "Todas las personas que se sumaron a la red por el portal"],
    usuarios: ["Usuarios y auditoría", "Quién puede ingresar al panel y qué hizo"],
  };
  const IC = {
    grafico: '<path d="M3 3v18h18"/><path d="M7 15l4-4 3 3 5-6"/>',
    calor: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
    ajustes: '<circle cx="12" cy="12" r="3"/><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z"/>',
    personas: '<circle cx="9" cy="8" r="4"/><path d="M2 21c0-4 3-6 7-6s7 2 7 6"/><path d="M16 4a4 4 0 0 1 0 8M22 21c0-3-1.5-5-4-5.7"/>',
    estrella: '<path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z"/>',
    megafono: '<path d="M3 11v2a1 1 0 0 0 1 1h2l5 4V6L6 10H4a1 1 0 0 0-1 1z"/><path d="M15.5 8.5a5 5 0 0 1 0 7M18.5 5.5a9 9 0 0 1 0 13"/>',
    casa: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/>',
    mapa: '<path d="M9 4L3 6v14l6-2 6 2 6-2V4l-6 2z"/><path d="M9 4v14M15 6v14"/>',
    avion: '<path d="M10.5 13.5L3 11l1.5-1.5 8 1 4-4a2 2 0 0 1 3 3l-4 4 1 8L15 23l-2.5-7.5L9 19v2l-1.5 1L6 18l-4-1.5L3 15h2z"/>',
    usuario: '<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 3.6-7 8-7s8 3 8 7"/>',
    escudo: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M9 12l2 2 4-4"/>',
  };
  const ico = (k) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${IC[k]}</svg>`;
  // Cada módulo con sus grupos de submódulos. "filtro" fija los filtros de la lista de clientes.
  const SUBMODULOS = {
    antenas: [
      ["Monitoreo", [
        { id: "rendimiento", t: "Rendimiento", ico: "grafico" },
        { id: "calor", t: "Mapa de calor", ico: "calor" }]],
      ["Configuración", [
        { id: "gestion", t: "Administrar antenas", ico: "ajustes", solo: "soporte" }]],
    ],
    clientes: [
      ["Directorio", [
        { id: "todos", t: "Todos los clientes", ico: "personas", filtro: {} },
        { id: "frecuentes", t: "Más frecuentes", ico: "estrella", filtro: { orden: "visitas" } },
        { id: "promociones", t: "Aceptan promociones", ico: "megafono", filtro: { promos: "1" } }]],
      ["Procedencia", [
        { id: "local", t: "Locales", ico: "casa", filtro: { tipo: "local" } },
        { id: "region", t: "Otras regiones", ico: "mapa", filtro: { tipo: "region" } },
        { id: "pais", t: "Extranjeros", ico: "avion", filtro: { tipo: "pais" } }]],
    ],
    usuarios: [
      ["Accesos", [{ id: "colaboradores", t: "Colaboradores", ico: "usuario" }]],
      ["Seguridad", [{ id: "actividad", t: "Registro de actividad", ico: "escudo" }]],
    ],
  };
  const subsDe = (vista) => (SUBMODULOS[vista] || []).flatMap(([, items]) => items)
    .filter((i) => !i.solo || estado.yo?.rol === i.solo);
  const contadores = {};   // texto del contador de cada submódulo: "antenas/gestion" → "2"

  function pintarSub() {
    const grupos = SUBMODULOS[estado.vista];
    $("#sub").hidden = !grupos;
    if (!grupos) return;
    $("#subModulo").innerHTML = `<i style="background:${$(`.riel__mods a[data-vista=${estado.vista}]`).style.getPropertyValue("--c")}"></i>${esc(TITULOS[estado.vista][0])}`;
    const visibles = new Set(subsDe(estado.vista).map((i) => i.id));
    $("#subLista").innerHTML = grupos.map(([grupo, items]) => {
      const fil = items.filter((i) => visibles.has(i.id));
      return fil.length ? `<small>${esc(grupo)}</small>` + fil.map((i) => {
        const n = contadores[`${estado.vista}/${i.id}`];
        const activo = i.id === estado.sub;
        return `<a href="#${estado.vista}/${i.id}"${activo ? ' class="activo" aria-current="page"' : ""}>${ico(i.ico)}<span>${esc(i.t)}</span>${n ? `<em>${esc(n)}</em>` : ""}</a>`;
      }).join("") : "";
    }).join("");
  }
  function contador(vista, sub, valor) {
    contadores[`${vista}/${sub}`] = valor ? fmt.format(valor) : "";
    if (estado.vista === vista) pintarSub();
  }

  function irA() {
    const [vista, extra] = (location.hash.slice(1) || "resumen").split("/");
    estado.vista = TITULOS[vista] ? vista : "resumen";
    const subs = subsDe(estado.vista);
    // La segunda parte puede ser un submódulo (#antenas/calor) o la ficha de un cliente (#clientes/42)
    const fichaId = /^\d+$/.test(extra || "") ? +extra : null;
    if (subs.length) {
      const pedido = subs.find((i) => i.id === extra);
      if (pedido) estado.sub = pedido.id;
      else if (!fichaId || !subs.some((i) => i.id === estado.sub)) estado.sub = subs[0].id;
    } else estado.sub = null;
    const sub = subs.find((i) => i.id === estado.sub);

    $$("[data-vista-panel]").forEach((s) => { s.hidden = s.dataset.vistaPanel !== estado.vista; });
    $$(`[data-vista-panel=${estado.vista}] [data-sub]`).forEach((el) => { el.hidden = el.dataset.sub !== estado.sub; });
    $$(".riel__mods a").forEach((a) => {
      const activo = a.dataset.vista === estado.vista;
      a.classList.toggle("activo", activo);
      if (activo) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
    });
    const [tit, subt] = TITULOS[estado.vista];
    $("#titulo").textContent = sub && estado.vista !== "clientes" ? sub.t : tit;
    $("#subtitulo").textContent = subt;
    $("#cabIco").innerHTML = sub ? ico(sub.ico) : $(`.riel__mods a[data-vista=${estado.vista}] svg`).outerHTML;
    $(".migas").innerHTML = `<li>Panel WiFi</li><li>${esc(tit)}</li>${sub ? `<li>${esc(sub.t)}</li>` : ""}`;
    document.title = `${sub ? sub.t + " · " : ""}${tit} · Panel WiFi · El Castillo de Chancay`;
    pintarSub();

    if (estado.vista === "clientes" && sub && estado.subCargado !== sub.id) {
      // Al entrar a un submódulo de clientes se aplican sus filtros
      estado.subCargado = sub.id;
      if (!estado.conservarBusqueda) $("#q").value = "";
      estado.conservarBusqueda = false;
      $("#fTipo").value = sub.filtro.tipo || "";
      $("#fPromos").value = sub.filtro.promos || "";
      $("#fOrden").value = sub.filtro.orden || "reciente";
      estado.pagina = 1;
    }
    if (estado.vista !== "clientes") estado.subCargado = null;
    if (!fichaId || !estado.cargado?.[estado.vista]) recargar();
    if (fichaId) abrirFicha(fichaId);
  }
  window.addEventListener("hashchange", irA);
  function recargar() {
    (estado.cargado ||= {})[estado.vista] = true;
    if (estado.vista === "resumen") cargarResumen();
    else if (estado.vista === "antenas") cargarAntenas();
    else if (estado.vista === "usuarios") cargarUsuarios();
    else cargarClientes();
  }

  /* =========================================================
     RESUMEN EJECUTIVO
     ========================================================= */
  $("#buscador").addEventListener("submit", (e) => {
    e.preventDefault();
    $("#q").value = $("#qResumen").value.trim();
    estado.conservarBusqueda = true; estado.subCargado = null;
    location.hash = "clientes/todos";
  });
  function delta(actual, previo) {
    if (!previo && !actual) return `<span class="delta igual">=</span>`;
    if (!previo) return `<span class="delta sube">nuevo</span>`;
    const p = Math.round(((actual - previo) / previo) * 100);
    const cls = p > 0 ? "sube" : p < 0 ? "baja" : "igual";
    return `<span class="delta ${cls}">${p > 0 ? "▲" : p < 0 ? "▼" : "="} ${Math.abs(p)}%</span>`;
  }
  // Indicador compacto: ícono + título, cifra con mini línea (serie) o barra de % (pct), y nota al pie
  function kpi({ t, ico: i, v, sufijo = "", serie, pct, nota, acento, tono }) {
    const extra = serie ? G.spark(serie, acento)
      : pct != null ? `<span class="kpi__barra"><small>${pct}%</small><i><b style="width:${Math.min(pct, 100)}%;background:${acento}"></b></i></span>` : "";
    return `<div class="kpi" style="--acento:${acento}">
      <span class="kpi__t"><span class="kpi__ico${tono ? " " + tono : ""}">${ico(i)}</span>${t}</span>
      <span class="kpi__v">${v}<small>${sufijo}</small></span>${extra}
      <span class="kpi__d">${nota}</span></div>`;
  }

  async function cargarResumen() {
    const sec = $("#vista-resumen");
    sec.classList.add("cargando");
    let d;
    api(`/admin/api/antenas?desde=${estado.desde}&hasta=${estado.hasta}`)
      .then((a) => { estado.ultimasAntenas = a; if (estado.vista === "resumen") pintarCalor(a, "#g-calor-resumen"); })
      .catch(() => {});
    try { d = await api(`/admin/api/dashboard?desde=${estado.desde}&hasta=${estado.hasta}`); }
    catch (e) { if (e.message !== "sesión") aviso("No se pudieron cargar los datos"); sec.classList.remove("cargando"); return; }
    estado.ultimoDash = d;
    sec.classList.remove("cargando");
    pintarResumen(d);
  }

  function pintarResumen(d) {
    const k = d.kpi, p = d.previo;
    const pct = (a, b) => (b ? Math.round((a / b) * 100) : 0);
    const pctPromo = pct(k.promociones, k.visitantes), pctPromoPrev = pct(p.promociones, p.visitantes);
    const antenasActivas = d.puntosAcceso.filter((a) => a.visitas).length;
    const porCliente = k.visitantes ? (k.visitas / k.visitantes).toLocaleString("es-PE", { maximumFractionDigits: 1 }) : "0";
    $("#kpis").innerHTML = [
      { t: "Conexiones al WiFi", ico: "grafico", v: fmt.format(k.visitas), serie: d.serie.map((s) => s.visitas), acento: G1,
        nota: `${delta(k.visitas, p.visitas)}vs. ${fCorta(d.rango.previoDesde)} – ${fCorta(d.rango.previoHasta)}` },
      { t: "Clientes únicos", ico: "personas", v: fmt.format(k.visitantes), acento: G2, tono: "t2",
        serie: d.serie.map((s) => s.visitas), nota: `${delta(k.visitantes, p.visitantes)}${porCliente} visitas c/u` },
      { t: "Clientes nuevos", ico: "usuario", v: fmt.format(k.nuevos), serie: d.serie.map((s) => s.nuevos), acento: G3, tono: "t3",
        nota: `${delta(k.nuevos, p.nuevos)}primera visita` },
      { t: "Regresaron", ico: "estrella", v: fmt.format(k.recurrentes), pct: pct(k.recurrentes, k.visitantes), acento: G7, tono: "t3",
        nota: "de los clientes del periodo" },
      { t: "Aceptan promociones", ico: "megafono", v: fmt.format(k.promociones), pct: pctPromo, acento: G4, tono: "t4",
        nota: `${delta(pctPromo, pctPromoPrev)}contactos para marketing` },
      { t: "Extranjeros", ico: "avion", v: fmt.format(k.extranjeros), pct: pct(k.extranjeros, k.visitantes), acento: G2, tono: "t2",
        nota: "con carné o pasaporte" },
      { t: "Antenas activas", ico: "calor", v: fmt.format(antenasActivas), sufijo: `/${fmt.format(d.puntosAcceso.length)}`,
        pct: pct(antenasActivas, d.puntosAcceso.length), acento: G1, nota: "con conexiones en el periodo" },
    ].map(kpi).join("");

    // Serie diaria
    G.area($("#g-serie"), d.serie.map((s) => ({
      etiqueta: fCorta(s.dia), titulo: `${DIAS_LARGO[new Date(s.dia + "T12:00:00Z").getUTCDay()]} ${fLarga(s.dia)}`,
      valores: { visitas: s.visitas, nuevos: s.nuevos },
    })), [
      { clave: "visitas", nombre: "Visitas", color: COLORES.principal },
      { clave: "nuevos", nombre: "Clientes nuevos", color: G3, relleno: 0.1, grosor: 2 },
    ], 215);

    G.dona($("#g-tipos"), [
      { nombre: "Local", valor: d.tipos.local, color: COLORES.local },
      { nombre: "Otras regiones", valor: d.tipos.region, color: COLORES.region },
      { nombre: "Extranjeros", valor: d.tipos.pais, color: COLORES.pais },
    ], { centro: "clientes" });

    G.barras($("#g-horas"), d.horas.map((v, h) => ({ etiqueta: `${h}h`, titulo: `${String(h).padStart(2, "0")}:00 – ${String(h).padStart(2, "0")}:59`, valor: v })), { color: G2, pico: G1, alto: 165 });
    const orden = [1, 2, 3, 4, 5, 6, 0]; // lunes a domingo
    G.barras($("#g-semana"), orden.map((i) => ({ etiqueta: DIAS[i], titulo: DIAS_LARGO[i], valor: d.semana[i] })), { color: G3, pico: G7, alto: 165 });

    G.barrasH($("#g-top"), d.topProcedencias.map((t) => ({ nombre: t.nombre, detalle: TIPO_TXT[t.tipo], valor: t.visitas, color: COLORES[t.tipo] })));
    G.barrasH($("#g-aps"), d.puntosAcceso.map((a) => ({ nombre: a.nombre, valor: a.visitas, color: COLORES.principal })));
    G.dona($("#g-sistemas"), d.sistemas.map((s, i) => ({ nombre: s.nombre, valor: s.visitas, color: G.PALETA[i % G.PALETA.length] })), { centro: "conexiones" });
    G.dona($("#g-fidel"), [
      { nombre: "Nuevos", valor: k.nuevos, color: G1 },
      { nombre: "Regresaron", valor: k.recurrentes, color: G2 },
    ], { centro: "clientes" });
    G.dona($("#g-docs"), [
      { nombre: "DNI", valor: d.documentos.DNI, color: G1 },
      { nombre: "Carné ext.", valor: d.documentos.CE, color: G2 },
      { nombre: "Pasaporte", valor: d.documentos.PAS, color: G3 },
    ], { centro: "clientes" });

    $("#feed").innerHTML = d.recientes.length ? d.recientes.map((r) => `
      <a href="#resumen/${r.id}">
        <span class="avatar">${esc(iniciales(r.nombre, r.apellido))}</span>
        <span><b>${esc(r.nombre)} ${esc(r.apellido)}</b><small>${esc(r.procedencia)}${r.ap ? " · " + esc(r.ap) : ""}</small></span>
        <small>${hace(r.inicio)}</small>
      </a>`).join("") : '<div class="vacio">Aún no hay conexiones</div>';
  }

  /* =========================================================
     ANTENAS WIFI
     ========================================================= */
  const COL_ANTENAS = G.PALETA;
  const ICONO_ANTENA = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M5 12.5a10 10 0 0 1 14 0M8.5 16a5 5 0 0 1 7 0M2 9a15 15 0 0 1 20 0"/><circle cx="12" cy="19.5" r="1"/></svg>';
  const nombreAntena = (a) => a.nombre || `Sin nombre (${a.mac.slice(-5)})`;
  const hora2 = (h) => `${String(h).padStart(2, "0")}:00`;

  $$("[data-calor]").forEach((b) => b.addEventListener("click", () => {
    estado.calor = b.dataset.calor;
    $$("[data-calor]").forEach((x) => x.classList.toggle("activo", x.dataset.calor === estado.calor));
    if (estado.ultimasAntenas) pintarCalor(estado.ultimasAntenas, estado.vista === "resumen" ? "#g-calor-resumen" : "#g-calor");
  }));

  async function cargarAntenas() {
    const sec = $("#vista-antenas");
    sec.classList.add("cargando");
    let d;
    try { d = await api(`/admin/api/antenas?desde=${estado.desde}&hasta=${estado.hasta}`); }
    catch (e) { if (e.message !== "sesión") aviso("No se pudieron cargar las antenas"); sec.classList.remove("cargando"); return; }
    sec.classList.remove("cargando");
    estado.ultimasAntenas = d;
    contador("antenas", "gestion", d.antenas.filter((a) => !a.nombre).length);
    pintarAntenas(d);
  }

  function pintarAntenas(d) {
    // Colores fijos por antena (según su orden de registro) para que no cambien al filtrar
    const orden = [...d.antenas].sort((a, b) => (a.registrada || "~").localeCompare(b.registrada || "~") || a.mac.localeCompare(b.mac));
    const color = Object.fromEntries(orden.map((a, i) => [a.mac, COL_ANTENAS[i % COL_ANTENAS.length]]));
    const activas = d.antenas.filter((a) => a.visitas || a.nombre);

    $("#antenasCards").innerHTML = activas.length ? activas.map((a, i) => {
      const reciente = a.ultima && Date.now() - new Date(a.ultima).getTime() < 24 * 3600e3;
      return `<div class="antena${a.nombre ? "" : " antena--sin-nombre"}" style="--c:${color[a.mac]}">
        <div class="antena__top">
          <div><div class="antena__rank">${a.visitas ? "#" + (i + 1) : "Sin uso"}</div>
            <h3>${esc(nombreAntena(a))}</h3><div class="antena__zona">${esc(a.zona || a.mac)}</div></div>
          <span class="antena__icono">${ICONO_ANTENA}</span>
        </div>
        <div class="antena__v num">${fmt.format(a.visitas)}<small>conexiones</small></div>
        <div class="antena__barra"><div data-w="${a.participacion}"></div></div>
        <div class="antena__datos">
          <div><small>Participación</small><b>${a.participacion}%</b></div>
          <div><small>vs. periodo anterior</small>${delta(a.visitas, a.previo)}</div>
          <div><small>Clientes únicos</small><b class="num">${fmt.format(a.clientes)}</b></div>
          <div><small>Extranjeros</small><b>${a.clientes ? Math.round((a.extranjeros / a.clientes) * 100) : 0}%</b></div>
          <div><small>Hora pico</small><b>${a.horaPico == null ? "—" : hora2(a.horaPico)}</b></div>
          <div><small>Día pico</small><b>${a.diaPico == null ? "—" : DIAS_LARGO[a.diaPico]}</b></div>
        </div>
        <div class="antena__estado${reciente ? "" : " inactiva"}"><i></i>${a.ultima ? "Última conexión " + hace(a.ultima) : "Sin conexiones aún"}</div>
      </div>`;
    }).join("") : '<div class="bloque s12" style="grid-column:1/-1"><div class="vacio">Aún no hay antenas registradas. Agrégalas abajo con su MAC.</div></div>';
    requestAnimationFrame(() => $$(".antena__barra div").forEach((b) => { b.style.width = b.dataset.w + "%"; }));

    // Evolución diaria por antena
    const conDatos = d.antenas.filter((a) => a.visitas);
    $("#leyAntenas").innerHTML = conDatos.map((a) => `<span><i style="background:${color[a.mac]}"></i>${esc(nombreAntena(a))}</span>`).join("");
    G.area($("#g-antenas-serie"), d.fechas.map((f, i) => ({
      etiqueta: fCorta(f), titulo: `${DIAS_LARGO[new Date(f + "T12:00:00Z").getUTCDay()]} ${fLarga(f)}`,
      valores: Object.fromEntries(conDatos.map((a) => [a.mac, a.serie[i]])),
    })), conDatos.map((a) => ({ clave: a.mac, nombre: nombreAntena(a), color: color[a.mac], relleno: 0, grosor: 2.2 })), 280);

    G.dona($("#g-antenas-dona"), conDatos.map((a) => ({ nombre: nombreAntena(a), valor: a.visitas, color: color[a.mac] })), { centro: "conexiones" });
    pintarCalor(d);
    pintarGestion(d);
  }

  function pintarCalor(d, destino = "#g-calor") {
    const conDatos = d.antenas.filter((a) => a.visitas);
    if (estado.calor === "horas") {
      const cols = Array.from({ length: 24 }, (_, h) => `${h}h`);
      G.mapaCalor($(destino), conDatos.map((a) => ({ nombre: nombreAntena(a), valores: a.horas })), cols,
        { titulos: cols.map((_, h) => `${hora2(h)} – ${String(h).padStart(2, "0")}:59`) });
    } else {
      const orden = [1, 2, 3, 4, 5, 6, 0];
      G.mapaCalor($(destino), conDatos.map((a) => ({ nombre: nombreAntena(a), valores: orden.map((i) => a.semana[i]) })),
        orden.map((i) => DIAS[i]), { titulos: orden.map((i) => DIAS_LARGO[i]) });
      $$(`${destino} .calor__col`).forEach((c, i) => { c.textContent = DIAS[orden[i]]; });
    }
  }

  function pintarGestion(d) {
    const lista = [...d.antenas].sort((a, b) => (a.nombre ? 0 : -1) - (b.nombre ? 0 : -1) || b.visitas - a.visitas);
    $("#tbodyAntenas").innerHTML = lista.length ? lista.map((a) => `
      <tr data-mac="${esc(a.mac)}">
        <td><code>${esc(a.mac)}</code>${a.nombre ? "" : ' <span class="badge b-error">sin nombre</span>'}</td>
        <td><input class="input" name="nombre" value="${esc(a.nombre || "")}" placeholder="Ej. Piscina Norte" maxlength="40" aria-label="Nombre de ${esc(a.mac)}"></td>
        <td><input class="input" name="zona" value="${esc(a.zona || "")}" placeholder="Ej. Piscinas" maxlength="40" aria-label="Zona de ${esc(a.mac)}"></td>
        <td class="num">${fmt.format(a.visitas)}</td>
        <td>${a.ultima ? hace(a.ultima) : "—"}</td>
        <td><button class="btn" data-guardar>Guardar</button></td>
      </tr>`).join("") : '<tr><td colspan="6"><div class="vacio">Sin antenas registradas</div></td></tr>';
  }

  async function guardarAntena(mac, nombre, zona) {
    try {
      const r = await fetch("/admin/api/antenas", {
        method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Requested-With": "castillo-admin" },
        body: JSON.stringify({ mac, nombre, zona }),
      });
      if (r.status === 401) { location.replace("/admin/login"); return false; }
      const d = await r.json().catch(() => ({}));
      if (!r.ok || !d.ok) { aviso(d.error || "No se pudo guardar"); return false; }
      aviso(`✔ Antena "${nombre}" guardada`);
      cargarAntenas();
      return true;
    } catch (_) { aviso("Sin conexión con el servidor"); return false; }
  }
  $("#tbodyAntenas").addEventListener("click", (e) => {
    const b = e.target.closest("[data-guardar]");
    if (!b) return;
    const tr = b.closest("tr");
    guardarAntena(tr.dataset.mac, $("[name=nombre]", tr).value, $("[name=zona]", tr).value);
  });
  $("#tbodyAntenas").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && e.target.matches("input")) e.target.closest("tr").querySelector("[data-guardar]").click();
  });
  $("#nuevaAntena").addEventListener("submit", async (e) => {
    e.preventDefault();
    const f = e.target;
    if (await guardarAntena(f.mac.value, f.nombre.value, f.zona.value)) f.reset();
  });

  /* =========================================================
     USUARIOS (solo Soporte, Redes y Telecomunicaciones)
     ========================================================= */
  const AREA_TXT = { soporte: "Soporte, Redes y Telecom.", comercial: "Área Comercial" };
  const PERMISOS = {
    comercial: "Podrá ver el resumen, las antenas y los clientes, y descargar el Excel para campañas. No puede cambiar antenas ni cuentas.",
    soporte: "Acceso total: además de todo lo comercial, gestiona antenas, cuentas de colaboradores y revisa el registro de actividad.",
  };
  const ACCIONES = {
    login_ok: "Ingresó", login_fallido: "Intento fallido", login_bloqueado: "Bloqueado por intentos", acceso_denegado: "Acceso denegado", usuario_creado: "Creó cuenta", usuario_modificado: "Modificó cuenta",
    clave_cambiada: "Cambió su contraseña", antena_guardada: "Editó antena", exportacion: "Descargó Excel",
  };

  function claveTemporal() {
    const letras = "ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz", nums = "23456789";
    const r = (n) => crypto.getRandomValues(new Uint32Array(1))[0] % n;
    let c = "";
    for (let i = 0; i < 8; i++) c += letras[r(letras.length)];
    return c.slice(0, 4) + "-" + nums[r(8)] + nums[r(8)] + nums[r(8)] + c.slice(4);  // ej. KmPa-472xQtz
  }

  async function postJson(url, cuerpo) {
    try {
      const r = await fetch(url, { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Requested-With": "castillo-admin" }, body: JSON.stringify(cuerpo) });
      if (r.status === 401) { location.replace("/admin/login"); return { ok: false }; }
      const d = await r.json().catch(() => ({}));
      return r.ok && d.ok ? { ok: true } : { ok: false, error: d.error || "No se pudo completar la acción" };
    } catch (_) { return { ok: false, error: "Sin conexión con el servidor" }; }
  }

  async function cargarUsuarios() {
    const sec = $("#vista-usuarios");
    sec.classList.add("cargando");
    let u, a;
    try { [u, a] = await Promise.all([api("/admin/api/usuarios"), api("/admin/api/auditoria")]); }
    catch (e) { if (e.message !== "sesión") aviso("No se pudo cargar la lista de usuarios"); sec.classList.remove("cargando"); return; }
    sec.classList.remove("cargando");
    contador("usuarios", "colaboradores", u.usuarios.length);
    contador("usuarios", "actividad", a.eventos.length);
    $("#tbodyUsuarios").innerHTML = u.usuarios.map((x) => `
      <tr data-id="${x.id}" data-codigo="${esc(x.usuario)}" class="${x.activo ? "" : "fila-inactiva"}">
        <td><div class="cel-cliente"><span class="avatar">${esc(iniciales(...x.nombre.split(" ")))}</span>
          <div><b>${esc(x.nombre)}</b><small>${esc(x.usuario)}${x.id === u.yo ? " · tú" : ""}</small></div></div></td>
        <td>${x.id === u.yo ? `<span class="badge b-${x.rol}">${AREA_TXT[x.rol]}</span>` : `
          <select class="input" data-rol aria-label="Área de ${esc(x.usuario)}">
            ${Object.keys(AREA_TXT).map((k) => `<option value="${k}"${k === x.rol ? " selected" : ""}>${AREA_TXT[k]}</option>`).join("")}
          </select>`}</td>
        <td>${!x.activo ? '<span class="badge b-demo">Desactivada</span>' : x.debe_cambiar ? '<span class="badge b-local">Clave temporal</span>' : '<span class="badge b-ok">Activa</span>'}</td>
        <td>${x.ultimo_acceso ? hace(x.ultimo_acceso) : "Nunca"}</td>
        <td><div class="acciones-usuario">${x.id === u.yo ? "" : `
          <button class="btn" data-reset>Restablecer clave</button>
          <button class="btn" data-activo="${x.activo ? 0 : 1}">${x.activo ? "Desactivar" : "Activar"}</button>`}</div></td>
      </tr>`).join("");
    $("#tbodyAuditoria").innerHTML = a.eventos.length ? a.eventos.map((e) => `
      <tr><td>${fHora(e.fecha)}</td><td><b>${esc(e.usuario || "—")}</b></td>
        <td><span class="badge ${["login_fallido", "login_bloqueado", "acceso_denegado"].includes(e.accion) ? "b-error" : e.accion === "login_ok" ? "b-ok" : "b-local"}">${esc(ACCIONES[e.accion] || e.accion)}</span></td>
        <td>${esc(e.detalle || "")}</td><td><small>${esc(e.ip || "")}</small></td></tr>`).join("")
      : '<tr><td colspan="5"><div class="vacio">Sin actividad registrada</div></td></tr>';
  }

  $("#tbodyUsuarios").addEventListener("change", async (e) => {
    if (!e.target.matches("[data-rol]")) return;
    const tr = e.target.closest("tr");
    const r = await postJson(`/admin/api/usuarios/${tr.dataset.id}`, { rol: e.target.value });
    aviso(r.ok ? `✔ ${tr.dataset.codigo} ahora es de ${AREA_TXT[e.target.value]}` : r.error);
    cargarUsuarios();
  });
  $("#tbodyUsuarios").addEventListener("click", async (e) => {
    const tr = e.target.closest("tr");
    if (!tr) return;
    if (e.target.closest("[data-reset]")) {
      const clave = claveTemporal();
      if (!confirm(`Se asignará a ${tr.dataset.codigo} esta contraseña temporal:\n\n${clave}\n\nDeberá cambiarla al ingresar y se cerrarán sus sesiones abiertas. ¿Continuar?`)) return;
      const r = await postJson(`/admin/api/usuarios/${tr.dataset.id}`, { clave });
      if (r.ok) alert(`Contraseña temporal de ${tr.dataset.codigo}:\n\n${clave}\n\nEntrégala en persona; no se volverá a mostrar.`);
      else aviso(r.error);
      cargarUsuarios();
    }
    const b = e.target.closest("[data-activo]");
    if (b) {
      const activar = b.dataset.activo === "1";
      if (!activar && !confirm(`¿Desactivar la cuenta de ${tr.dataset.codigo}? No podrá ingresar y se cerrarán sus sesiones.`)) return;
      const r = await postJson(`/admin/api/usuarios/${tr.dataset.id}`, { activo: activar });
      aviso(r.ok ? `✔ Cuenta ${activar ? "activada" : "desactivada"}` : r.error);
      cargarUsuarios();
    }
  });

  const formU = $("#nuevoUsuario");
  const pintarPermisos = () => { $("#permisosArea").textContent = PERMISOS[formU.rol.value]; };
  formU.rol.addEventListener("change", pintarPermisos);
  pintarPermisos();
  formU.usuario.addEventListener("input", (e) => { e.target.value = e.target.value.toUpperCase(); });
  $("#generarClave").addEventListener("click", () => { formU.clave.value = claveTemporal(); });
  formU.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (!formU.clave.value) formU.clave.value = claveTemporal();
    const datos = { usuario: formU.usuario.value.trim(), nombre: formU.nombre.value.trim(), rol: formU.rol.value, clave: formU.clave.value };
    const r = await postJson("/admin/api/usuarios", datos);
    if (!r.ok) return aviso(r.error);
    alert(`Cuenta creada para ${datos.nombre} (${datos.usuario.toUpperCase()}).\n\nContraseña temporal: ${datos.clave}\n\nEntrégala en persona; deberá cambiarla en su primer ingreso.`);
    formU.reset(); pintarPermisos();
    cargarUsuarios();
  });

  /* ---------------- cambiar mi contraseña ---------------- */
  const modal = $("#modalClave"), formC = $("#formClave");
  function abrirModalClave(obligatorio = false) {
    modal.hidden = false;
    modal.dataset.obligatorio = obligatorio ? "1" : "";
    $("#cancelarClave").hidden = obligatorio;
    $("#claveTitulo").textContent = obligatorio ? "Crea tu contraseña personal" : "Cambiar mi contraseña";
    $("#claveSub").textContent = obligatorio
      ? "Estás usando una contraseña temporal. Crea una nueva de al menos 10 caracteres con letras y números."
      : "Usa al menos 10 caracteres combinando letras y números.";
    $("#claveError").hidden = true;
    formC.reset();
    setTimeout(() => formC.actual.focus(), 50);
  }
  const cerrarModalClave = () => { if (!modal.dataset.obligatorio) modal.hidden = true; };
  $("#abrirClave").addEventListener("click", () => abrirModalClave(false));
  $("#cancelarClave").addEventListener("click", cerrarModalClave);
  modal.addEventListener("click", (e) => { if (e.target === modal) cerrarModalClave(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && !modal.hidden) cerrarModalClave(); });
  formC.addEventListener("input", () => { $("#claveError").hidden = true; });
  formC.addEventListener("submit", async (e) => {
    e.preventDefault();
    const err = (m) => { $("#claveError").textContent = m; $("#claveError").hidden = false; };
    if (!formC.actual.value || !formC.nueva.value) return err("Completa todos los campos.");
    if (formC.nueva.value !== formC.repite.value) return err("Las contraseñas nuevas no coinciden.");
    const r = await postJson("/admin/api/mi-clave", { actual: formC.actual.value, nueva: formC.nueva.value });
    if (!r.ok) return err(r.error);
    const eraObligatorio = !!modal.dataset.obligatorio;
    modal.dataset.obligatorio = ""; modal.hidden = true;
    aviso("✔ Contraseña actualizada");
    if (eraObligatorio) { estado.yo.debeCambiar = false; irA(); }
  });

  /* =========================================================
     CLIENTES
     ========================================================= */
  let temporizador;
  $("#q").addEventListener("input", () => { clearTimeout(temporizador); temporizador = setTimeout(() => { estado.pagina = 1; cargarClientes(); }, 250); });
  ["fTipo", "fPromos", "fOrden", "fRango"].forEach((id) => $("#" + id).addEventListener("change", () => { estado.pagina = 1; cargarClientes(); }));
  $("#pagAnt").addEventListener("click", () => { if (estado.pagina > 1) { estado.pagina--; cargarClientes(); } });
  $("#pagSig").addEventListener("click", () => { estado.pagina++; cargarClientes(); });

  async function contarClientes() {
    const items = subsDe("clientes");
    const totales = await Promise.all(items.map((i) => api("/admin/api/clientes?" + new URLSearchParams({
      tipo: i.filtro.tipo || "", promos: i.filtro.promos || "", porPagina: 5 })).then((d) => d.total).catch(() => 0)));
    items.forEach((i, n) => contador("clientes", i.id, i.id === "frecuentes" ? 0 : totales[n]));
  }
  async function cargarClientes() {
    if (!estado.clientesContados) { estado.clientesContados = true; contarClientes(); }
    const p = new URLSearchParams({ q: $("#q").value.trim(), tipo: $("#fTipo").value, promos: $("#fPromos").value,
      orden: $("#fOrden").value, pagina: estado.pagina, porPagina: 25 });
    if ($("#fRango").checked) { p.set("desde", estado.desde); p.set("hasta", estado.hasta); }
    const sec = $("#vista-clientes");
    sec.classList.add("cargando");
    let d;
    try { d = await api("/admin/api/clientes?" + p); }
    catch (e) { if (e.message !== "sesión") aviso("No se pudo cargar la lista"); sec.classList.remove("cargando"); return; }
    sec.classList.remove("cargando");
    const paginas = Math.max(1, Math.ceil(d.total / d.porPagina));
    if (estado.pagina > paginas) { estado.pagina = paginas; return cargarClientes(); }
    $("#tbody").innerHTML = d.clientes.length ? d.clientes.map((c) => `
      <tr data-id="${c.id}" tabindex="0">
        <td><div class="cel-cliente"><span class="avatar">${esc(iniciales(c.nombre, c.apellido))}</span>
          <div><b>${esc(c.nombre)} ${esc(c.apellido)}</b><small>${esc(c.tipo_documento)} ${esc(c.numero_documento)}</small></div></div></td>
        <td class="cel-contacto">${esc(c.correo)}<small>${esc(celular(c.celular))}</small></td>
        <td>${esc(c.procedencia || "—")}<br><span class="badge b-${c.procedencia_tipo}">${TIPO_TXT[c.procedencia_tipo] || ""}</span></td>
        <td class="num"><b>${c.visitas}</b>${c.visitas > 1 ? ' <span class="badge b-local">recurrente</span>' : ""}</td>
        <td>${fHora(c.ultima)}<br><small class="kpi__d">${hace(c.ultima)}</small></td>
        <td>${c.acepta_promociones ? '<span class="badge b-promo">Sí</span>' : '<span class="badge b-nopromo">No</span>'}</td>
      </tr>`).join("") : `<tr><td colspan="6"><div class="vacio">No hay clientes que coincidan con la búsqueda</div></td></tr>`;
    const ini = d.total ? (d.pagina - 1) * d.porPagina + 1 : 0;
    $("#pagInfo").textContent = `${fmt.format(ini)}–${fmt.format(Math.min(d.pagina * d.porPagina, d.total))} de ${fmt.format(d.total)} clientes`;
    $("#pagAnt").disabled = d.pagina <= 1;
    $("#pagSig").disabled = d.pagina >= paginas;
  }
  $("#tbody").addEventListener("click", (e) => { const tr = e.target.closest("tr[data-id]"); if (tr) location.hash = `clientes/${tr.dataset.id}`; });
  $("#tbody").addEventListener("keydown", (e) => { if (e.key === "Enter") e.target.closest("tr[data-id]")?.click(); });

  /* =========================================================
     FICHA DEL CLIENTE
     ========================================================= */
  const ficha = $("#ficha"), velo = $("#velo");
  async function abrirFicha(id) {
    ficha.innerHTML = '<div class="vacio">Cargando…</div>';
    velo.hidden = false;
    requestAnimationFrame(() => { velo.classList.add("abierto"); ficha.classList.add("abierto"); });
    ficha.setAttribute("aria-hidden", "false");
    let d;
    try { d = await api("/admin/api/clientes/" + id); } catch (_) { ficha.innerHTML = '<div class="vacio">No se encontró el cliente</div>'; return; }
    const c = d.cliente;
    const [modFicha] = location.hash.slice(1).split("/");
    const sinFicha = (modFicha || "resumen") + (estado.sub && modFicha === estado.vista ? "/" + estado.sub : "");
    const promos = d.consentimientos.find((x) => x.tipo === "promociones");
    const terminos = d.consentimientos.find((x) => x.tipo === "terminos");
    ficha.innerHTML = `
      <div class="ficha__head">
        <button class="btn btn--ghost cerrar" aria-label="Cerrar">✕</button>
        <div class="avatar">${esc(iniciales(c.nombre, c.apellido))}</div>
        <h2>${esc(c.nombre)} ${esc(c.apellido)}</h2>
        <p>Cliente desde ${fHora(c.creado_en)}</p>
      </div>
      <div class="ficha__body">
        <div class="mini-kpis">
          <div><b class="num">${c.total_visitas}</b><small>visitas</small></div>
          <div><b class="num">${d.dispositivos.length}</b><small>dispositivos</small></div>
          <div><b>${c.acepta_promociones ? "Sí" : "No"}</b><small>promociones</small></div>
        </div>
        <div class="card"><h3>Datos de contacto</h3><p class="card__sub">Registrados en su última visita</p>
          <div class="datos">
            <div><small>Documento</small><b>${esc(c.tipo_documento)} ${esc(c.numero_documento)}</b></div>
            <div><small>Celular</small><b>${esc(celular(c.celular))}</b></div>
            <div><small>Correo</small><b><a href="mailto:${esc(c.correo)}">${esc(c.correo)}</a></b></div>
            <div><small>Procedencia</small><b>${esc(d.visitas[0]?.procedencia || "—")}</b></div>
          </div>
        </div>
        <div class="card"><h3>Historial de visitas</h3><p class="card__sub">${d.visitas.length} conexiones registradas</p>
          <div class="linea-tiempo">${d.visitas.map((v) => `
            <div class="hito"><i></i><div><b>${fHora(v.inicio)}</b> <span class="badge b-${v.estado === "autorizado" ? "ok" : v.estado}">${esc(v.estado)}</span>
              <small>${esc(v.procedencia)} · ${esc(v.ap || v.ap_mac || "AP desconocido")} · ${esc(v.sistema)} · ${v.minutos_otorgados} min</small></div></div>`).join("")}
          </div>
        </div>
        <div class="card"><h3>Dispositivos</h3><p class="card__sub">Identificados por su dirección MAC</p>
          <div class="lista-simple">${d.dispositivos.map((x) => `<div><code>${esc(x.mac)}</code><small>última vez ${hace(x.ultima_conexion)}</small></div>`).join("") || "<small>Sin dispositivos</small>"}</div>
        </div>
        <div class="card"><h3>Consentimientos (Ley N.° 29733)</h3><p class="card__sub">Último registro de cada autorización</p>
          <div class="lista-simple">
            ${terminos ? `<div><span>Términos y tratamiento de datos</span><small>${terminos.aceptado ? "Aceptó" : "No aceptó"} · v${esc(terminos.version_terminos)} · ${fHora(terminos.fecha)}</small></div>` : ""}
            ${promos ? `<div><span>Promociones</span><small>${promos.aceptado ? "Aceptó" : "No aceptó"} · ${fHora(promos.fecha)}</small></div>` : ""}
          </div>
        </div>
      </div>`;
    const cerrar = () => { location.hash = sinFicha; };
    $(".cerrar", ficha).addEventListener("click", cerrar);
    velo.onclick = cerrar;
    $(".cerrar", ficha).focus();
  }
  function cerrarFicha() {
    velo.classList.remove("abierto"); ficha.classList.remove("abierto");
    ficha.setAttribute("aria-hidden", "true");
    setTimeout(() => { velo.hidden = true; }, 220);
  }
  window.addEventListener("hashchange", () => { if (!/\/\d+$/.test(location.hash)) cerrarFicha(); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape" && ficha.classList.contains("abierto")) $(".cerrar", ficha)?.click(); });

  /* ---------------- redibujar al cambiar el tamaño ---------------- */
  let rz;
  window.addEventListener("resize", () => { clearTimeout(rz); rz = setTimeout(() => { if (estado.vista === "resumen" && estado.ultimoDash) pintarResumen(estado.ultimoDash);
    if (estado.vista === "resumen" && estado.ultimasAntenas) pintarCalor(estado.ultimasAntenas, "#g-calor-resumen");
    if (estado.vista === "antenas" && estado.ultimasAntenas) pintarAntenas(estado.ultimasAntenas); }, 200); });

  /* ---------------- inicio ---------------- */
  (async () => {
    let yo;
    try { yo = await api("/admin/api/yo"); } catch (_) { return; }
    aplicarPermisos(yo);
    if (location.hash.startsWith("#usuarios") && yo.rol !== "soporte") location.hash = "resumen";
    fijarPeriodo(30);
    if (yo.debeCambiar) { abrirModalClave(true); return; }
    irA();
  })();
})();
