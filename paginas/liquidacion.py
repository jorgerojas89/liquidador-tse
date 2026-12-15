"""Pantalla 3 — Liquidación del mes («mesa de trabajo por central», 2026-12-15).

Arriba, una franja con el estado del mes (periodo, oficial o preliminar, lo que
falta) y el botón Guardar. Lo que bloquea va a la vista debajo de la franja.
Luego las cifras del mes y tres vistas: Centrales (lista a la izquierda, la
central elegida a la derecha con la cadena generación × TVB = ventas × 3 % =
bolsa y su reparto), Total por autoridad y No liquidados.

El cálculo se hace en memoria cada vez que se abre la pantalla y no escribe
nada. «Guardar» crea una versión nueva de cada central cuyo cálculo cambió;
nunca pisa la anterior (regla 7).
"""
from __future__ import annotations

import sqlite3
from decimal import Decimal

import pandas as pd
import streamlit as st

from paginas.comun import (autoridades_maestro, conexion, criterio_aplicado, ir_a, kwh, mes_largo, pesos,
                           repo, tabla)
from datos import liquidar_mes as lm
from motor.delimitacion import NO_ATRIBUIBLE, TEXTO_NO_ATRIBUIBLE, TIPOS_AREA, texto_colombiano
from motor.liquidacion import CITA_BOLSA, CITA_UMBRAL, CITA_VENTAS

con = conexion()
periodos = repo.periodos_con_generacion(con)
if not periodos:
    st.title("Liquidación")
    st.info("Aún no hay generación de XM cargada.", icon=":material/electric_bolt:")
    ir_a("Generación XM", "Cargar la generación de XM")
    st.stop()

autoridades = autoridades_maestro(con)
COL_IGAC, COL_APLICADO = "% con todas las áreas (IGAC)", "% aplicado"


def _autoridad(sigla: str) -> str:
    if sigla == NO_ATRIBUIBLE:
        return TEXTO_NO_ATRIBUIBLE
    return (autoridades.get(sigla) or {}).get("nombre") or sigla


def _estado(x) -> str:
    """Estado de una central en la lista: texto, nunca solo color. La versión de
    XM solo se nombra cuando no es la firme."""
    if x.sin_generacion:
        texto = lm.SIN_GENERACION
    else:
        texto = (f"Parcial: días {x.dias}" if x.parcial else "Mes completo") + (" *" if x.dias_ausentes else "")
    return texto if x.caracter == "oficial" else f"{texto} · PRELIMINAR ({x.generacion['version_xm']})"


def _prioridad(x) -> tuple:
    """Primero lo que conviene revisar: sin generación, parcial, días ausentes."""
    return (not x.sin_generacion, not x.parcial, not x.dias_ausentes, x.nombre.casefold())


# ---------------------------------------------------------------------------
# Franja de estado: qué mes, de qué carácter, qué falta y Guardar
# ---------------------------------------------------------------------------

with st.container(border=True):
    c_tit, c_per, c_est, c_bot = st.columns([1.25, 1.35, 2.9, 1.5], vertical_alignment="center")
    c_tit.markdown("## Liquidación")
    periodo = c_per.selectbox("Periodo", periodos, key="liq_periodo", label_visibility="collapsed",
                              format_func=lambda p: mes_largo(p).capitalize())
    mes = lm.calcular_mes(con, periodo)
    pendientes = lm.pendientes_de_guardar(con, mes)
    guardadas = lm.liquidaciones_guardadas(con, periodo)
    huerfanas = lm.guardadas_que_ya_no_liquidan(con, mes)
    parciales = [x for x in mes.liquidadas if x.parcial]
    sin_gen = [x for x in mes.liquidadas if x.sin_generacion]

    estado = []
    if mes.tvb is None:
        estado.append(":red-badge[:material/block: Falta la TVB]")
    if mes.caracter == "oficial":
        estado.append(":green-badge[:material/verified: OFICIAL (TXF)]")
    elif mes.caracter == "preliminar":
        estado.append(":orange-badge[:material/hourglass_top: PRELIMINAR]")
    if sin_gen:
        estado.append(f":orange-badge[:material/power_off: {lm.SIN_GENERACION}: {len(sin_gen)}]")
    if parciales:
        estado.append(f":blue-badge[:material/date_range: Mes parcial: {len(parciales)}]")
    if mes.no_liquidadas:
        estado.append(f":gray-badge[:material/block: No liquidados: {len(mes.no_liquidadas)}]")
    c_est.markdown(" ".join(estado))

    guardar = False
    if not mes.liquidadas:
        c_bot.button("Nada que guardar", icon=":material/save:", width="stretch", disabled=True, key="liq_nada")
    elif not pendientes:
        with c_bot:
            ir_a("Exportar", "Guardada · Exportar")
    else:
        etiqueta = "preliminar" if mes.caracter == "preliminar" else "oficial"
        guardar = c_bot.button(f"Guardar {etiqueta} ({len(pendientes)})", type="primary", icon=":material/save:",
                               width="stretch", key="liq_guardar",
                               help=f"Guarda {mes_largo(periodo)}: crea una versión nueva de cada central cuyo "
                                    "cálculo cambió. Las versiones anteriores se conservan.")

