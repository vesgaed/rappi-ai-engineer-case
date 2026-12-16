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
