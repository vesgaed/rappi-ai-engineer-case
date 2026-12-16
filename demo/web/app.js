// Panel de la demo. Todo texto que viene del servidor se pone con textContent (nunca innerHTML).
"use strict";

const $ = (sel) => document.querySelector(sel);
const params = new URLSearchParams(location.search);
if (params.get("clave")) { sessionStorage.setItem("clave", params.get("clave")); history.replaceState(null, "", location.pathname); }
const clave = sessionStorage.getItem("clave") || "";
let yo = localStorage.getItem("nombre") || "";
let estado = null;
let mapaListo = false;
const OPC = {
  aprobar: (a) => `✅ Aprobar de ${a.earnings_actual_mxn} a ${a.earnings_recomendado_mxn} MXN`,
  aprobar_todas: () => "✅ Aprobar todas",
  no: () => "❌ No actuar",
  vigilar: () => "👀 Seguir vigilando",
  subir_ya: () => "✅ Subir ya",
};
const ESTADO_OPC = { aprobar: "✅ Aprobado", aprobar_todas: "✅ Aprobadas todas", subir_ya: "✅ Subió ya", no: "❌ No actuar",
  vigilar: "👀 Seguir vigilando", sin_respuesta: "⏭ Sin respuesta (no actuó)" };

function el(tag, attrs = {}, ...hijos) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v; else if (k.startsWith("on")) n.addEventListener(k.slice(2), v); else n.setAttribute(k, v);
  }
  for (const h of hijos) if (h !== null && h !== undefined) n.append(h instanceof Node ? h : document.createTextNode(String(h)));
  return n;
}
function svg(tag, attrs = {}, texto) {
  const n = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v);
  if (texto !== undefined) n.textContent = texto;
  return n;
}
const pct = (x) => `${x >= 0 ? "+" : ""}${Math.round(x * 100)} %`;

async function api(ruta, datos) {
  const opciones = datos === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(datos) };
  opciones.headers = { ...(opciones.headers || {}), ...(clave ? { "X-Demo-Clave": clave } : {}) };
  const r = await fetch(ruta, opciones);
  const j = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(j.error || `Error ${r.status}`);
  return j;
}
const accion = (datos) => api("/api/accion", { nombre: yo, ...datos });

// ------------------------------------------------------------------ pestañas
document.querySelectorAll(".pestanas button").forEach((b) => b.addEventListener("click", () => {
  document.querySelectorAll(".pestanas button").forEach((x) => x.setAttribute("aria-selected", x === b));
  document.querySelectorAll(".tab").forEach((t) => t.classList.toggle("activa", t.id === `tab-${b.dataset.tab}`));
  if (b.dataset.tab === "modulos") cargarModulos();
}));

// ------------------------------------------------------------------ nombre
$("#nombre").value = yo;
$("#btn-unirse").addEventListener("click", async () => {
  yo = $("#nombre").value.trim().slice(0, 40);
  localStorage.setItem("nombre", yo);
  try { await accion({ accion: "unirse" }); aviso("#lluvia-msg", `Hola, ${yo}.`); } catch (e) { aviso("#lluvia-msg", e.message, true); }
});
function aviso(sel, texto, error = false) { const n = $(sel); n.textContent = texto; n.classList.toggle("error", error); }

// ------------------------------------------------------------------ mapa
function color(ratio) {
  if (ratio === undefined || ratio === null) return "#d5dae2";
  if (ratio > 1.8) return "#c8414b";
  if (ratio > 1.2) return "#e9b949";
  if (ratio >= 0.9) return "#2a9d8f";
  return "#9fb6d3";
}
async function cargarMapa() {
  const zonas = await api("/api/mapa");
  const m = $("#mapa");
  for (const z of zonas) {
    const g = svg("g", { "data-zona": z.zona });
    const p = svg("path", { d: z.d, fill: "#d5dae2" });
    p.append(svg("title", {}, z.nombre));
    g.append(p, svg("text", { x: z.cx, y: z.cy }, z.nombre), svg("text", { x: z.cx, y: z.cy + 13, class: "lluvia" }, ""));
    m.append(g);
  }
  mapaListo = true;
}
function pintarMapa(e) {
  if (!mapaListo) return;
  for (const z of e.zonas) {
    const g = document.querySelector(`#mapa g[data-zona="${CSS.escape(z.zona)}"]`);
    if (!g) continue;
    g.querySelector("path").setAttribute("fill", color(z.ultimo && z.ultimo.ratio_con));
    const maxLluvia = Math.max(...z.lluvia_proxima);
    const etiqueta = [z.ultimo ? `${Math.round(z.ultimo.pedidos)} ped / ${Math.round(z.ultimo.rep_con)} rep · ratio ${z.ultimo.ratio_con.toFixed(1)}` : "", maxLluvia >= 0.5 ? `🌧 ${maxLluvia} mm/h` : ""].filter(Boolean).join(" · ");
    g.querySelector("text.lluvia").textContent = etiqueta;
    g.querySelector("title").textContent = `${z.nombre} (${z.nivel})${z.responsable ? ` · decide ${z.responsable}` : ""}\nLluvia +1/+2/+3 h: ${z.lluvia_proxima.join(" / ")} mm/h`;
  }
}

