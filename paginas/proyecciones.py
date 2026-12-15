"""Pantalla de proyecciones (Jorge, 2026-11-14): ingreso estimado de un año
futuro por autoridad ambiental, mensual y anual.

Es una ESTIMACIÓN: no liquida, no guarda nada en la base y la TVB estimada no
entra a la serie real. Método en `motor/proyeccion.py` y `datos/proyeccion.py`.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal

import altair as alt
import pandas as pd
import streamlit as st

from paginas.comun import (ESTIMACION, autoridades_maestro, conexion, franja, insignia, ir_a, pesos, repo, tabla,
                           ver_tabla)
from datos import proyeccion as py
from motor.delimitacion import NumeroInvalido, numero_desde_texto, texto_colombiano
from motor.proyeccion import ESCENARIOS, VENTANA

NOMBRE_ESC = {"bajo": "Bajo", "medio": "Medio", "alto": "Alto"}
COLUMNAS_MES = [*(m.capitalize() for m in py.MESES), "Total año"]
RANGO = ("El rango anual suma los extremos de cada mes (todos los meses secos, o todos lluviosos, a la vez): "
         "es amplio, para dimensionar; no es una probabilidad.")
FIJA = {"Sigla": st.column_config.TextColumn(pinned=True, width="medium"),
        "Proyecto": st.column_config.TextColumn(pinned=True, width="medium")}

con = conexion()
hoy = date.today().year

# ---------------------------------------------------------------------------
# Franja: año, carácter (ESTIMACIÓN) y descarga
# ---------------------------------------------------------------------------

c_anio, c_est, c_bot = franja("Proyecciones", [1.25, 1.35, 2.9, 1.5])
anio = c_anio.selectbox("Año a proyectar", [hoy + 1, hoy + 2, hoy + 3], key="proy_anio",
                        label_visibility="collapsed", format_func=lambda a: f"Año {a}")
st.warning("No es una liquidación ni un valor a transferir, y no se guarda en la base.",
           title="ESTIMACIÓN con la generación histórica de XM y una TVB aproximada", icon=":material/trending_up:")

autoridades = autoridades_maestro(con)
serie = py.serie_tvb(con)
anios_xm = sorted({int(p[:4]) for p in repo.periodos_con_generacion(con)})
if not anios_xm:
    c_est.markdown(ESTIMACION)
    st.info("Aún no hay generación de XM cargada. Cargue en «Generación XM» los archivos de los años anteriores "
            "(idealmente, los últimos 5).", icon=":material/electric_bolt:")
    ir_a("Generación XM", "Cargar la generación de XM")
    st.stop()

# ---------------------------------------------------------------------------
# Supuestos: TVB y cómo se estima
# ---------------------------------------------------------------------------

real = serie.get(anio)
sugerencia = None if real is not None else py.tvb_sugerida(con, anio)
faltan = [a_ for a_ in range(anio - VENTANA, anio) if a_ not in anios_xm and a_ <= hoy]

with st.container(border=True):
    a, b = st.columns([1, 2], vertical_alignment="bottom")
    if real is not None:
        tvb, tvb_es_real = real, True
        a.text_input("TVB del año ($/kWh)", value=texto_colombiano(real, 5), disabled=True, key=f"proy_tvb_real_{anio}",
                     help="Ya está publicada por la CREG y registrada en Parámetros: se usa la real.")
    else:
        texto = a.text_input(
            "TVB estimada del año ($/kWh)", key=f"proy_tvb_{anio}",
            value=texto_colombiano(sugerencia.valor, 5) if sugerencia else "",
            placeholder="p. ej. 205,00000",
            help="La aplicación la sugiere; puede cambiarla (por ejemplo, con el IPP esperado). No se guarda como TVB real.",
        )
        tvb_es_real = False
        try:
            tvb = numero_desde_texto(texto)
        except NumeroInvalido as e:
            tvb = None
            a.error(str(e), icon=":material/error:")

    with b:
        if real is not None:
            st.caption(f"TVB {anio} publicada por la CREG (Parámetros).")
        elif sugerencia is None:
            st.caption("No hay serie de TVB suficiente en Parámetros para sugerir un valor: digítela.")
        elif tvb is not None and tvb != sugerencia.valor:
            st.caption(f":orange[:material/edit: Usa {texto_colombiano(tvb, 5)} $/kWh, digitada por usted; "
                       f"la sugerida es {texto_colombiano(sugerencia.valor, 5)}.]")
        else:
            st.caption(f"Sugerida: TVB de {sugerencia.base_anio} × (1 + {py.porcentaje(sugerencia.variacion_promedio)})"
                       + (f" elevado a {sugerencia.anios_de_distancia}" if sugerencia.anios_de_distancia > 1 else "")
                       + ".")
        if faltan:
            st.caption(f":orange[:material/warning: Falta{'n' if len(faltan) > 1 else ''} en «Generación XM» "
                       f"{'los años' if len(faltan) > 1 else 'el año'} {', '.join(map(str, faltan))}: "
                       f"donde falten, se promedian menos de {VENTANA} años.]")

    with st.expander("Cómo se estima", icon=":material/help:"):
        if sugerencia is not None:
            cambios = " · ".join(f"{a_}: {py.porcentaje(v)}" for a_, v in sugerencia.variaciones)
            st.markdown(
                f"- **TVB sugerida: {texto_colombiano(sugerencia.valor, 5)} $/kWh** = TVB de {sugerencia.base_anio} "
                f"({texto_colombiano(sugerencia.base_valor, 5)}) × (1 + {py.porcentaje(sugerencia.variacion_promedio)})"
                + (f" elevado a {sugerencia.anios_de_distancia}" if sugerencia.anios_de_distancia > 1 else "")
                + f". La variación es el promedio de los últimos {len(sugerencia.variaciones)} cambios anuales "
                f"({cambios}).")
        st.markdown(
            f"- **Generación:** para cada central y cada mes, el promedio del mismo mes en los últimos {VENTANA} años "
            f"con dato (escenario medio), el menor (bajo) y el mayor (alto). Un mes sin dato no cuenta como cero. "
            f"Años de XM cargados: {', '.join(map(str, anios_xm))}.\n"
            f"- **Reparto:** solo delimitaciones vigentes. El 3 % completo se distribuye entre las CAR y Parques "
            f"Nacionales.\n"
            f"- **Rango:** {RANGO}")

if tvb is None or tvb <= 0:
    c_est.markdown(ESTIMACION)
    st.info("Escriba la TVB estimada del año para calcular la proyección.", icon=":material/edit:")
    st.stop()

p = py.proyectar_anio(con, anio, tvb, tvb_es_real)
parciales = [c for c in p.proyectadas if c.meses_proyectados < 12]
n_sin = len(p.sin_proyeccion) + len(parciales)

estado = [ESTIMACION,
          insignia("gray", "verified", "TVB real") if tvb_es_real else insignia("orange", "edit", "TVB estimada"),
          insignia("gray", "electric_bolt", f"Centrales: {len(p.proyectadas)} de {len(p.centrales)}")]
if faltan:
    estado.append(insignia("orange", "warning", f"Faltan años de XM: {len(faltan)}"))
c_est.markdown(" ".join(estado))
if p.proyectadas:
    c_bot.download_button(
        "XLSX (ESTIMACIÓN)", data=lambda: py.xlsx_proyeccion(p, autoridades, sugerencia),
        file_name=f"Proyeccion_TSE_{anio}_ESTIMACION.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
        icon=":material/table_view:", on_click="ignore", key=f"proy_xlsx_{anio}",
        help="Descarga la proyección completa. Cada hoja va rotulada «ESTIMACIÓN».",
    )

# ---------------------------------------------------------------------------
# Resumen
# ---------------------------------------------------------------------------

if not p.proyectadas:
    motivos = {}
    for c in p.sin_proyeccion:
        motivos[py.MOTIVOS[c.estado]] = motivos.get(py.MOTIVOS[c.estado], 0) + 1
    st.error("Ninguna central se puede proyectar: " + "; ".join(f"{n} — {m.lower()}" for m, n in motivos.items())
             + ". La proyección usa solo delimitaciones vigentes: confírmelas en «Delimitaciones».",
             title="Sin proyección", icon=":material/error:")
    ir_a("Delimitaciones", "Ir a Delimitaciones")
else:
    a, b, c = st.columns(3)
    a.metric(f"Estimación {anio} · escenario medio", pesos(p.anual("medio")),
             help="Lo que recibirían en total las CAR y Parques Nacionales en el año, con la generación media.")
    b.metric("Escenario bajo", pesos(p.anual("bajo")), help=RANGO)
    c.metric("Escenario alto", pesos(p.anual("alto")), help=RANGO)

VISTAS = {"Anual por autoridad": None, "Mensual por autoridad": None, "Detalle de una autoridad": None,
          "Por central": len(p.proyectadas), "Generación base": None, "Sin proyección": n_sin}
vista = st.segmented_control(
    "Ver", list(VISTAS), default="Anual por autoridad", required=True, key="proy_vista", label_visibility="collapsed",
    format_func=lambda v: v if VISTAS[v] is None else f"{v} ({VISTAS[v]})",
)
por = p.por_autoridad()


def _nombre(sigla: str) -> str:
    return (autoridades.get(sigla) or {}).get("nombre") or sigla


def _grafica(anio: int) -> None:
    """Total mensual por escenario. Las cifras de la gráfica son de coma flotante
    solo para dibujar: la tabla y el detalle (al pasar el cursor) son exactos."""
    datos = pd.DataFrame([{
        "Mes": py.MESES[i][:3], "Escenario": NOMBRE_ESC[e], "Millones": float(v) / 1e6, "Monto": pesos(v),
    } for e in ESCENARIOS for i, v in enumerate(p.mensual(e))])
    escenarios = [NOMBRE_ESC[e] for e in ("bajo", "medio", "alto")]
    # El medio, sólido y en el color de acento; los extremos, punteados: se distinguen sin depender del color.
    leyenda = alt.Legend(orient="top", title=None, symbolType="stroke", symbolStrokeWidth=2.5, symbolSize=320)
    grafica = alt.Chart(datos).mark_line(point=True, strokeWidth=2).encode(
        x=alt.X("Mes:N", sort=[m[:3] for m in py.MESES], title=None, axis=alt.Axis(labelAngle=0)),
        y=alt.Y("Millones:Q", title="Millones de $",
                axis=alt.Axis(labelExpr="replace(format(datum.value, ',.0f'), ',', '.')")),
        color=alt.Color("Escenario:N", scale=alt.Scale(domain=escenarios, range=["#8a94a3", "#3f74c0", "#8a94a3"]),
                        legend=leyenda),
        strokeDash=alt.StrokeDash("Escenario:N", scale=alt.Scale(domain=escenarios, range=[[2, 3], [1, 0], [7, 3]]),
                                  legend=leyenda),
        tooltip=["Escenario", "Mes", alt.Tooltip("Monto", title="A transferir")],
    ).properties(height=260)
    st.altair_chart(grafica, width="stretch")


if vista == "Anual por autoridad" and p.proyectadas:
    _grafica(anio)
    ver_tabla(tabla([{
        "Sigla": s, "Autoridad ambiental": _nombre(s),
        **{NOMBRE_ESC[e]: sum(v[e], Decimal(0)) for e in ESCENARIOS},
    } for s, v in por.items()], dinero=list(NOMBRE_ESC.values())), column_config=FIJA,
        alt=f"Ingreso anual estimado por autoridad en {anio}")

elif vista == "Mensual por autoridad" and p.proyectadas:
    esc = st.segmented_control("Escenario", list(ESCENARIOS), default="medio", required=True,
                               format_func=NOMBRE_ESC.get, key="proy_esc")
    filas = [{"Sigla": s, **{py.MESES[i].capitalize(): m for i, m in enumerate(v[esc])},
              "Total año": sum(v[esc], Decimal(0))} for s, v in por.items()]
    filas.append({"Sigla": "Total a transferir", **{py.MESES[i].capitalize(): m for i, m in enumerate(p.mensual(esc))},
                  "Total año": p.anual(esc)})
    ver_tabla(tabla(filas, dinero=COLUMNAS_MES), column_config=FIJA,
              alt=f"Ingreso mensual estimado por autoridad en {anio}, escenario {esc}")

elif vista == "Detalle de una autoridad" and p.proyectadas:
    detalle = p.por_autoridad_y_central()
    sigla = st.selectbox("Autoridad ambiental", list(detalle), key="proy_autoridad",
                         format_func=lambda s: f"{s} — {_nombre(s)}")
    aportes = detalle[sigla]
    a, b, c = st.columns(3)
    for col, e in zip((a, b, c), ("medio", "bajo", "alto")):
        col.metric(f"Recibiría en {anio} ({NOMBRE_ESC[e].lower()})", pesos(sum(por[sigla][e], Decimal(0))))
    st.markdown(f"**De qué proyectos sale** ({len(aportes)})",
                help="La participación es la de la delimitación vigente; si cambia durante el año, aparecen las dos.")
    ver_tabla(tabla([{
        "Proyecto": x.central.nombre, "Central XM": x.central.codigo, "Participación en el 3 %": x.participacion,
        "Meses": f"{len(x.meses)} de 12", **{NOMBRE_ESC[e]: x.anual(e) for e in ESCENARIOS},
    } for x in aportes], dinero=list(NOMBRE_ESC.values())), column_config=FIJA,
        alt=f"Ingreso anual estimado de {sigla} en {anio}, por proyecto")
    esc = st.segmented_control("Escenario del detalle mensual", list(ESCENARIOS), default="medio", required=True,
                               format_func=NOMBRE_ESC.get, key="proy_esc_autoridad")
    filas = [{"Proyecto": x.central.nombre, **{py.MESES[i].capitalize(): m for i, m in enumerate(x.montos[esc])},
              "Total año": x.anual(esc)} for x in aportes]
    if len(aportes) > 1:
        filas.append({"Proyecto": "Total", **{py.MESES[i].capitalize(): m for i, m in enumerate(por[sigla][esc])},
                      "Total año": sum(por[sigla][esc], Decimal(0))})
    ver_tabla(tabla(filas, dinero=COLUMNAS_MES), column_config=FIJA,
              alt=f"Ingreso mensual estimado de {sigla} en {anio} por proyecto, escenario {esc}")

elif vista == "Por central" and p.proyectadas:
    ver_tabla(tabla([{
        "Proyecto": c.nombre, "Central XM": c.codigo, "Meses proyectados": f"{c.meses_proyectados} de 12",
        "Generación media (kWh)": c.generacion_anual("medio"),
        "Bolsa 3 % baja": c.anual("bajo"), "Bolsa 3 % media": c.anual("medio"),
        "Bolsa 3 % alta": c.anual("alto"),
    } for c in p.proyectadas], energia=("Generación media (kWh)",),
        dinero=("Bolsa 3 % baja", "Bolsa 3 % media", "Bolsa 3 % alta")), alto=520, column_config=FIJA,
        alt=f"Generación y bolsa anual estimadas por central en {anio}")

elif vista == "Generación base" and p.proyectadas:
    nombres = {c.codigo: c for c in p.proyectadas}
    codigo = st.selectbox("Central", list(nombres), format_func=lambda k: f"{nombres[k].nombre} ({k})", key="proy_central")
    c = nombres[codigo]
    st.caption(f"Umbral: {c.sujecion.agente}, {texto_colombiano(c.sujecion.capacidad_total_kw, 0)} kW "
               f"({c.sujecion.anio_capacidad}).",
               help="Un mes sin dato en un año no cuenta como cero: no entra al promedio.")
    ver_tabla(tabla([{
        "Mes": f"{py.MESES[m.mes - 1].capitalize()} {anio}",
        "Años usados": ", ".join(map(str, m.generacion.anios)) or "—",
        "Baja (kWh)": m.generacion.bajo, "Media (kWh)": m.generacion.medio, "Alta (kWh)": m.generacion.alto,
        "Bolsa 3 % media": m.calculo["medio"].bolsa_car_pnn if m.proyectado else None,
        "Delimitación": m.radicados or m.nota,
    } for m in c.meses], energia=("Baja (kWh)", "Media (kWh)", "Alta (kWh)"), dinero=("Bolsa 3 % media",)),
        alt=f"Generación mensual estimada de la central {codigo} en {anio}")

elif vista == "Sin proyección" or not p.proyectadas:
    if not n_sin:
        st.success("Todas las centrales tienen proyección en los 12 meses.", icon=":material/check_circle:")
    filas = [{"Proyecto": c.nombre, "Central XM": c.codigo or "—", "Motivo": py.MOTIVOS[c.estado], "Detalle": c.detalle}
             for c in p.sin_proyeccion]
    filas += [{"Proyecto": c.nombre, "Central XM": c.codigo, "Motivo": f"Solo {c.meses_proyectados} de 12 meses",
               "Detalle": "; ".join(sorted({m.nota for m in c.meses if m.nota}))} for c in parciales]
    if filas:
        ver_tabla(pd.DataFrame(filas), column_config=FIJA,
                  alt="Proyectos sin proyección o con proyección parcial, y por qué")
