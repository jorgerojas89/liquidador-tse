"""Utilidades compartidas por las pantallas de Streamlit."""
from __future__ import annotations

import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

import pandas as pd  # noqa: E402
import streamlit as st  # noqa: E402

from datos import repositorio as repo  # noqa: E402
from datos.maestro_autoridades import cargar_maestro  # noqa: E402


@contextmanager
def aviso_de_base():
    """Un error de SQLite se explica en español en vez de mostrar la traza. Envuelve
    todas las pantallas (app.py) y, como decorador, los diálogos: Streamlit los
    vuelve a ejecutar solos, sin pasar por app.py."""
    try:
        yield
    except sqlite3.Error as e:
        if "locked" in str(e) or "busy" in str(e):
            st.error("Otra pestaña u otro programa la está usando. Espere unos segundos y recargue la página. "
                     "Si estaba guardando algo, revise si quedó antes de repetirlo.",
                     title="La base está ocupada", icon=":material/hourglass_top:")
        else:
            st.error("Recargue la página. Si estaba guardando algo, revise si quedó antes de repetirlo. "
                     f"Detalle técnico: {e}", title="No se pudo usar la base", icon=":material/error:")


def conexion():
    """Una conexión por ejecución de la página (SQLite no se comparte entre
    hilos). El maestro de autoridades se sincroniza una vez por sesión."""
    con = repo.abrir()
    if os.environ.get("LIQUIDADOR_PRUEBA"):   # la activa «Ver antes de publicar.command»; en el servidor no existe
        st.error("Base de prueba: las delimitaciones se adelantaron al 01/10/2026 para poder ver un mes liquidado. "
                 "Nada de lo que salga de aquí es una liquidación válida.", title="VISTA PREVIA",
                 icon=":material/science:")
    if not st.session_state.get("_maestro_cargado"):
        repo.cargar_autoridades(con, cargar_maestro().values())
        st.session_state["_maestro_cargado"] = True
    return con


ESTADOS = {"borrador": "Borrador", "vigente": "Vigente", "reemplazada": "Reemplazada"}


# --- formato colombiano para las pantallas --------------------------------------

from motor.delimitacion import CRITERIO_REGLA, CRITERIO_SOPORTES, NA, texto_colombiano  # noqa: E402

MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")


def pesos(v) -> str:
    return "—" if v is None else "$ " + texto_colombiano(v, 5)   # dinero con 5 decimales (Jorge, 2026-12-15)


def kwh(v) -> str:
    return "—" if v is None else texto_colombiano(v, 2)


def mes_largo(periodo: str) -> str:
    """«2026-12» → «diciembre de 2026»."""
    return f"{MESES[int(periodo[5:7]) - 1]} de {periodo[:4]}"


def porcentaje(v) -> str:
    return "—" if v is None else texto_colombiano(v, 5) + " %"


def _vacio(v) -> bool:
    return v is None or (isinstance(v, float) and v != v)   # None o NaN de pandas


def _con_formato(fn, vacio: str = "—"):
    return lambda v: vacio if _vacio(v) else fn(v)


def tabla(filas, *, dinero=(), energia=(), porcentajes=(), hectareas=(), cifras=(), enteros=()):
    """Filas → tabla que ordena por el número y muestra el formato colombiano.

    dinero «$ 1.234,56» · energia «1.234,56» (kWh) · porcentajes «43,21875 %» ·
    hectareas y cifras a 5 decimales (vacío: «N/A» y «—») · enteros «10.000».

    Las celdas guardan el `Decimal` exacto (Arrow lo pasa como decimal, nunca
    como float), así que al hacer clic en el encabezado se ordena por la cifra y
    no por el texto; lo que se ve sale de los mismos formateadores de siempre.
    """
    df = filas if isinstance(filas, pd.DataFrame) else pd.DataFrame(filas)
    formatos = {}
    for columnas, fn in ((dinero, pesos), (energia, kwh), (porcentajes, porcentaje),
                         (cifras, lambda v: texto_colombiano(v, 5)), (enteros, lambda v: texto_colombiano(v, 0))):
        formatos.update({c: _con_formato(fn) for c in columnas if c in df.columns})
    # En hectáreas, vacío es «N/A»: la declaración del IGAC de que no hay área.
    formatos.update({c: _con_formato(lambda v: texto_colombiano(v, 5), NA) for c in hectareas if c in df.columns})
    return df.style.format(formatos, na_rep="—")


