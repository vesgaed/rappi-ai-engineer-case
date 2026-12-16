"""Núcleo del simulador: una ronda por hora simulada, con el motor y la redacción entregados.

Sin I/O de red: el servidor y el bot leen el estado y aplican eventos; los mensajes que hay que
mandar a Telegram quedan en `salidas` para que el bot los envíe.

Una ronda (hora simulada t):
1. Pronóstico de t+1..t+3 por zona (escenario + lluvia inyectada; el mundo decide si la lluvia
   anunciada a 3 h llega o se cae).
2. `reglas.evaluar_pronostico` con lo que el sistema cree hoy y `evaluar_deduplicacion` con
   memoria propia de la simulación (nunca la del agente real).
3. Una tarjeta por zona (máximo 3; el resto en un consolidado) con el mismo mensaje del Módulo 3.
4. El reloj espera las decisiones. Al avanzar, el mundo resuelve t+1 con la decisión y sin ella
   (mismo ruido), se publica el resultado y el sistema aprende de lo observado.
"""

from __future__ import annotations

import copy
import math
import secrets
import time
from dataclasses import dataclass, field

import pandas as pd

import _rutas  # noqa: F401
import aprendizaje
import mundo as mundo_mod
import prompts
import reglas
from clima import _tipo_dia
from deduplicacion import evaluar_deduplicacion
from escenarios import ESCENARIOS_DEMO
from memoria_y_resumen import agrupar_alertas_antifatiga

UMBRAL_SATURACION = 1.8
HORAS_DE_PAGO = 3              # el pago aprobado rige desde `aplicar_desde` al menos 3 h y se renueva mientras siga lloviendo en la zona
OPCIONES = {
    "ACCION_INMEDIATA": ("aprobar", "no"),
    "PRE_ALERTA_MONITOREO": ("vigilar", "subir_ya"),
    "CONSOLIDADO": ("aprobar_todas", "no"),
}
ETIQUETA_OPCION = {
    "aprobar": "✅ Aprobado", "aprobar_todas": "✅ Aprobadas todas", "subir_ya": "✅ Subió ya",
    "no": "❌ No actuar", "vigilar": "👀 Seguir vigilando", "sin_respuesta": "⏭ Sin respuesta (no actuó)",
}


class ErrorDecision(ValueError):
    """Una decisión que no se puede aplicar (ya decidida, zona de otra persona, opción inválida)."""


def _ts(texto) -> pd.Timestamp:
    return pd.Timestamp(texto)


def _hhmm(ts: pd.Timestamp) -> str:
    return pd.Timestamp(ts).strftime("%H:%M")