// ------------------------------------------------------------------ pintar todo
function pintar(e) {
  estado = e;
  $("#hora").textContent = e.hora;
  const chip = $("#estado-reloj");
  chip.textContent = e.estado_reloj + (e.segundos_para_avanzar != null ? ` · siguiente hora en ${e.segundos_para_avanzar} s` : "");
  chip.className = "chip" + (e.pendientes ? " pausa" : e.estado_reloj === "corriendo" ? " ok" : "");
  $("#escenario-titulo").textContent = `${e.titulo} · ${e.descripcion} · termina ${e.fin}`;
  $("#estado-telegram").textContent = `Telegram: ${e.telegram}`;
  $("#estado-llm").textContent = e.llm.activo ? `LLM ${e.llm.usadas}/${e.llm.tope}` : "Redacción: plantilla";
  pintarMapa(e);
  pintarDecisiones(e);
  pintarResultados(e);
  pintarMarcador(e);
  pintarAprendizaje(e);
  pintarFeed(e);
  pintarRevelacion(e);
  pintarPresentador(e);
  try { pintarGuia(e); } catch (err) { console.error(err); }
  const nombres = Object.keys(e.participantes);
  $("#participantes").textContent = nombres.length ? `Participantes: ${nombres.join(", ")}` : "";
}

function pintarDecisiones(e) {
  const cont = $("#decisiones");
  cont.replaceChildren();
  $("#n-pendientes").textContent = e.pendientes ? `${e.pendientes} pendiente(s): decide antes de que pase la hora` : "";
  const lista = [...e.decisiones].reverse().slice(0, 8);
  if (!lista.length) cont.append(el("p", { class: "vacio" }, "Todavía no hay decisiones. Cuando el motor vea riesgo, aparecerán aquí y en Telegram."));
  for (const d of lista) {
    const t = el("div", { class: `tarjeta ${d.estado === "pendiente" ? "pendiente" : ""}` });
    const dueno = d.zonas.map((z) => e.asignaciones[z]).filter(Boolean);
    t.append(el("div", { class: "meta" }, `Ronda ${d.ts_ref.slice(11)} · ${d.tipo === "CONSOLIDADO" ? "consolidado" : d.tipo === "PRE_ALERTA_MONITOREO" ? "pre-alerta" : "acción inmediata"} · redacción ${d.redaccion}${dueno.length ? ` · decide ${[...new Set(dueno)].join(", ")}` : ""}`));
    t.append(el("pre", {}, d.texto));
    if (d.estado === "pendiente") {
      const b = el("div", { class: "botones" });
      for (const op of d.opciones) {
        b.append(el("button", { class: op === "no" || op === "vigilar" ? "" : "si", onclick: () => decidir(d.id, op) }, OPC[op](d.resumen || {})));
      }
      t.append(b);
    } else {
      t.append(el("div", { class: "estado" }, `${ESTADO_OPC[d.estado]} por ${d.decidido_por} · ${d.decidido_en}`));
    }
    cont.append(t);
  }
}
async function decidir(id, op) {
  if (!yo && !(estado && estado.presentador)) { aviso("#lluvia-msg", "Escribe tu nombre arriba (paso 1) antes de decidir.", true); $("#nombre").focus(); return; }
  try { await accion({ accion: "decidir", decision: id, opcion: op }); refrescar(); } catch (err) { alert(err.message); }
}

function pintarResultados(e) {
  const tb = $("#resultados");
  tb.replaceChildren();
  const ultimaHora = e.resultados.length ? e.resultados[e.resultados.length - 1].hora : null;
  const filas = e.resultados.filter((f) => f.hora === ultimaHora && (f.lluvia_mm >= 0.5 || f.y)).sort((a, b) => b.ratio_sin - a.ratio_sin);
  if (!filas.length) tb.append(el("tr", {}, el("td", { colspan: 7, class: "vacio" }, "Sin lluvia ni pagos en la última hora.")));
  for (const f of filas) {
    tb.append(el("tr", {},
      el("td", {}, f.zona.replace("MTY_", "").replaceAll("_", " ")), el("td", {}, f.hora), el("td", {}, `${f.lluvia_mm} mm/h`),
      el("td", {}, Math.round(f.pedidos)),
      el("td", { class: f.ratio_con > 1.8 ? "sat" : f.ratio_con <= 1.2 ? "ok" : "" }, `${Math.round(f.rep_con)} · ratio ${f.ratio_con.toFixed(2)}`),
      el("td", { class: f.ratio_sin > 1.8 ? "sat" : "" }, `${Math.round(f.rep_sin)} · ratio ${f.ratio_sin.toFixed(2)}`),
      el("td", {}, f.costo ? `${Math.round(f.costo).toLocaleString("es-MX")} MXN` : "—")));
  }
}