# Una línea con lo guardado y lo pendiente, debajo de la franja.
linea = []
if guardadas:
    ultima = max(g["creada_en"] for g in guardadas)
    linea.append(f"Guardadas {len(guardadas)} centrales el {ultima[:10]} a las {ultima[11:16]} "
                 f"(versión más alta: {max(g['version_numero'] for g in guardadas)})")
if pendientes:
    nuevas = [c for c in pendientes if not any(g["proyecto_id"] == c.proyecto_id for g in guardadas)]
    cambiadas = [c for c in pendientes if c not in nuevas]
    if nuevas:
        linea.append(f"{len(nuevas)} sin guardar")
    if cambiadas:
        linea.append(f"{len(cambiadas)} con un cálculo distinto del guardado: "
                     + ", ".join(c.nombre for c in cambiadas[:5]) + ("…" if len(cambiadas) > 5 else ""))
if linea:
    st.caption(":material/save: " + " · ".join(linea))

if guardar:
    try:
        r = lm.guardar_mes(con, mes)   # una sola transacción: o todas o ninguna
    except repo.ErrorRepositorio as e:
        st.error(str(e), title="No se pudo guardar", icon=":material/error:")
    except sqlite3.Error as e:         # p. ej., base bloqueada por la sincronización de OneDrive
        st.error(f"No se guardó nada. Vuelva a intentarlo; si se repite, revise que la base no esté abierta en "
                 f"otro programa. Detalle técnico: {e}", title="No se pudo guardar", icon=":material/error:")
    else:
        st.toast(f"{len(r['guardadas'])} liquidaciones guardadas.")
        st.rerun()

# ---------------------------------------------------------------------------
# Lo que bloquea o cambia el carácter del mes: siempre a la vista
# ---------------------------------------------------------------------------

if mes.tvb is None:
    st.error(f"No hay TVB de {periodo[:4]}: no se liquida ninguna central. No se usa la de otro año.",
             title="Falta la TVB del año", icon=":material/block:")
    ir_a("Parámetros", f"Registrar la TVB de {periodo[:4]}")
if mes.caracter == "preliminar":
    n = sum(c.caracter == "preliminar" for c in mes.liquidadas)
    st.warning(f"PRELIMINAR: {n} de {len(mes.liquidadas)} centrales usan una versión de XM que no es la firme "
               "(TXF). Las cifras son de referencia; no es la liquidación oficial.", icon=":material/hourglass_top:")
if huerfanas:
    st.warning("Tienen una liquidación guardada, pero con los datos de hoy ya no se liquidan: "
               + ", ".join(sorted(h["proyecto"] for h in huerfanas))
               + ". La versión guardada se conserva; vea el motivo en «No liquidados».",
               title="Guardadas que ya no aplican", icon=":material/warning:")

# ---------------------------------------------------------------------------
# Cifras del mes
# ---------------------------------------------------------------------------

a, b, c = st.columns(3)
a.metric("A transferir a CAR y Parques", pesos(mes.total("a_transferir")) if mes.liquidadas else "—",
         help="Suma de los montos de todas las autoridades. Puede diferir de la bolsa en la 5.ª cifra decimal "
              "por redondeo; esa diferencia no se le asigna a nadie.")
b.metric("Bolsa del 3 %", pesos(mes.total("bolsa_car_pnn")) if mes.liquidadas else "—",
         help="3 % de las ventas brutas (generación de XM × TVB de la CREG).")
c.metric("Centrales liquidadas", f"{len(mes.liquidadas)} de {len(mes.centrales)}",
         help="Se liquida una vez por central de XM. GUATRON y PAJARITO agrupan varios proyectos del IGAC. "
              "Sin delimitación vigente, sin mes completo de XM o sin TVB, la central no se liquida.")

VISTAS = {"Centrales": len(mes.liquidadas), "Total por autoridad": None, "No liquidados": len(mes.no_liquidadas)}
if st.session_state.get("liq_vista") not in VISTAS:
    st.session_state.pop("liq_vista", None)   # una vista de la versión anterior de la pantalla
