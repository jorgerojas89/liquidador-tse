"""Fallos corregidos para la versión 1.0 (2026-12-15). Cifras SINTÉTICAS."""
from __future__ import annotations

import sqlite3
from decimal import Decimal
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from datos import liquidar_mes as lm
from datos import repositorio as repo

RAIZ = Path(__file__).resolve().parents[1]


def _cargue(con, version, dias, kwh, sha):
    repo.registrar_carga_xm(con, f"{version}.xlsx", sha * 64, [{
        "periodo": "2026-12", "version_xm": version, "codigo_submercado": "SINT1", "recurso": "SINT",
        "agente": "E", "tipo_generacion": "HIDRAULICA", "generacion_kwh": Decimal(kwh),
        "dias_archivo": dias, "dias_mes": 31}])


def test_una_txf_incompleta_no_tapa_a_la_preliminar_completa(con):
    _cargue(con, "TXF", 10, "100", "a")
    with pytest.raises(repo.MesIncompleto, match="10 de 31"):      # sola: no se liquida
        lm._generacion(con, "SINT1", "2026-12")
    _cargue(con, "TX2", 31, "310", "b")
    fila, caracter = lm._generacion(con, "SINT1", "2026-12")
    assert (fila["version_xm"], fila["generacion_kwh"], caracter) == ("TX2", "310", "preliminar")
    _cargue(con, "TXF", 31, "320", "c")                            # llega la firme completa
    fila, caracter = lm._generacion(con, "SINT1", "2026-12")
    assert (fila["generacion_kwh"], caracter) == ("320", "oficial")


PANTALLAS = ["delimitaciones", "generacion_xm", "liquidacion", "exportar", "proyecciones", "parametros"]


@pytest.fixture
def app(tmp_path, monkeypatch):
    ruta = tmp_path / "l.db"
    repo.abrir(ruta).close()
    abrir = repo.abrir
    monkeypatch.setattr(repo, "ESPERA_BASE_OCUPADA", 0.1)
    monkeypatch.setattr(repo, "abrir", lambda *_: abrir(ruta))
    return AppTest.from_file(str(RAIZ / "app.py"), default_timeout=60), ruta


@pytest.mark.parametrize("pantalla", PANTALLAS)
def test_cada_pantalla_abre_y_avisa_si_la_base_esta_ocupada(app, pantalla):
    at, ruta = app
    at.run()
    at.switch_page(f"paginas/{pantalla}.py").run()
    assert not at.exception
    otra = sqlite3.connect(ruta)
    otra.execute("BEGIN EXCLUSIVE")
    at.run()
    assert not at.exception
    assert any("Espere unos segundos" in e.value for e in at.error)
    otra.rollback()
    at.run()
    assert not at.exception and not any("Espere unos segundos" in e.value for e in at.error)


def test_guardar_tvb_con_la_base_ocupada_avisa_y_no_guarda(app):
    at, ruta = app
    at.run()
    at.switch_page("paginas/parametros.py").run()
    otra = sqlite3.connect(ruta)
    otra.execute("BEGIN IMMEDIATE")                                # deja leer, no escribir
    at.text_input[0].input("192,23886")
    at.text_input[1].input("Fuente sintética")
    next(b for b in at.button if b.label == "Guardar TVB").click().run()
    assert not at.exception and any("Espere unos segundos" in e.value for e in at.error)
    otra.rollback()
    assert repo.listar_tvb(otra) == []