function pintarMarcador(e) {
  const m = e.marcador;
  const filas = [["Horas-zona con lluvia", m.horas_con_lluvia], ["Saturadas con las decisiones", m.saturadas_con], ["Saturadas si nadie actuaba", m.saturadas_sin],
    ["Saturaciones evitadas", m.evitadas], ["Extra pagado", `${Math.round(m.mxn_gastados).toLocaleString("es-MX")} MXN`],
    ["Decisiones aprobadas", m.aprobadas], ["No actuó", m.no_actuo], ["Horas pagadas que no lo necesitaban", m.falsas_alarmas_pagadas]];
  $("#marcador").replaceChildren(...filas.flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
}

function pintarAprendizaje(e) {
  const tb = $("#aprendio");
  tb.replaceChildren();
  const c = e.creencias, i = e.iniciales;
  const zonas = Object.entries(c.zonas).sort((a, b) => b[1].tormentas - a[1].tormentas || a[1].d_flota - b[1].d_flota);
  for (const [z, v] of zonas.slice(0, 8)) {
    tb.append(el("tr", {}, el("td", {}, `Flota con lluvia · ${z.replace("MTY_", "").replaceAll("_", " ")}`), el("td", {}, pct(i.zonas[z].d_flota)),
      el("td", {}, pct(v.d_flota)), el("td", {}, `${pct(v.ic90[0])} a ${pct(v.ic90[1])}`), el("td", {}, v.tormentas)));
  }
  tb.append(el("tr", {}, el("td", {}, "Respuesta al pago (k, % flota por MXN)"), el("td", {}, (i.k.valor * 100).toFixed(2)),
    el("td", {}, (c.k.valor * 100).toFixed(2)), el("td", {}, `${(c.k.ic90[0] * 100).toFixed(2)} a ${(c.k.ic90[1] * 100).toFixed(2)}`), el("td", {}, c.k.tormentas)));
  const p = c.pronostico_3h;
  tb.append(el("tr", {}, el("td", {}, "Pronóstico a 3 h llegó (solo se informa)"), el("td", {}, "—"), el("td", {}, `${p.llego} de ${p.llego + p.se_cayo}`),
    el("td", {}, `tasa ${Math.round(p.tasa * 100)} %`), el("td", {}, "—")));
}

function pintarFeed(e) {
  const f = $("#feed");
  f.replaceChildren(...[...e.feed].reverse().map((m) => el("div", { class: m.tipo }, `${m.hora} · ${m.texto}`)));
}

function pintarRevelacion(e) {
  const r = $("#revelacion");
  if (!e.revelacion) { r.classList.add("oculto"); return; }
  r.classList.remove("oculto");
  const v = e.revelacion;
  const tabla = el("table", { class: "tabla" }, el("thead", {}, el("tr", {}, ...["Parámetro", "El mundo tenía", "El sistema empezó en", "Terminó en", "Incertidumbre (±1 de)", "Tormentas"].map((t) => el("th", {}, t)))));
  const tb = el("tbody");
  for (const [z, x] of Object.entries(v.zonas).filter(([, x]) => x.tormentas).concat([])) {
    tb.append(el("tr", {}, el("td", {}, z.replace("MTY_", "").replaceAll("_", " ")), el("td", {}, pct(x.real)), el("td", {}, pct(x.inicial)), el("td", {}, pct(x.final)), el("td", {}, `±${(x.sd_inicial * 100).toFixed(1)} → ±${(x.sd_final * 100).toFixed(1)} pp`), el("td", {}, x.tormentas)));
  }
  tb.append(el("tr", {}, el("td", {}, "Respuesta al pago (k)"), el("td", {}, (v.k.real * 100).toFixed(2)), el("td", {}, (v.k.inicial * 100).toFixed(2)), el("td", {}, (v.k.final * 100).toFixed(2)), el("td", {}, "—"), el("td", {}, v.k.tormentas)));
  tabla.append(tb);
  r.replaceChildren(el("h2", {}, "🏁 Revelación: lo que tenía el mundo"), tabla,
    el("p", { class: "nota" }, `Confiabilidad real del pronóstico a 3 h: ${Math.round(v.confiabilidad_3h.real * 100)} % (llegó ${v.confiabilidad_3h.llego}, se cayó ${v.confiabilidad_3h.se_cayo}). Semilla ${v.semilla}: con la misma semilla el mundo es el mismo. `
      + "Una tarde aporta una tormenta por zona: con un solo dato la estimación puede acercarse o alejarse del mundo; lo que baja siempre es la incertidumbre. El aprendizaje acumulado se ve en Ciudad B."));
}

// ------------------------------------------------------------------ presentador
let presentadorListo = false;
function pintarPresentador(e) {
  $("#presentador").classList.toggle("oculto", !e.presentador);
  if (!e.presentador) return;
  if (!presentadorListo) {
    $("#sel-escenario").replaceChildren(...Object.entries(e.escenarios).map(([k, t]) => el("option", { value: k }, t)));
    $("#sel-escenario").value = e.escenario;
    $("#semilla").value = e.semilla;
    presentadorListo = true;
  }
  $("#btn-vel").textContent = `×${e.velocidad}`;
  $("#chk-inyeccion").checked = e.permitir_inyeccion;
  $("#chk-llm").checked = e.llm.activo;
  $("#chk-llm").disabled = !e.llm.disponible;
  const personas = Object.keys(e.participantes);
  const actual = $("#sel-persona").value;
  $("#sel-persona").replaceChildren(...personas.map((p) => el("option", { value: p }, p)));
  if (personas.includes(actual)) $("#sel-persona").value = actual;
  if (e.envio_real) {
    $("#estado-real").textContent = `Envío a Telegram: ${e.envio_real.estado}`;
    $("#salida-real").textContent = e.envio_real.salida;
    $("#salida-real").classList.toggle("oculto", !e.envio_real.salida);
  }
}
document.querySelectorAll("[data-acc]").forEach((b) => b.addEventListener("click", () => accion({ accion: b.dataset.acc }).then(refrescar).catch((err) => alert(err.message))));
$("#btn-vel").addEventListener("click", () => accion({ accion: "velocidad", valor: estado && estado.velocidad === 2 ? 1 : 2 }).then(refrescar));
$("#btn-reiniciar").addEventListener("click", () => accion({ accion: "reiniciar", escenario: $("#sel-escenario").value, semilla: Number($("#semilla").value) }).then(refrescar).catch((err) => alert(err.message)));
$("#sel-3h").addEventListener("change", () => accion({ accion: "pronostico_3h", valor: $("#sel-3h").value }));
$("#chk-inyeccion").addEventListener("change", () => accion({ accion: "permitir_inyeccion", valor: $("#chk-inyeccion").checked }));
$("#chk-llm").addEventListener("change", () => accion({ accion: "usar_llm", valor: $("#chk-llm").checked }));
$("#btn-asignar").addEventListener("click", () => accion({ accion: "asignar", nombre: $("#sel-persona").value,
  zonas: [...$("#sel-zonas").selectedOptions].map((o) => o.value), toda_la_ciudad: $("#chk-ciudad").checked }).then(refrescar).catch((err) => alert(err.message)));
$("#btn-choque").addEventListener("click", () => accion({ accion: "choque", zona: $("#choque-zona").value,
  repartidores: Number($("#choque-rt").value) / 100, pedidos: Number($("#choque-ped").value) / 100 }).then(() => alert("Choque aplicado a la próxima hora.")).catch((err) => alert(err.message)));
$("#btn-real").addEventListener("click", () => {
  if (!confirm("Esto ejecuta el agente REAL (Módulo 3) con el clima de ahora y envía al grupo de Telegram. ¿Continuar?")) return;
  accion({ accion: "envio_real" }).then(refrescar).catch((err) => alert(err.message));
});
$("#btn-ejemplo").addEventListener("click", () => {
  if (!confirm("Se envían al grupo de Telegram 3 alertas y un resumen de una tormenta simulada, marcados [SIMULACIÓN]. ¿Continuar?")) return;
  accion({ accion: "envio_ejemplo" }).then(refrescar).catch((err) => alert(err.message));
});

// ------------------------------------------------------------------ lluvia
$("#form-lluvia").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  try {
    await accion({ accion: "inyectar", zona: $("#lluvia-zona").value, mm: Number($("#lluvia-mm").value), en_horas: Number($("#lluvia-h").value) });
    aviso("#lluvia-msg", "Listo: el motor lo verá en la ronda siguiente.");
    refrescar();
  } catch (err) { aviso("#lluvia-msg", err.message, true); }
});