vista = st.segmented_control(
    "Ver", list(VISTAS), default="Centrales", required=True, key="liq_vista", label_visibility="collapsed",
    format_func=lambda v: v if VISTAS[v] is None else f"{v} ({VISTAS[v]})",
)

# ---------------------------------------------------------------------------
# Centrales: lista a la izquierda, la elegida a la derecha
# ---------------------------------------------------------------------------

if vista == "Centrales":
    if not mes.liquidadas:
        st.info(f"Ninguna central se liquida en {mes_largo(periodo)}. Vea el motivo en «No liquidados».",
                icon=":material/block:")
        st.stop()

    centrales = sorted(mes.liquidadas, key=_prioridad)
    lista, detalle = st.columns([1, 1], gap="large")
    with lista:
        sel = st.dataframe(
            tabla([{"Proyecto": x.nombre, "Estado": _estado(x), "Bolsa del 3 %": x.calculo.bolsa_car_pnn}
                   for x in centrales], dinero=("Bolsa del 3 %",)),
            hide_index=True, width="stretch", height=min(35 * (len(centrales) + 1) + 3, 640),
            on_select="rerun", selection_mode="single-row", key=f"liq_lista_{periodo}",
            alt="Centrales liquidadas en el mes; elija una para ver su cálculo")
        st.caption("Primero las que conviene revisar. Elija una para ver su cálculo."
                   + (" * = XM no trae todos los días; los que faltan se toman como sin generación."
                      if any(x.dias_ausentes for x in centrales) else ""))

    por_codigo = {x.codigo: x for x in centrales}
    if sel.selection.rows:
        st.session_state["liq_central"] = centrales[sel.selection.rows[0]].codigo
    x = por_codigo.get(st.session_state.get("liq_central")) or centrales[0]
    k, g, s = x.calculo, x.generacion, x.sujecion

    with detalle:
        st.markdown(f"### {x.nombre} · {x.codigo}")
        insignias = [":green-badge[:material/verified: Oficial]" if x.caracter == "oficial"
                     else f":orange-badge[:material/hourglass_top: PRELIMINAR ({g['version_xm']})]"]
        if x.sin_generacion:
            insignias.append(f":orange-badge[:material/power_off: {lm.SIN_GENERACION}]")
        insignias.append(f":blue-badge[:material/date_range: Días {x.dias}]" if x.parcial
                         else ":gray-badge[Mes completo]")
        if len(x.proyectos) > 1:
            insignias.append(f":gray-badge[Central compartida: {len(x.proyectos)} proyectos]")
        insignias.append(f":gray-badge[Delimitación {x.radicados}]")
        st.markdown(" ".join(insignias))
        if x.alertas:
            with st.expander(f"Notas de esta central ({len(x.alertas)})", icon=":material/info:"):
                st.markdown("\n".join(f"- {a}" for a in x.alertas))

        # La cadena del cálculo, con la cita de cada paso en la ayuda (?).
        dias = "total mensual" if g["dias_archivo"] is None else f"{g['dias_reportados']} de {g['dias_archivo']} días"
        with st.container(border=True):
            c1, c2 = st.columns(2)
            c3, c4 = st.columns(2)
            c1.metric("1 · Generación (kWh)" + (f", días {x.dias}" if x.parcial else ""),
                      lm.SIN_GENERACION + " (0,00)" if x.sin_generacion else kwh(k.generacion_kwh),
                      help=f"XM, versión {g['version_xm']} ({dias}). Archivo «{g['archivo_nombre']}».")
            c2.metric("2 · × TVB ($/kWh)", texto_colombiano(k.tvb_pesos_kwh, 5),
                      help=f"CREG, año {mes.tvb['anio']}. Fuente: {mes.tvb['fuente']}.")
            c3.metric("3 · = Ventas brutas", pesos(k.ventas_brutas), help=CITA_VENTAS)
            c4.metric("4 · × 3 % = Bolsa", pesos(k.bolsa_car_pnn), help=CITA_BOLSA)

        st.markdown("**5 · Reparto de la bolsa** (bolsa × participación de cada autoridad)")
        filas = []
        for f in k.filas:
            if f.razon == 0 and f.participa and not f.porcentaje_igac:
                continue   # autoridad sin área en esta delimitación
            filas.append({
                "Autoridad": f.autoridad if f.participa
                else f"No atribuible ({TIPOS_AREA[f.tipo_area].lower()}): no participa",
                COL_APLICADO: f.porcentaje, "Monto": f.monto})
        st.dataframe(tabla(filas, porcentajes=(COL_APLICADO,), dinero=("Monto",)), hide_index=True,
                     width="stretch", height="content",
                     column_config={"Monto": st.column_config.Column(width="medium")},
                     alt="Participación y monto de cada autoridad en la central")
        st.caption(f"Σ montos = {pesos(k.a_transferir)} · bolsa = {pesos(k.bolsa_car_pnn)}"
                   + (f" · diferencia de {pesos(k.diferencia)} por redondeo de la última cifra; no se asigna a nadie."
                      if k.diferencia else " · todo se transfiere a CAR y Parques."))

        with st.expander("Hectáreas y % del IGAC", icon=":material/straighten:"):
            s1_t = sum((f.s1_ha or 0 for f in k.filas if f.participa), Decimal(0))
            s2_t = sum((f.s2_ha or 0 for f in k.filas if f.participa), Decimal(0))
            ha = []
            for f in k.filas:
                fila = {"Autoridad": f.autoridad, "Nombre": _autoridad(f.autoridad)}
                if k.formula:
                    fila["S1ᵢ (ha)"] = f.s1_ha
                    if k.formula == 2:
                        fila["S2ᵢ (ha)"] = f.s2_ha
                fila[COL_IGAC], fila[COL_APLICADO] = f.porcentaje_igac, f.porcentaje
                ha.append(fila)
            st.dataframe(tabla(ha, hectareas=("S1ᵢ (ha)", "S2ᵢ (ha)"), porcentajes=(COL_IGAC, COL_APLICADO)),
                         hide_index=True, width="stretch", height="content")
            notas = [k.texto_formula()]
            if k.formula:
                notas.append(f"Suma de CAR y Parques: S1_T = {texto_colombiano(s1_t, 5)} ha"
                             + (f" · S2_T = {texto_colombiano(s2_t, 5)} ha" if k.formula == 2 else ""))
            notas.append("Se liquida con la relación exacta de hectáreas; los % son de referencia y la columna "
                         "del IGAC es informativa.")
            st.caption(" · ".join(notas))

        with st.expander("Normas y fuentes de cada paso", icon=":material/gavel:"):
            st.markdown(
                f"- **1 · Generación:** XM, versión {g['version_xm']} ({dias}). Archivo «{g['archivo_nombre']}», "
                f"SHA-256 `{g['archivo_sha256']}`.\n"
                f"- **2 · TVB:** CREG, año {mes.tvb['anio']}. Fuente: {mes.tvb['fuente']}.\n"
                f"- **3 · Ventas brutas:** {CITA_VENTAS}\n"
                f"- **4 · Bolsa:** {CITA_BOLSA}\n"
                f"- **5 · Reparto:** delimitación {x.radicados}. {k.texto_formula()}\n"
                f"- **Umbral del art. 45:** {s.agente}, {texto_colombiano(s.capacidad_total_kw, 0)} kW "
                f"(capacidad de {s.anio_capacidad}): empresa sujeta. {CITA_UMBRAL}")
        if any(not f.participa for f in k.filas):
            criterio_aplicado()