def ver_tabla(datos, *, vacio: str = "—", alto="content", **opciones):
    """Dibuja una tabla con las opciones de la aplicación: sin índice, a todo el
    ancho y con `vacio` en las celdas vacías. Hace falta porque Streamlit pinta
    las celdas nulas con su marcador (por defecto «None») y no con el formato
    del Styler. En hectáreas, pase vacio="N/A" (la declaración del IGAC)."""
    opciones.setdefault("hide_index", True)
    opciones.setdefault("width", "stretch")
    return st.dataframe(datos, placeholder=vacio, height=alto, **opciones)


# Rutas de las pantallas, para los enlaces entre ellas (st.page_link).
PAGINA = {
    "Delimitaciones": "paginas/delimitaciones.py", "Generación XM": "paginas/generacion_xm.py",
    "Liquidación": "paginas/liquidacion.py", "Exportar": "paginas/exportar.py",
    "Proyecciones": "paginas/proyecciones.py", "Parámetros": "paginas/parametros.py",
}
ICONO = {
    "Delimitaciones": ":material/description:", "Generación XM": ":material/electric_bolt:",
    "Liquidación": ":material/calculate:", "Exportar": ":material/download:",
    "Proyecciones": ":material/trending_up:", "Parámetros": ":material/tune:",
}


def ir_a(pantalla: str, texto: str | None = None) -> None:
    """Enlace a otra pantalla, para que un aviso diga dónde se resuelve y lleve allí."""
    st.page_link(PAGINA[pantalla], label=texto or f"Ir a {pantalla}", icon=ICONO[pantalla])


def franja(titulo: str, anchos: list[float]):
    """Franja de estado de arriba (Liquidación, Exportar, Proyecciones): el título
    y, al lado, las columnas para el periodo, las insignias y la acción. Devuelve
    esas columnas, sin la del título (que es la primera de `anchos`)."""
    columnas = st.container(border=True).columns(anchos, vertical_alignment="center")
    columnas[0].markdown(f"## {titulo}")
    return columnas[1:]


def insignia(color: str, icono: str, texto: str) -> str:
    """Insignia con ícono y texto: el color nunca va solo."""
    return f":{color}-badge[:material/{icono}: {texto}]"


# Carácter de lo que se muestra: debe ser inconfundible en todas las pantallas.
OFICIAL = insignia("green", "verified", "OFICIAL (TXF)")
PRELIMINAR = insignia("orange", "hourglass_top", "PRELIMINAR")
ESTIMACION = insignia("orange", "trending_up", "ESTIMACIÓN · no es una liquidación")


def insignia_sin_generacion(n: int | None = None) -> str:
    return insignia("orange", "power_off", "Sin generación" + (f": {n}" if n is not None else ""))


def autoridades_maestro(con) -> dict[str, dict]:
    return {r["sigla"]: dict(r) for r in con.execute("SELECT * FROM autoridades ORDER BY tipo, sigla")}


def criterio_aplicado(abierto: bool = False) -> None:
    """Regla y soporte del área no atribuible (Jorge, 2026-12-15)."""
    with st.expander("Criterio aplicado: área no atribuible a un sujeto activo", icon=":material/gavel:",
                     expanded=abierto):
        st.markdown(CRITERIO_REGLA)
        st.markdown("\n".join(f"- **{norma}.** {texto}" for norma, texto in CRITERIO_SOPORTES))