// ------------------------------------------------------------------ módulos
let modulosListos = false;
async function cargarModulos() {
  if (modulosListos) return;
  modulosListos = true;
  $("#herramienta").src = "/herramienta";
  const m = await api("/api/modulos");
  $("#m2-hora").textContent = `escenario frente_sur, hora de referencia ${m.hora_2c}`;
  $("#m2-salida").textContent = m.salida_2c;
  const u = m.umbrales;
  $("#m2-umbrales").replaceChildren(...[["Alerta si el ratio proyectado ≥", u.ratio_alerta], ["Riesgo crítico desde", u.critico],
    ["Bono mínimo", `${u.prima_min} MXN`], ["Tope (máximo histórico)", `${u.tope} MXN`], ["k (flota por MXN)", `${(u.k * 100).toFixed(2)} %`],
    ...Object.entries(u.lluvia_mm).map(([k, v]) => [`Lluvia mínima · ${k}`, `${v} mm/h`])]
    .flatMap(([k, v]) => [el("dt", {}, k), el("dd", {}, v)]));
  $("#m3-mensaje").textContent = m.mensaje_m3;
  $("#g-que").value = m.frases_ejemplo.que_esperar;
  $("#g-por").value = m.frases_ejemplo.por_que_actuar;
}
$("#btn-guardrail").addEventListener("click", async () => {
  try {
    const r = await api("/api/guardrail", { que_esperar: $("#g-que").value, por_que_actuar: $("#g-por").value });
    $("#g-res").textContent = r.valido ? `✅ Pasa el guardrail. Así saldría:\n\n${r.mensaje}` : `❌ Rechazado; saldría la plantilla.\nMotivos:\n- ${r.motivos.join("\n- ")}`;
  } catch (err) { $("#g-res").textContent = err.message; }
});