@dataclass
class Simulacion:
    refs: object
    cal: object
    escenario: str = "tormenta_pico"
    semilla: int = 7
    confiabilidad: float | None = None
    usar_mundo_fijo: object | None = None

    def __post_init__(self) -> None:
        if self.escenario not in ESCENARIOS_DEMO:
            raise ValueError(f"Escenario desconocido: {self.escenario}")
        esc = ESCENARIOS_DEMO[self.escenario]
        conf = self.confiabilidad if self.confiabilidad is not None else esc.get("confiabilidad")
        self.mundo = self.usar_mundo_fijo or mundo_mod.sortear_mundo(self.refs, self.cal, self.semilla, conf)
        self.creencias = aprendizaje.creencias_desde_modulo1(self.refs, self.cal)
        self.creencias_iniciales = copy.deepcopy(self.creencias)
        self.inicio = _ts(esc["inicio"]).floor("h")
        self.fin = self.inicio + pd.Timedelta(hours=int(esc["horas"]))
        self.reloj = self.inicio
        self.zonas = list(self.refs.sensibilidad.index)
        self.plan: dict[tuple[str, pd.Timestamp], float] = {
            (z, self.inicio + pd.Timedelta(hours=int(h))): float(mm)
            for z, horas in esc["lluvia"].items() for h, mm in horas.items()
        }
        self.inyectada: dict[tuple[str, pd.Timestamp], float] = {}
        self.llega: dict[tuple[str, pd.Timestamp], bool] = {}
        self.vista_a_3h: set[tuple[str, pd.Timestamp]] = set()
        self.forzar_3h: bool | None = None   # presentador: None = lo decide el mundo; True llega; False se cae
        self.estado_dedup: dict = {}
        self.decisiones: list[dict] = []
        self.pagos: list[dict] = []
        self.resultados: list[dict] = []
        self.feed: list[dict] = []
        self.salidas: list[dict] = []
        self.participantes: dict[str, dict] = {}
        self.asignaciones: dict[str, str] = {}
        self.choques: dict[str, dict] = {}
        self.tormentas: dict[str, dict] = {}
        self.contador_tormentas = 0
        self.evento_k = {"obs": [], "escala": [], "var_extra": []}   # k: un dato por evento de ciudad
        self.sesion = secrets.token_hex(2)   # las tarjetas viejas de Telegram no deciden en una sesión nueva
        self.marcador = {"horas_con_lluvia": 0, "saturadas_con": 0, "saturadas_sin": 0, "evitadas": 0,
                         "mxn_gastados": 0.0, "aprobadas": 0, "no_actuo": 0, "falsas_alarmas_pagadas": 0}
        self.aprendido: list[str] = []
        self.terminada = False
        self.revelacion: dict | None = None
        self.ronda = 0
        self._iniciar_ronda()

    # ------------------------------------------------------------------ lluvia
    def _llega(self, zona: str, ts: pd.Timestamp) -> bool:
        clave = (zona, ts)
        if clave not in self.llega:
            horizonte = int((ts - self.reloj) / pd.Timedelta(hours=1))
            if horizonte >= 3:
                self.vista_a_3h.add(clave)
                self.llega[clave] = (self.forzar_3h if self.forzar_3h is not None
                                     else mundo_mod.llega_lluvia_3h(self.mundo, zona, ts))
            else:
                self.llega[clave] = True
        return self.llega[clave]

    def lluvia_anunciada(self, zona: str, ts: pd.Timestamp) -> float:
        return self.plan.get((zona, ts), 0.0) + self.inyectada.get((zona, ts), 0.0)

    def lluvia_real(self, zona: str, ts: pd.Timestamp) -> float:
        plan = self.plan.get((zona, ts), 0.0)
        if plan > 0 and not self._llega(zona, ts):
            plan = 0.0
        return plan + self.inyectada.get((zona, ts), 0.0)

    def pronostico(self) -> pd.DataFrame:
        """Mismo formato que `clima.obtener_pronostico_demo`: t+1..t+3 por zona."""
        filas = []
        for zona in self.zonas:
            for h in (1, 2, 3):
                ts = self.reloj + pd.Timedelta(hours=h)
                self._llega(zona, ts)
                mm = self.lluvia_anunciada(zona, ts) if h == 3 else self.lluvia_real(zona, ts)
                filas.append({"zone": zona, "timestamp": ts, "date": ts.strftime("%Y-%m-%d"), "hour": int(ts.hour),
                              "day_type": _tipo_dia(ts), "precipitation_mm": round(mm, 2), "fuente": "simulacion"})
        return pd.DataFrame(filas)

    # ------------------------------------------------------------------ ronda
    def _publicar(self, texto: str, telegram: bool = True, tipo: str = "texto") -> None:
        self.feed.append({"hora": _hhmm(self.reloj), "tipo": tipo, "texto": texto})
        if telegram:
            self.salidas.append({"tipo": "texto", "texto": texto})

    def _iniciar_ronda(self) -> None:
        self.ronda += 1
        self._evaluar()

    def _evaluar(self, motivo: str = "") -> None:
        """Corre el motor sobre el pronóstico de ahora. Al inicio de cada hora y cada vez que se inyecta lluvia;
        la memoria por evento evita repetir zonas ya avisadas."""
        ts_ref = self.reloj.strftime("%Y-%m-%d %H:%M")
        refs_hoy = aprendizaje.refs_con_creencias(self.refs, self.creencias)
        alertas = reglas.evaluar_pronostico(self.pronostico(), self.reloj, refs_hoy)
        dedup = evaluar_deduplicacion(alertas, self.estado_dedup, self.reloj)
        self.estado_dedup = dict(dedup.nuevo_estado)
        emitidas = [a.to_dict() for a in dedup.emitidas]
        individuales, resto = agrupar_alertas_antifatiga(emitidas, 3)

        nuevas = []
        for alerta in individuales:
            nuevas.append(self._nueva_decision(alerta["tipo_alerta"], [alerta], ts_ref))
        if resto:
            nuevas.append(self._nueva_decision("CONSOLIDADO", resto, ts_ref))

        lluvia_ahora = sorted({z for z in self.zonas for h in (1, 2, 3)
                               if self.lluvia_anunciada(z, self.reloj + pd.Timedelta(hours=h)) >= 0.5})
        contexto = f"lluvia anunciada en {len(lluvia_ahora)} zonas" if lluvia_ahora else "sin lluvia a la vista"
        indicacion = (f"🧭 [SIMULACIÓN] {'Reevaluación' if motivo else 'Ronda'} {_hhmm(self.reloj)}"
                      f"{' (' + motivo + ')' if motivo else ''} · {contexto} · {len(nuevas)} decisión(es)")
        if dedup.suprimidas:
            indicacion += f" · {len(dedup.suprimidas)} zona(s) ya avisada(s), sin repetir"
        self._publicar(indicacion, telegram=bool(nuevas), tipo="ronda")
        for d in nuevas:
            self.salidas.append({"tipo": "tarjeta", "decision": d["id"]})

    def _nueva_decision(self, tipo: str, alertas: list[dict], ts_ref: str) -> dict:
        if tipo == "CONSOLIDADO":
            texto = prompts.renderizar_consolidado(alertas, ts_ref, simulacion=True)
        else:
            texto = prompts.renderizar_mensaje(alertas[0], prompts.frases_plantilla(alertas[0], ts_ref), ts_ref,
                                               simulacion=True)
        decision = {
            "id": f"{self.sesion}-r{self.ronda}-{len(self.decisiones) + 1}",
            "tipo": tipo,
            "zonas": [a["zona"] for a in alertas],
            "alertas": alertas,
            "ts_ref": ts_ref,
            "texto": texto,
            "redaccion": "plantilla",
            "opciones": list(OPCIONES[tipo]),
            "estado": "pendiente",
            "decidido_por": None,
            "decidido_en": None,
            "message_id": None,
        }
        self.decisiones.append(decision)
        return decision

    def pendientes(self) -> list[dict]:
        return [d for d in self.decisiones if d["estado"] == "pendiente"]

    def decision(self, decision_id: str) -> dict:
        if not str(decision_id).startswith(self.sesion + "-"):
            raise ErrorDecision("Esa tarjeta es de una simulación anterior.")
        for d in self.decisiones:
            if d["id"] == decision_id:
                return d
        raise ErrorDecision("Esa decisión no existe.")

    # ------------------------------------------------------------------ eventos
    def unirse(self, nombre: str, canal: str = "web") -> None:
        nombre = nombre.strip()[:40]
        if nombre and nombre not in self.participantes:
            self.participantes[nombre] = {"canal": canal, "desde": time.strftime("%H:%M")}

    def asignar(self, nombre: str, zonas: list[str]) -> None:
        if isinstance(zonas, str):
            zonas = [zonas]
        desconocidas = [z for z in zonas if z not in self.zonas]
        if desconocidas:
            raise ErrorDecision(f"Zona desconocida: {desconocidas[0]}")
        for z in list(self.asignaciones):
            if self.asignaciones[z] == nombre:
                del self.asignaciones[z]
        for z in zonas:
            self.asignaciones[z] = nombre

    def decidir(self, decision_id: str, opcion: str, persona: str) -> dict:
        d = self.decision(decision_id)
        if d["estado"] != "pendiente":
            raise ErrorDecision(f"Ya se decidió: {ETIQUETA_OPCION[d['estado']]} por {d['decidido_por']}.")
        if opcion not in d["opciones"]:
            raise ErrorDecision("Esa opción no aplica a esta tarjeta.")
        duenos = {self.asignaciones[z] for z in d["zonas"] if z in self.asignaciones}
        if duenos and persona not in duenos:
            raise ErrorDecision(f"Esta zona la decide {', '.join(sorted(duenos))}.")
        self._cerrar_decision(d, opcion, persona)
        return d

    def _cerrar_decision(self, d: dict, opcion: str, persona: str) -> None:
        d["estado"], d["decidido_por"] = opcion, persona
        d["decidido_en"] = f"{_hhmm(self.reloj)} (hora simulada)"
        if opcion in ("aprobar", "aprobar_todas", "subir_ya"):
            self.marcador["aprobadas"] += 1
            for a in d["alertas"]:
                if opcion == "aprobar_todas" and a.get("tipo_alerta") != "ACCION_INMEDIATA":
                    continue   # en un consolidado, las pre-alertas no gastan: se decide cuando llegue su acción
                desde = self.reloj + pd.Timedelta(hours=1) if opcion == "subir_ya" else _ts(a["aplicar_desde"])
                desde = max(desde, self.reloj + pd.Timedelta(hours=1))
                self._agregar_pago(a["zona"], int(a["earnings_recomendado_mxn"]), desde,
                                   desde + pd.Timedelta(hours=HORAS_DE_PAGO - 1), d["id"])
        elif opcion in ("no", "sin_respuesta"):
            self.marcador["no_actuo"] += 1
        self.feed.append({"hora": _hhmm(self.reloj), "tipo": "decision",
                          "texto": f"{ETIQUETA_OPCION[opcion]} por {persona} · {', '.join(map(prompts.nombre_visible, d['zonas']))}"})
        self.salidas.append({"tipo": "editar", "decision": d["id"]})

    def _agregar_pago(self, zona: str, y: int, desde: pd.Timestamp, hasta: pd.Timestamp, decision: str) -> None:
        """Un pago por zona y evento: si ya hay uno que se toca con este, se unen (nunca se paga doble)."""
        for p in self.pagos:
            if p["zona"] == zona and p["desde"] - pd.Timedelta(hours=1) <= hasta and desde <= p["hasta"] + pd.Timedelta(hours=1):
                p.update(desde=min(p["desde"], desde), hasta=max(p["hasta"], hasta), y=max(p["y"], y))
                return
        self.pagos.append({"zona": zona, "y": y, "desde": desde, "hasta": hasta, "decision": decision})

    def inyectar_lluvia(self, zona: str, mm: float, en_horas: int) -> None:
        if zona not in self.zonas or not 1 <= int(en_horas) <= 3 or not 0 <= float(mm) <= 30:
            raise ErrorDecision("Lluvia inválida: zona conocida, 0–30 mm/h, en 1 a 3 horas.")
        ts = self.reloj + pd.Timedelta(hours=int(en_horas))
        self.inyectada[(zona, ts)] = float(mm)
        self.llega[(zona, ts)] = self.llega.get((zona, ts), True)
        self._publicar(f"🌧️ Lluvia inyectada: {prompts.nombre_visible(zona)} {mm:g} mm/h a las {_hhmm(ts)}",
                       telegram=False, tipo="evento")
        if not self.terminada:   # el motor la evalúa ya: si cae en la hora siguiente, la ronda que viene no la vería
            self._evaluar(f"lluvia inyectada en {prompts.nombre_visible(zona)}")

    def pronostico_falso(self, zona: str, mm: float = 6.0) -> None:
        """Falso positivo: el pronóstico a 3 h anuncia lluvia que no va a llegar (demo guiada)."""
        if zona not in self.zonas:
            raise ErrorDecision(f"Zona desconocida: {zona}")
        ts = self.reloj + pd.Timedelta(hours=3)
        self.plan[(zona, ts)] = float(mm)
        self.llega[(zona, ts)] = False
        self.vista_a_3h.add((zona, ts))
        self._publicar(f"🌦️ Pronóstico a 3 h: {prompts.nombre_visible(zona)} {mm:g} mm/h a las {_hhmm(ts)} "
                       "(no va a llegar)", telegram=False, tipo="evento")
        if not self.terminada:
            self._evaluar(f"pronóstico a 3 h en {prompts.nombre_visible(zona)}")

    def choque(self, zona: str, repartidores: float = 0.0, pedidos: float = 0.0) -> None:
        """Choque manual para la próxima hora solamente (en los datos, el desvío no persiste)."""
        if zona not in self.zonas or not -0.5 <= repartidores <= 0.3 or not -0.3 <= pedidos <= 0.5:
            raise ErrorDecision("Choque inválido: repartidores −50 % a +30 %, pedidos −30 % a +50 %.")
        self.choques[zona] = {"rt": float(repartidores), "pedidos": float(pedidos)}

    # ------------------------------------------------------------------ avanzar
    def _extra(self, zona: str, ts: pd.Timestamp, tarifa_base: float) -> tuple[float, int | None]:
        vigentes = [p for p in self.pagos if p["zona"] == zona and p["desde"] <= ts <= p["hasta"]]
        if not vigentes:
            return 0.0, None
        y = max(p["y"] for p in vigentes)
        return max(0.0, y - tarifa_base), y

    def avanzar(self, forzar: bool = False) -> bool:
        """Resuelve la hora siguiente. Con decisiones pendientes solo avanza si se fuerza (⏭)."""
        if self.terminada:
            return False
        pendientes = self.pendientes()
        if pendientes and not forzar:
            return False
        for d in pendientes:
            self._cerrar_decision(d, "sin_respuesta", "nadie")
        t1 = self.reloj + pd.Timedelta(hours=1)
        self._aprendido_ronda: list[str] = []
        lineas = []
        for zona in self.zonas:
            fila = self._resolver_zona(zona, t1)
            if fila["lluvia_mm"] >= 0.5 or fila["y"]:
                lineas.append(fila)
        if not self.tormentas:
            self._cerrar_evento_k()
        self.reloj = t1
        self.choques.clear()
        if lineas:
            self._publicar_resultados(lineas, t1)
        self._publicar_aprendizaje()
        if self.reloj >= self.fin:
            self.terminar()
        else:
            self._iniciar_ronda()
        return True

    def _resolver_zona(self, zona: str, ts: pd.Timestamp) -> dict:
        lluvia = self.lluvia_real(zona, ts)
        tormenta = self.tormentas.get(zona)
        if lluvia >= mundo_mod.UMBRAL_LLUVIA_MM and tormenta is None:
            self.contador_tormentas += 1
            tormenta = self.tormentas[zona] = {"id": self.contador_tormentas, "obs_zona": [], "obs_k": [], "escala": []}
        elif lluvia < mundo_mod.UMBRAL_LLUVIA_MM and tormenta is not None:
            self._cerrar_tormenta(zona)
            tormenta = None
        eps = mundo_mod.ruido_log(self.mundo, zona, ts, tormenta["id"] if tormenta else None)
        choque = self.choques.get(zona, {"rt": 0.0, "pedidos": 0.0})
        tarifa = float(self.refs.base_operativa.loc[(zona, int(ts.hour), _tipo_dia(ts)), "tarifa_base"])
        if lluvia >= mundo_mod.UMBRAL_LLUVIA_MM:
            for p in self.pagos:   # el evento sigue: el pago aprobado se renueva (la deduplicación no vuelve a avisar)
                if p["zona"] == zona and p["hasta"] == ts - pd.Timedelta(hours=1):
                    p["hasta"] = ts
        extra, y = self._extra(zona, ts, tarifa)
        con = mundo_mod.resultado_hora(self.mundo, self.refs, zona, ts, lluvia, extra, eps, choque["rt"], choque["pedidos"])
        sin = mundo_mod.resultado_hora(self.mundo, self.refs, zona, ts, lluvia, 0.0, eps, choque["rt"], choque["pedidos"])
        costo = round(extra * con["pedidos"], 1)

        if (zona, ts) in self.vista_a_3h and self.plan.get((zona, ts), 0) > 0:
            self.creencias.llegadas_3h[0 if self.llega[(zona, ts)] else 1] += 1
        if lluvia >= mundo_mod.UMBRAL_LLUVIA_MM:
            m = self.marcador
            m["horas_con_lluvia"] += 1
            m["saturadas_con"] += con["ratio"] > UMBRAL_SATURACION
            m["saturadas_sin"] += sin["ratio"] > UMBRAL_SATURACION
            m["evitadas"] += sin["ratio"] > UMBRAL_SATURACION >= con["ratio"]
            if tormenta is not None and not self.choques.get(zona):
                self._observar(tormenta, zona, con, extra)
        if extra > 0:
            self.marcador["mxn_gastados"] = round(self.marcador["mxn_gastados"] + costo, 1)
            self.marcador["falsas_alarmas_pagadas"] += sin["ratio"] < reglas.UMBRAL_RATIO_ALERTA
        fila = {"zona": zona, "hora": _hhmm(ts), "lluvia_mm": round(lluvia, 1), "ratio_con": con["ratio"],
                "ratio_sin": sin["ratio"], "pedidos": con["pedidos"], "rep_con": con["repartidores"],
                "rep_sin": sin["repartidores"], "y": y, "extra": round(extra, 1), "costo": costo}
        self.resultados.append(fila)
        return fila

    def _observar(self, tormenta: dict, zona: str, con: dict, extra: float) -> None:
        """Lo único que el sistema ve: los repartidores que se conectaron (nunca el contrafactual)."""
        nivel_obs = con["repartidores"] / con["repartidores_base"]
        ef = self.refs.efecto_bin.loc[con["rain_bin"]]
        factor_tramo = (1 + float(ef["d_repartidores"])) / (1 + self.refs.d_rt_media)
        if extra <= 0:
            tormenta["obs_zona"].append(math.log(nivel_obs / factor_tramo))
        else:
            nivel_sin_pago = (1 + self.creencias.d_zona(zona)) * factor_tramo
            tormenta["obs_k"].append((nivel_obs - nivel_sin_pago) / extra)
            tormenta["escala"].append(nivel_obs / extra)
            # el Δ zona estimado también es incierto: su error entra dividido por el extra
            tormenta.setdefault("var_extra", []).append((nivel_sin_pago / extra) ** 2 * self.creencias.zona[zona].var)

    def _cerrar_tormenta(self, zona: str) -> None:
        t = self.tormentas.pop(zona)
        antes_z = self.creencias.d_zona(zona)
        aprendizaje.actualizar_zona(self.creencias, zona, t["obs_zona"], self.mundo.sigma_tormenta, self.mundo.sigma_hora)
        self.evento_k["obs"] += t["obs_k"]
        self.evento_k["escala"] += t["escala"]
        self.evento_k["var_extra"] += t.get("var_extra", [])
        if t["obs_zona"]:
            self._aprendido_ronda.append(f"{prompts.nombre_visible(zona)}: flota con lluvia {antes_z:+.0%} → "
                                         f"{self.creencias.d_zona(zona):+.0%} ({len(t['obs_zona'])} h sin pago)")

    def _cerrar_evento_k(self) -> None:
        """La lluvia es de ciudad: todas las horas con pago de un mismo evento son un solo dato para k."""
        e = self.evento_k
        if e["obs"]:
            antes = self.creencias.k.media
            aprendizaje.actualizar_k(self.creencias, e["obs"], e["escala"], self.mundo.sigma_tormenta,
                                     self.mundo.sigma_hora, e["var_extra"])
            self._aprendido_ronda.append(f"respuesta al pago {antes * 100:.2f} → {self.creencias.k.media * 100:.2f} % por MXN "
                                         f"(un evento, {len(e['obs'])} horas-zona con pago)")
        self.evento_k = {"obs": [], "escala": [], "var_extra": []}

    def _publicar_aprendizaje(self) -> None:
        partes = getattr(self, "_aprendido_ronda", [])
        if partes:
            texto = "🧠 Tormentas cerradas, el sistema actualizó lo que cree:\n" + "\n".join(partes)
            self.aprendido.append(texto)
            self._publicar(texto, telegram=False, tipo="aprendizaje")
        self._aprendido_ronda = []

    def _publicar_resultados(self, lineas: list[dict], ts: pd.Timestamp) -> None:
        lineas = sorted(lineas, key=lambda f: -f["ratio_sin"])
        partes = []
        for f in lineas[:6]:
            nombre = prompts.nombre_visible(f["zona"])
            if f["costo"]:
                texto = (f"{nombre} · {f['pedidos']:.0f} pedidos · con el pago {f['rep_con']:.0f} repartidores "
                         f"(ratio {f['ratio_con']:.1f}) · sin actuar {f['rep_sin']:.0f} (ratio {f['ratio_sin']:.1f}) · "
                         f"costo {f['extra']:.0f} MXN × {f['pedidos']:.0f} pedidos")
            else:
                texto = (f"{nombre} · {f['pedidos']:.0f} pedidos · {f['rep_con']:.0f} repartidores (ratio "
                         f"{f['ratio_con']:.1f}) · sin pago extra ({f['lluvia_mm']:.1f} mm/h)")
            partes.append(texto)
        extra = f"\n… y {len(lineas) - 6} zonas más" if len(lineas) > 6 else ""
        self._publicar(f"📊 [SIMULACIÓN] Resultado {_hhmm(ts)}\n" + "\n".join(partes) + extra, tipo="resultado")

    # ------------------------------------------------------------------ fin
    def terminar(self) -> None:
        if self.terminada:
            return
        self._aprendido_ronda = []
        for zona in list(self.tormentas):
            self._cerrar_tormenta(zona)
        self._cerrar_evento_k()
        self._publicar_aprendizaje()
        for d in self.pendientes():
            self._cerrar_decision(d, "sin_respuesta", "nadie")
        self.terminada = True
        m = self.marcador
        llego, cayo = self.creencias.llegadas_3h
        zonas = {}
        for z in self.zonas:
            ini, fin = self.creencias_iniciales.zona[z], self.creencias.zona[z]
            zonas[z] = {"real": round(self.mundo.d_zona[z], 3), "inicial": round(self.creencias_iniciales.d_zona(z), 3),
                        "final": round(self.creencias.d_zona(z), 3), "tormentas": fin.tormentas,
                        "sd_inicial": round(math.sqrt(ini.var) * math.exp(ini.media), 3),
                        "sd_final": round(math.sqrt(fin.var) * math.exp(fin.media), 3)}
        self.revelacion = {
            "zonas": zonas,
            "k": {"real": round(self.mundo.k, 5), "inicial": round(self.creencias_iniciales.k.media, 5),
                  "final": round(self.creencias.k.media, 5), "tormentas": self.creencias.k.tormentas},
            "confiabilidad_3h": {"real": round(self.mundo.confiabilidad_3h, 2), "llego": llego, "se_cayo": cayo},
            "semilla": self.semilla,
        }
        aprendidas = [v for v in zonas.values() if v["tormentas"]]
        ejemplo = ""
        if aprendidas:
            cerca = sum(abs(v["final"] - v["real"]) < abs(v["inicial"] - v["real"]) for v in aprendidas)
            sd_ini = sum(v["sd_inicial"] for v in aprendidas) / len(aprendidas)
            sd_fin = sum(v["sd_final"] for v in aprendidas) / len(aprendidas)
            ejemplo = (f"\nAprendizaje: {len(aprendidas)} zonas vieron una tormenta sin pago; {cerca} se acercaron al valor del mundo "
                       f"y {len(aprendidas) - cerca} se alejaron (con una tormenta, su ruido pesa). La incertidumbre bajó de "
                       f"±{sd_ini:.1%} a ±{sd_fin:.1%} en promedio. El aprendizaje acumulado se ve en Ciudad B.")
        self._publicar(
            "🏁 [SIMULACIÓN] Fin · Marcador\n"
            f"Saturaciones evitadas: {m['evitadas']} (con decisiones {m['saturadas_con']} · sin actuar {m['saturadas_sin']})\n"
            f"Extra pagado: {m['mxn_gastados']:,.0f} MXN · aprobadas {m['aprobadas']} · no actuó {m['no_actuo']}\n"
            f"Horas pagadas que no lo necesitaban: {m['falsas_alarmas_pagadas']}\n"
            "(El mundo responde al pago con la fórmula del motor: el marcador muestra la lógica y el costo, "
            "no prueba que el pago funcione.)" + ejemplo,
            tipo="fin",
        )

    # ------------------------------------------------------------------ vista
    def estado_publico(self) -> dict:
        ultima = {}
        for f in self.resultados:
            ultima[f["zona"]] = f
        proximas = {z: [round(self.lluvia_anunciada(z, self.reloj + pd.Timedelta(hours=h)), 1) for h in (1, 2, 3)]
                    for z in self.zonas}
        historial: dict[str, list] = {z: [] for z in self.zonas}
        for f in self.resultados:
            historial[f["zona"]].append(f)
        base_ahora = {}
        for z in self.zonas:
            try:
                b = self.refs.base_operativa.loc[(z, int(self.reloj.hour), _tipo_dia(self.reloj))]
                base_ahora[z] = {"pedidos": round(float(b["pedidos_base"]), 1),
                                 "repartidores": round(float(b["repartidores_base"]), 1),
                                 "tarifa": round(float(b["tarifa_base"]))}
            except KeyError:
                base_ahora[z] = None
        return {
            "escenario": self.escenario,
            "titulo": ESCENARIOS_DEMO[self.escenario]["titulo"],
            "descripcion": ESCENARIOS_DEMO[self.escenario]["descripcion"],
            "reloj": self.reloj.strftime("%Y-%m-%d %H:%M"),
            "hora": _hhmm(self.reloj),
            "fin": _hhmm(self.fin),
            "ronda": self.ronda,
            "terminada": self.terminada,
            "semilla": self.semilla,
            "zonas": [{"zona": z, "nombre": prompts.nombre_visible(z),
                       "nivel": str(self.refs.sensibilidad.loc[z, "nivel_sensibilidad"]),
                       "responsable": self.asignaciones.get(z), "lluvia_proxima": proximas[z],
                       "ultimo": ultima.get(z)} for z in self.zonas],
            "decisiones": [{**{k: v for k, v in d.items() if k != "alertas"},
                            "resumen": {"earnings_actual_mxn": d["alertas"][0]["earnings_actual_mxn"],
                                        "earnings_recomendado_mxn": d["alertas"][0]["earnings_recomendado_mxn"]},
                            "alerta_por_zona": {a["zona"]: a for a in d["alertas"]}}
                           for d in self.decisiones[-30:]],
            "pendientes": len(self.pendientes()),
            "inicio": _hhmm(self.inicio),
            "historial": historial,
            "base_ahora": base_ahora,
            "resultados": self.resultados[-40:],
            "feed": self.feed[-60:],
            "marcador": self.marcador,
            "creencias": self.creencias.resumen(),
            "iniciales": self.creencias_iniciales.resumen(),
            "aprendido": self.aprendido[-10:],
            "participantes": self.participantes,
            "asignaciones": self.asignaciones,
            "revelacion": self.revelacion,
        }