# ---------------------------------------------------------------------------
# Total por autoridad
# ---------------------------------------------------------------------------

elif vista == "Total por autoridad":
    por = mes.por_autoridad()
    if not por:
        st.info(f"Nada que transferir en {mes_largo(periodo)}. Vea el motivo en «No liquidados».",
                icon=":material/block:")
    else:
        st.dataframe(tabla([{
            "Sigla": s, "Autoridad ambiental": _autoridad(s),
            "Centrales": sum(any(f.autoridad == s and f.razon > 0 for f in x.calculo.filas) for x in mes.liquidadas),
            "Monto": m,
        } for s, m in sorted(por.items(), key=lambda kv: (-kv[1], kv[0].casefold()))], dinero=("Monto",)),
            hide_index=True, width="stretch", height="content",
            column_config={"Monto": st.column_config.Column(width="medium")},
            alt="Monto total por autoridad ambiental, de mayor a menor")
        st.caption("De mayor a menor monto. Haga clic en un encabezado para ordenar de otra forma.")

# ---------------------------------------------------------------------------
# No liquidados
# ---------------------------------------------------------------------------

elif vista == "No liquidados":
    if not mes.no_liquidadas:
        st.success("Todas las centrales se liquidaron en este mes.", icon=":material/check_circle:")
    else:
        st.caption("Quedan listadas y sin monto: la aplicación no estima ni reparte por partes iguales.")
        st.dataframe(pd.DataFrame([{
            "Proyecto": x.nombre, "Central XM": x.codigo or "—", "Motivo": x.motivo, "Detalle": x.detalle,
        } for x in mes.no_liquidadas]), hide_index=True, width="stretch", height="content",
            alt="Proyectos que no se liquidan en el mes y por qué")