// ------------------------------------------------------------------ Ciudad B
$("#btn-b").addEventListener("click", async () => {
  $("#btn-b").disabled = true;
  try {
    const r = await api("/api/ciudad_b", { caso: $("#b-caso").value, n: Number($("#b-n").value) });
    graficoB(r);
  } catch (err) { $("#b-texto").textContent = err.message; }
  $("#btn-b").disabled = false;
});
function graficoB(r) {
  const g = $("#b-grafico");
  g.replaceChildren();
  const W = 640, H = 300, L = 50, R = 20, T = 20, B = 40;
  const maxY = Math.max(...r.serie.flatMap((f) => [f.con_monterrey_p90, f.sin_informacion_p90])) * 1.1;
  const x = (i) => L + (i / (r.serie.length - 1)) * (W - L - R);
  const y = (v) => T + (1 - v / maxY) * (H - T - B);
  g.append(svg("line", { x1: L, y1: H - B, x2: W - R, y2: H - B, stroke: "#dde2ea" }));
  for (let k = 0; k <= 4; k++) {
    const v = (maxY * k) / 4;
    g.append(svg("line", { x1: L, x2: W - R, y1: y(v), y2: y(v), stroke: "#eef1f5" }), svg("text", { x: L - 8, y: y(v) + 4, "text-anchor": "end" }, `${Math.round(v * 100)} pp`));
  }
  r.serie.forEach((f, i) => { if (i % Math.ceil(r.serie.length / 12) === 0) g.append(svg("text", { x: x(i), y: H - B + 18, "text-anchor": "middle" }, f.tormenta)); });
  g.append(svg("text", { x: (W + L) / 2, y: H - 4, "text-anchor": "middle" }, "tormentas observadas en Ciudad B"));
  const banda = (campo, colorB) => svg("polygon", { fill: colorB, "fill-opacity": 0.15, stroke: "none",
    points: [...r.serie.map((f, i) => `${x(i)},${y(f[campo + "_p90"])}`), ...[...r.serie].reverse().map((f, i) => `${x(r.serie.length - 1 - i)},${y(f[campo + "_p10"])}`)].join(" ") });
  const linea = (campo, colorL) => svg("polyline", { points: r.serie.map((f, i) => `${x(i)},${y(f[campo])}`).join(" "), fill: "none", stroke: colorL, "stroke-width": 3 });
  g.append(banda("con_monterrey", "#e07a1f"), banda("sin_informacion", "#3f6fa8"), linea("con_monterrey", "#e07a1f"), linea("sin_informacion", "#3f6fa8"));
  g.append(svg("text", { x: W - R, y: T + 4, "text-anchor": "end", style: "fill:#b45309;font-weight:bold" }, "arrancando con Monterrey"),
    svg("text", { x: W - R, y: T + 20, "text-anchor": "end", style: "fill:#3f6fa8;font-weight:bold" }, "arrancando sin información"));
  const pp = (v) => `${Math.round(v * 1000) / 10} pp`;
  const [cero, uno, ultimo] = [r.serie[0], r.serie[1], r.serie[r.serie.length - 1]];
  const mejores = r.tormentas_en_que_monterrey_es_mejor, desde = r.desde_que_tormenta_sin_informacion_es_mejor;
  let lectura;
  if (desde !== null) lectura = `Arrancar sin información es mejor desde la tormenta ${desde}: el a priori de Monterrey estorba en esta ciudad y los datos propios lo corrigen.`;
  else if (mejores.length === r.n_tormentas) lectura = `El a priori de Monterrey es mejor en todas las tormentas (tras la primera: ${pp(uno.con_monterrey)} contra ${pp(uno.sin_informacion)}); la ventaja se reduce a medida que llegan datos propios.`;
  else lectura = `El a priori de Monterrey es mejor en ${mejores.length} de ${r.n_tormentas} tormentas.`;
  $("#b-texto").textContent = `Error medio al estimar cuánta flota se va con lluvia, promedio de ${r.replicas} ciudades simuladas (banda: p10–p90). `
    + `Antes de datos: ${pp(cero.con_monterrey)} con Monterrey contra ${pp(cero.sin_informacion)} sin información. ${lectura} `
    + `Tras ${r.n_tormentas} tormentas: ${pp(ultimo.con_monterrey)} contra ${pp(ultimo.sin_informacion)}.`
    + ` ${r.nota}`;
}


// ------------------------------------------------------------------ demo guiada (una zona, la respuesta al caso)
let zonaGuia = "Santiago";
const hhmm = (ts) => String(ts || "").slice(11, 16);
const horaNum = (t) => parseInt(String(t).slice(0, 2), 10);
const r1 = (x) => (Math.round(x * 10) / 10).toFixed(1);

function avisoGuia(texto, error = false) {
  const m = $("#gd-msg"); m.textContent = texto; m.className = "gd-msg" + (error ? " error" : "");
}
async function accionGuia(datos, ok) {
  try { await accion(datos); avisoGuia(ok || ""); refrescar(); } catch (err) { avisoGuia(err.message, true); }
}
$("#gd-zona").addEventListener("change", () => { zonaGuia = $("#gd-zona").value; if (estado) pintarGuia(estado); });
$("#gd-tormenta").addEventListener("click", () => accionGuia({ accion: "guia_tormenta", zona: zonaGuia, mm: 8 },
  "Tormenta de 8 mm/h en 2 horas: el motor ya la evaluó."));
$("#gd-siguiente").addEventListener("click", () => accionGuia({ accion: "saltar" }, "Pasó una hora."));
$("#gd-falso").addEventListener("click", () => accionGuia({ accion: "guia_falso", zona: zonaGuia, mm: 6 },
  "Pronóstico a 3 h que no se va a cumplir: mira que solo vigila."));
$("#gd-reiniciar").addEventListener("click", () => accionGuia({ accion: "reiniciar", escenario: "libre" }, "Ciudad seca, 11:00."));

function datosZona(e, z) {
  const hist = (e.historial && e.historial[z]) || [];
  const decs = e.decisiones.filter((d) => d.zonas.includes(z));
  const dec = decs[decs.length - 1] || null;
  const alerta = dec && dec.alerta_por_zona ? dec.alerta_por_zona[z] : null;
  return { hist, dec, alerta, base: e.base_ahora ? e.base_ahora[z] : null, info: e.zonas.find((x) => x.zona === z) };
}

function pintarGuia(e) {
  const sel = $("#gd-zona");
  if (!sel.options.length) {
    sel.replaceChildren(...e.zonas.map((z) => el("option", { value: z.zona }, z.nombre)));
    if (!e.zonas.some((z) => z.zona === zonaGuia)) zonaGuia = e.zonas[0].zona;
    sel.value = zonaGuia;
  }
  const d = datosZona(e, zonaGuia);
  $("#gd-hora").textContent = e.hora;
  $("#gd-zona-nombre").textContent = d.info ? d.info.nombre : zonaGuia;
  $("#gd-tormenta").disabled = e.terminada;
  $("#gd-siguiente").disabled = e.terminada;
  pintarBotonesDecision(d.dec);
  pintarBalanza(e, d);
  pintarGrafico(e, d);
  pintarPasos(e, d);
  $("#gd-mensaje").textContent = d.dec ? d.dec.texto : "Todavía no hay alerta para esta zona. Pulsa 1 · Lanzar tormenta.";
}

