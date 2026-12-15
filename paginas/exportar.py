"""Pantalla 4 — Exportar.

XLSX con las variables intermedias y PDF resumen por autoridad (CLAUDE.md,
«Pantallas», 4). Se exporta lo GUARDADO en la pantalla Liquidación: la última
versión de cada central, que es la que tiene trazabilidad en la base.

Misma estructura que Liquidación (2026-12-15): franja de estado, lo que
bloquea a la vista, cifras, archivos y tres vistas.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from paginas.comun import (OFICIAL, PRELIMINAR, autoridades_maestro, conexion, criterio_aplicado, franja,
                           insignia_sin_generacion, ir_a, mes_largo, pesos, repo, tabla, ver_tabla)
from datos import exportar as ex
from datos import liquidar_mes as lm

con = conexion()
periodos = repo.periodos_liquidados(con)
if not periodos:
    st.title("Exportar")
    st.info("Aún no hay liquidaciones guardadas. Calcule y guarde el mes en «Liquidación».",
            icon=":material/calculate:")
    ir_a("Liquidación", "Ir a liquidar el mes")
    st.stop()

autoridades = autoridades_maestro(con)

# ---------------------------------------------------------------------------
# Franja de estado
# ---------------------------------------------------------------------------

c_per, c_est = franja("Exportar", [1.25, 1.35, 4.4])
periodo = c_per.selectbox("Periodo", periodos, key="exp_periodo", label_visibility="collapsed",
                          format_func=lambda p: mes_largo(p).capitalize())
guardadas = lm.liquidaciones_guardadas(con, periodo)
mes = lm.calcular_mes(con, periodo)
# Todo sale de lo guardado: «No liquidados» son las centrales sin liquidación
# guardada, y lo que difiera del cálculo de hoy va como aviso dentro del archivo.
no_liquidadas = lm.no_liquidadas_de_lo_guardado(mes, guardadas)
avisos = lm.avisos_de_lo_guardado(con, mes, guardadas)
caracter = ex.caracter_del_mes(guardadas)
t = ex.totales(guardadas)
sin_gen = [l for l in guardadas if ex.sin_generacion(l)]

estado = [PRELIMINAR if caracter == "preliminar" else OFICIAL,
          f":gray-badge[:material/save: {len(guardadas)} centrales guardadas]"]
if sin_gen:
    estado.append(insignia_sin_generacion(len(sin_gen)))
if avisos:
    estado.append(f":orange-badge[:material/warning: Difiere del cálculo actual: {len(avisos)}]")
if no_liquidadas:
    estado.append(f":gray-badge[:material/block: Sin liquidación guardada: {len(no_liquidadas)}]")
c_est.markdown(" ".join(estado))
st.caption("Se exporta lo guardado en «Liquidación»: la última versión de cada central.")

# ---------------------------------------------------------------------------
# Lo que bloquea o cambia el carácter de los archivos: a la vista
# ---------------------------------------------------------------------------

if viejas := lm.con_criterio_anterior(guardadas):
    st.error(f"{', '.join(viejas)}: lo guardado es anterior al criterio vigente y no distribuye el 3 % completo. "
             "Vuelva a guardar el mes en «Liquidación» para poder exportarlo: queda una versión nueva y la anterior "
             "se conserva en la base.", title="Guardado con el criterio anterior", icon=":material/error:")
    ir_a("Liquidación", "Volver a guardar en Liquidación")
    st.stop()

if caracter == "preliminar":
    st.warning("PRELIMINAR: al menos una central usa una versión de XM que no es la firme (TXF). Los archivos salen "
               "rotulados como preliminares.", icon=":material/hourglass_top:")
if avisos:
    st.warning("\n".join(f"- {a}" for a in avisos) + "\n\nLos avisos también quedan dentro del XLSX y del PDF.",
               title="Lo guardado no coincide con el cálculo actual", icon=":material/warning:")
    ir_a("Liquidación", "Guardar el cálculo actual en Liquidación")

# ---------------------------------------------------------------------------
# Cifras y archivos
# ---------------------------------------------------------------------------

a, b, c = st.columns(3)
a.metric("A transferir a CAR y Parques", pesos(t["a_transferir"]),
         help="Suma de los montos guardados. Puede diferir de la bolsa en la 5.ª cifra decimal por redondeo.")
b.metric("Bolsa del 3 %", pesos(t["bolsa"]))
c.metric("Centrales guardadas", len(guardadas))

with st.container(border=True):
    a, b = st.columns(2)
    a.download_button(
        "Descargar XLSX con variables intermedias",
        data=lambda: ex.xlsx_mes(periodo, guardadas, no_liquidadas, autoridades, avisos=avisos),
        file_name=f"Liquidacion_TSE_{periodo}_{caracter}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        icon=":material/table_view:", type="primary", width="stretch", on_click="ignore", key=f"exp_xlsx_{periodo}",
        help="Cinco hojas: por autoridad; detalle (generación → TVB → ventas brutas → 3 % → participación → monto); "
             "trazabilidad (archivo de XM y delimitación con su SHA-256); centrales sin liquidación guardada; y "
             "parámetros con la cita normativa.",
    )
    b.download_button(
        "Descargar PDF resumen por autoridad",
        data=lambda: ex.pdf_resumen(periodo, guardadas, no_liquidadas, autoridades, avisos=avisos),
        file_name=f"Liquidacion_TSE_{periodo}_{caracter}.pdf", mime="application/pdf",
        icon=":material/picture_as_pdf:", width="stretch", on_click="ignore", key=f"exp_pdf_{periodo}",
    )

# ---------------------------------------------------------------------------
# Vistas
# ---------------------------------------------------------------------------

VISTAS = {"Por autoridad": None, "Centrales guardadas": len(guardadas), "Sin liquidación guardada": len(no_liquidadas)}
vista = st.segmented_control(
    "Ver", list(VISTAS), default="Por autoridad", required=True, key="exp_vista", label_visibility="collapsed",
    format_func=lambda v: v if VISTAS[v] is None else f"{v} ({VISTAS[v]})",
)

if vista == "Por autoridad":
    ver_tabla(tabla([{
        "Sigla": r["autoridad"],
        "Autoridad ambiental": (autoridades.get(r["autoridad"]) or {}).get("nombre", r["autoridad"]),
        "Centrales": r["centrales"], "Monto": r["monto"],
    } for r in sorted(ex.resumen_por_autoridad(guardadas), key=lambda r: (-r["monto"], r["autoridad"].casefold()))],
        dinero=("Monto",)),
        column_config={"Monto": st.column_config.Column(width="medium")},
        alt="Monto guardado por autoridad ambiental, de mayor a menor")
    st.caption("De mayor a menor monto. Haga clic en un encabezado para ordenar de otra forma.")
    criterio_aplicado()

elif vista == "Centrales guardadas":
    ver_tabla(tabla([{
        "Proyecto": " + ".join(l["proyectos"]), "Central XM": l["codigo_submercado"],
        "Días": ex.dias_liquidados(l),
        "Carácter": l["caracter"].capitalize() if l["caracter"] == "oficial" else f"PRELIMINAR ({l['version_xm']})",
        "Bolsa del 3 %": repo.a_decimal(l["bolsa_car_pnn"]),
        "Observación": ex.SIN_GENERACION if ex.sin_generacion(l) else "",
        "Versión": l["version_numero"],
        "Delimitación": "; ".join(d["radicado"] for d in l["delimitaciones"]),
        "Guardada el": l["creada_en"].replace("T", " "),
    } for l in guardadas], dinero=("Bolsa del 3 %",)),
        column_config={"Proyecto": st.column_config.TextColumn(pinned=True),
                       "Versión": st.column_config.NumberColumn(help="Versión guardada de la liquidación de la central")},
        alt="Última versión guardada de cada central")

elif vista == "Sin liquidación guardada":
    if not no_liquidadas:
        st.success("Todas las centrales del mes tienen liquidación guardada.", icon=":material/check_circle:")
    else:
        st.caption("Van en los archivos, sin monto: la aplicación no estima.")
        ver_tabla(pd.DataFrame([{"Proyecto": x.nombre, "Central XM": x.codigo or "—", "Motivo": x.motivo,
                                 "Detalle": x.detalle} for x in no_liquidadas]),
                  alt="Centrales del mes sin liquidación guardada, y por qué")