function pintarBotonesDecision(dec) {
  const cont = $("#gd-decision");
  cont.replaceChildren();
  if (dec && dec.estado === "pendiente") {
    dec.opciones.forEach((op, i) => cont.append(el("button", {
      class: ["aprobar", "aprobar_todas", "subir_ya"].includes(op) ? "aprobar" : "",
      onclick: () => decidir(dec.id, op),
    }, (i === 0 ? "2 · " : "") + (OPC[op] ? OPC[op](dec.resumen) : op))));
  } else if (dec) {
    cont.append(el("span", { class: "chip suave" }, `${ESTADO_OPC[dec.estado] || dec.estado}${dec.decidido_por ? " · " + dec.decidido_por : ""}`));
  } else {
    cont.append(el("button", { disabled: "disabled" }, "2 · Aprobar (espera la alerta)"));
  }
}

function filaBalanza(etq, valor, max, clase) {
  return el("div", { class: "bal-fila" }, el("span", {}, etq),
    el("div", { class: "bal-barra" }, el("i", { class: clase, style: `width:${Math.max(1, Math.min(100, (valor / max) * 100))}%` })),
    el("b", {}, Math.round(valor)));
}
function notaCapacidad(pedidos, rep, quien) {
  const cap = rep * 1.2, dif = pedidos - cap, ratio = rep > 0 ? pedidos / rep : 0;
  const estadoTxt = ratio > 1.8 ? "saturado" : ratio > 1.2 ? "en tensión" : ratio >= 0.9 ? "sano" : "sobra flota";
  return el("p", { class: "bal-nota" }, `${quien}: ${Math.round(rep)} repartidores atienden sin saturarse ~${Math.round(cap)} pedidos → `,
    el("b", { class: dif > 0.5 ? "sat" : "ok" }, dif > 0.5 ? `faltan ${Math.round(dif)} de capacidad` : "alcanza"),
    ` · ratio ${r1(ratio)} (${estadoTxt})`);
}
function pintarBalanza(e, d) {
  const cont = $("#gd-balanza");
  cont.replaceChildren();
  const bloques = [];
  const f = d.hist.length ? d.hist[d.hist.length - 1] : null;
  if (f && f.hora === e.hora) {
    const dif = Math.abs(f.rep_con - f.rep_sin) > 0.05;
    bloques.push({ titulo: `Ahora, ${f.hora} · lluvia ${f.lluvia_mm} mm/h${f.y ? ` · pago ${f.y} MXN` : ""}`, pedidos: f.pedidos,
      caps: dif ? [["Con la decisión", f.rep_con, "b-cap-con"], ["Sin actuar", f.rep_sin, "b-cap-sin"]] : [["Flota", f.rep_con, "b-cap"]] });
  } else if (d.base) {
    bloques.push({ titulo: `Ahora, ${e.hora} · en seco, a tarifa base (${d.base.tarifa} MXN)`, pedidos: d.base.pedidos, caps: [["Flota", d.base.repartidores, "b-cap"]] });
  }
  const a = d.alerta;
  if (a && horaNum(hhmm(a.hora_objetivo)) > horaNum(e.hora)) {
    const p = a.pedidos_proyectados;
    bloques.push({ titulo: `Proyección del motor para las ${hhmm(a.hora_objetivo)} · ${a.precipitacion_esperada_mm} mm/h`, pedidos: p,
      caps: [["Sin actuar", p / a.ratio_proyectado, "b-cap-sin"], [`Con el pago (${a.earnings_actual_mxn} → ${a.earnings_recomendado_mxn} MXN)`, p / a.ratio_con_accion, "b-cap-con"]] });
  }
  if (!bloques.length) { cont.append(el("p", { class: "vacio" }, "Sin datos todavía.")); return; }
  const max = Math.max(...bloques.flatMap((b) => [b.pedidos, ...b.caps.map((c) => c[1] * 1.2)])) * 1.05;
  for (const b of bloques) {
    const div = el("div", { class: "bal-bloque" }, el("h3", {}, b.titulo), filaBalanza("Pedidos", b.pedidos, max, "b-pedidos"));
    for (const [etq, rep, clase] of b.caps) div.append(filaBalanza(`${etq}: capacidad sana`, rep * 1.2, max, clase));
    for (const [etq, rep] of b.caps) div.append(notaCapacidad(b.pedidos, rep, etq));
    cont.append(div);
  }
}

function pintarGrafico(e, d) {
  const g = $("#gd-grafico");
  g.replaceChildren();
  const L = 48, R = 744, T = 14, B = 226, LL = 292, h0 = horaNum(e.inicio), h1 = horaNum(e.fin);
  const ratios = d.hist.flatMap((f) => [f.ratio_con, f.ratio_sin]).concat(d.alerta ? [d.alerta.ratio_proyectado] : []);
  const yMax = Math.min(5, Math.max(3, ...ratios) * 1.08);   // lo que pasa de 5 se dibuja en el borde
  const x = (h) => L + ((h - h0) / Math.max(1, h1 - h0)) * (R - L);
  const y = (r) => B - (Math.min(r, yMax) / yMax) * (B - T);
  [[0, 0.9, "#e8eef6", "sobra flota"], [0.9, 1.2, "#d6efe9", "sano"], [1.2, 1.8, "#fbf0d4", "tensión"], [1.8, yMax, "#f7dadd", "saturado"]]
    .forEach(([a, b, col, etq]) => {
      g.append(svg("rect", { x: L, y: y(b), width: R - L, height: y(a) - y(b), fill: col }));
      g.append(svg("text", { x: R - 6, y: y(b) + 14, "text-anchor": "end", "font-size": 12, fill: "#6b7487" }, etq));
    });
  [[1.2, "1.2"], [1.5, "1.5 alerta"], [1.8, "1.8"]].forEach(([r, t]) => {
    g.append(svg("line", { x1: L, x2: R, y1: y(r), y2: y(r), stroke: "#9aa3b2", "stroke-dasharray": "3 4" }));
    g.append(svg("text", { x: L - 6, y: y(r) + 4, "text-anchor": "end", "font-size": 11, fill: "#4a5568" }, t));
  });
  for (let h = h0; h <= h1; h++) g.append(svg("text", { x: x(h), y: 322, "text-anchor": "middle", "font-size": 12, fill: "#4a5568" }, `${h}h`));
  g.append(svg("text", { x: L - 6, y: LL + 4, "text-anchor": "end", "font-size": 11, fill: "#3f6fa8" }, "lluvia"));
  const barra = (h, mm, op) => {
    if (mm < 0.1) return;
    const alto = (Math.min(mm, 12) / 12) * 50;
    g.append(svg("rect", { x: x(h) - 10, y: LL + 10 - alto, width: 20, height: alto, fill: "#3f6fa8", opacity: op, rx: 2 }));
    g.append(svg("text", { x: x(h), y: LL + 6 - alto, "text-anchor": "middle", "font-size": 11, fill: "#3f6fa8" }, r1(mm)));
  };
  d.hist.forEach((f) => barra(horaNum(f.hora), f.lluvia_mm, 0.95));
  (d.info ? d.info.lluvia_proxima : []).forEach((mm, i) => barra(horaNum(e.hora) + i + 1, mm, 0.35));
  d.hist.filter((f) => f.y).forEach((f) => {
    g.append(svg("rect", { x: x(horaNum(f.hora)) - 27, y: B + 4, width: 54, height: 16, fill: "#e07a1f", rx: 3 }));
    g.append(svg("text", { x: x(horaNum(f.hora)), y: B + 16, "text-anchor": "middle", "font-size": 11, fill: "#fff" }, `${f.y} MXN`));
  });
  const linea = (campo, color, guion) => {
    if (!d.hist.length) return;
    g.append(svg("polyline", { points: d.hist.map((f) => `${x(horaNum(f.hora))},${y(f[campo])}`).join(" "), fill: "none", stroke: color,
      "stroke-width": 3, "stroke-dasharray": guion || "" }));
    d.hist.forEach((f) => g.append(svg("circle", { cx: x(horaNum(f.hora)), cy: y(f[campo]), r: 4, fill: color })));
  };
  linea("ratio_sin", "#c8414b", "7 5");
  linea("ratio_con", "#2a9d8f");
  if (!d.hist.length && d.base) g.append(svg("circle", { cx: x(horaNum(e.hora)), cy: y(d.base.pedidos / d.base.repartidores), r: 5, fill: "#3f6fa8" }));
  const a = d.alerta;
  if (a && horaNum(hhmm(a.hora_objetivo)) > horaNum(e.hora)) {
    const px = x(horaNum(hhmm(a.hora_objetivo)));
    const ult = d.hist.length ? d.hist[d.hist.length - 1] : null;
    const desde = ult ? [x(horaNum(ult.hora)), y(ult.ratio_con)] : d.base ? [x(horaNum(e.hora)), y(d.base.pedidos / d.base.repartidores)] : null;
    [[a.ratio_proyectado, "#c8414b", `sin actuar ~${r1(a.ratio_proyectado)}`], [a.ratio_con_accion, "#2a9d8f", `con el pago ~${r1(a.ratio_con_accion)}`]]
      .forEach(([r, col, t]) => {
        if (desde) g.append(svg("line", { x1: desde[0], y1: desde[1], x2: px, y2: y(r), stroke: col, "stroke-dasharray": "2 4", "stroke-width": 2 }));
        g.append(svg("circle", { cx: px, cy: y(r), r: 6, fill: "#fff", stroke: col, "stroke-width": 3 }));
        g.append(svg("text", { x: px + 10, y: y(r) + 4, "font-size": 12, "font-weight": "bold", fill: col }, t));
      });
  }
  const xa = x(horaNum(e.hora));
  g.append(svg("line", { x1: xa, x2: xa, y1: T, y2: LL + 10, stroke: "#1b2233", "stroke-width": 1.5 }));
  g.append(svg("text", { x: xa + 4, y: T + 12, "font-size": 11, "font-weight": "bold", fill: "#1b2233" }, "ahora"));
}

function pintarPasos(e, d) {
  const a = d.alerta, dec = d.dec, ev = a ? a.evidencia_historica || {} : {};
  const nombre = d.info ? d.info.nombre : zonaGuia;
  const conLluvia = d.hist.filter((f) => f.lluvia_mm >= 0.5);
  const fl = conLluvia[conLluvia.length - 1];
  const pasoTermino = fl && d.hist[d.hist.length - 1].lluvia_mm < 0.5;
  const accion = a && a.tipo_alerta === "ACCION_INMEDIATA";
  const pasos = [
    ["P1", "La operación en seco",
      d.base ? `En una hora seca normal a las ${e.hora}, ${nombre} tiene ~${Math.round(d.base.pedidos)} pedidos y ${Math.round(d.base.repartidores)} repartidores: ratio ${r1(d.base.pedidos / d.base.repartidores)}. En seco la saturación vive en almuerzo y cena; la lluvia la multiplica.`
        : "En seco la saturación vive en almuerzo y cena; la lluvia la multiplica."],
    ["P2 · P3", "Llega la lluvia: una tijera",
      a ? `En lluvias parecidas aquí, los pedidos suben ${Math.round(ev.d_pedidos_pct)} % y los repartidores bajan ${Math.round(-ev.d_repartidores_pct)} % (P2). ${nombre} es zona ${String(a.nivel_sensibilidad).toLowerCase()}: no todas las zonas pierden igual (P3).`
        : "Pulsa 1 · Lanzar tormenta: entra una lluvia fuerte en 2 horas. Suben los pedidos y bajan los repartidores al mismo tiempo."],
    ["Módulo 2", "El motor decide cuándo y cuánto",
      a ? `Proyecta ${r1(a.ratio_proyectado)} pedidos por repartidor a las ${hhmm(a.hora_objetivo)} (alerta desde 1.5, saturación sobre 1.8). ${accion ? "Faltan 2 horas o menos: pide actuar" : "A 3 horas solo avisa, sin gastar"}. ${accion ? `Recomienda de ${a.earnings_actual_mxn} a ${a.earnings_recomendado_mxn} MXN desde las ${hhmm(a.aplicar_desde)}: lo que devuelve la zona a ~1.2, con +2.8 % de repartidores por MXN extra (P5)${a.y_con_tope ? `; con el tope de 97 MXN queda en ~${r1(a.ratio_con_accion)}` : ""}.` : ""}`
        : "Con el pronóstico de las próximas 3 horas proyecta pedidos por repartidor y decide: alerta desde 1.5, de X a Y MXN y desde qué hora."],
    ["Módulo 3", "La alerta llega a Telegram",
      dec ? `El agente la envió al grupo (redacción: ${dec.redaccion}) con zona y riesgo, qué va a pasar, de X a Y y desde qué hora, por qué actuar y qué vigilar. ${dec.estado === "pendiente" ? "Se aprueba aquí o con el botón en Telegram: la primera pulsación gana." : `Decisión: ${ESTADO_OPC[dec.estado] || dec.estado}.`}`
        : "El mensaje sale con los 5 elementos que pide el caso y botones para decidir."],
    ["Resultado · P4", "Con la decisión y sin ella",
      fl ? `A las ${fl.hora} (${fl.lluvia_mm} mm/h): con la decisión ${Math.round(fl.rep_con)} repartidores, ratio ${r1(fl.ratio_con)}; sin actuar ${Math.round(fl.rep_sin)}, ratio ${r1(fl.ratio_sin)}. ${fl.costo ? `Costo extra de esa hora: ${Math.round(fl.costo).toLocaleString("es-MX")} MXN.` : "Esa hora no tuvo pago extra."} El dinero va donde hay riesgo: en marzo se pagaron 36 k MXN de bono en horas secas sin riesgo (P4).`
        : "Pulsa 3 · Siguiente hora: el mundo resuelve cada hora con la decisión y sin ella, con el mismo azar."],
    ["Arquitectura", "Falsos positivos, fatiga y otras ciudades",
      "🌦 Pronóstico que no llega: a 3 h solo vigila y, si a 2 h no se confirma, no gasta. Lanzar otra vez la tormenta en la misma zona no repite el aviso (memoria por evento). Otras ciudades: misma lógica, otras tablas (pestaña Ciudad B)."],
  ];
  let activos;
  if (pasoTermino) activos = [4, 5];
  else if (fl) activos = [4];
  else if (dec && dec.estado === "pendiente") activos = [1, 2, 3];
  else if (dec) activos = [4];
  else activos = [0, 1];
  const ol = $("#gd-pasos");
  ol.replaceChildren(...pasos.map(([etq, tit, txt], i) => el("li", { class: activos.includes(i) ? "activo" : i < Math.min(...activos) ? "hecho" : "" },
    el("span", { class: "etq" }, etq), el("b", { class: "tit" }, tit), el("p", {}, txt))));
}

// ------------------------------------------------------------------ arranque
async function refrescar() {
  try { pintar(await api("/api/estado")); } catch (err) { $("#estado-reloj").textContent = `sin conexión con el servidor (${err.message})`; }
}
(async () => {
  await cargarMapa().catch(() => {});
  const e = await api("/api/estado");
  const opciones = () => e.zonas.map((z) => el("option", { value: z.zona }, z.nombre));
  $("#lluvia-zona").replaceChildren(...opciones());
  $("#sel-zonas").replaceChildren(...opciones());
  $("#choque-zona").replaceChildren(...opciones());
  pintar(e);
  setInterval(refrescar, 2000);
})();

// Enlace directo a una pestaña: /#modulos, /#ciudadb, /#como (Ciudad B corre sola la primera vez).
(() => {
  const tab = location.hash.slice(1);
  const boton = document.querySelector(`.pestanas button[data-tab="${CSS.escape(tab)}"]`);
  if (!boton) return;
  boton.click();
  if (tab === "ciudadb") $("#btn-b").click();
})();
