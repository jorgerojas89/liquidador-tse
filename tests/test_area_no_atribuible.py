"""
Área «urbana o en litigio»: no participa en el reparto del 3 % (Jorge, 2026-12-15).

Pruebas obligatorias A a D. Las hectáreas de C y D son REALES (delimitaciones
del IGAC del 11-11-2026); generación y TVB son SINTÉTICAS.
"""
from __future__ import annotations

import sqlite3
from decimal import Decimal
from fractions import Fraction

import pytest

from datos import liquidar_mes as lm
from datos import repositorio as repo
from motor import delimitacion as dm
from motor.delimitacion import NO_ATRIBUIBLE, Delimitacion, FilaDelimitacion as F_, numero_desde_texto as n
from motor.liquidacion import liquidar_central
from motor.municipal import proporciones_municipales
from motor.tse_calculator import RequiereRevision, presentar
from tests.test_delimitacion import betania
from tests.test_liquidar_mes import PERIODO, _capacidad_2025, _generacion_dic

D = Decimal


def _aplicado(d):
    return {r.autoridad_id: r.porcentaje for r in dm.razones(d)}


def _razones(d):
    return {r.autoridad_id: r.razon for r in dm.razones(d)}


def _de_las_ventas(d):
    """% de las ventas brutas, a 5 decimales."""
    return {k: presentar(v * 3, 5) for k, v in _razones(d).items()}


def ayura():
    return Delimitacion(modo="hectareas", trae_s2=True, paramo_declarado=False, filas=(
        F_("CORNARE", n("4.295,36142"), n("4.295,36142")),
        F_(NO_ATRIBUIBLE, n("3.607,99334"), n("3.607,99334"), tipo_area="urbana")))


def manantiales():
    return Delimitacion(modo="hectareas", trae_s2=True, paramo_declarado=True, filas=(
        F_("CORANTIOQUIA", n("75.838,89849"), n("81.375,64151")),
        F_(NO_ATRIBUIBLE, None, n("488,42037"), tipo_area="por_aclarar")))


def ituango(con_fila=True):
    filas = [F_(a, n(s1), n(s2)) for a, s1, s2 in (
        ("CARDER", "N/A", "4448.19997"), ("CORANTIOQUIA", "171342.99395", "183710.21075"),
        ("CORNARE", "N/A", "2956.27677"), ("CORPOCALDAS", "N/A", "17169.76680"),
        ("CORPOURABA", "32628.22422", "32852.52810"), ("CRC", "N/A", "75090.63761"),
        ("CRQ", "N/A", "15402.34252"), ("CVC", "N/A", "51593.33497"),
        ("PNNLas Hermosas", "N/A", "24493.19307"), ("PNNLos Farallones de Cali", "N/A", "2726.93680"),
        ("PNNLos Nevados", "N/A", "27628.55849"), ("PNNNevado del Huila", "N/A", "4282.83936"),
        ("PNNOtun Quimbaya", "N/A", "N/A"), ("PNNParamillo", "627.39316", "4368.43786"),
        ("PNNPuracé", "N/A", "5388.15577"), ("PNNTatama", "N/A", "1724.53914"))]
    if con_fila:   # 11.942,90161 ha solo en la cuenca: N/A en S1 y en S2
        filas.append(F_(NO_ATRIBUIBLE))
    return Delimitacion(modo="hectareas", trae_s2=True, paramo_declarado=True, filas=tuple(filas))


# --- A ------------------------------------------------------------------------------

def test_a_excluye_en_s1_y_en_s2_por_separado():
    d = Delimitacion(modo="hectareas", trae_s2=True, filas=(
        F_("A", D("600"), D("700")), F_("B", D("200"), D("300")), F_(NO_ATRIBUIBLE, D("200"), D("500"))))
    assert _razones(d) == {"A": Fraction("0.72386"), "B": Fraction("0.27614"), NO_ATRIBUIBLE: 0}
    assert _aplicado(d) == {"A": D("72.38600"), "B": D("27.61400"), NO_ATRIBUIBLE: D("0.00000")}
    assert _de_las_ventas(d) == {"A": D("2.17158"), "B": D("0.82842"), NO_ATRIBUIBLE: D("0.00000")}
    # El atajo prohibido (dividir por 1 − % retenido) da otra cifra.
    igac = dm.porcentajes_igac(d)
    assert sum(igac) == 100
    assert (igac[0] / (100 - igac[2]) * 100).quantize(D("0.001")) == D("72.614") != D("72.386")


# --- B ------------------------------------------------------------------------------

def test_b_municipal_excluye_solo_lo_que_no_tiene_municipio():
    assert proporciones_municipales([("Uno", D("7000")), ("Dos", D("3000")), (None, D("1000"))]) == {
        "Uno": Fraction(7, 10), "Dos": Fraction(3, 10)}
    with pytest.raises(RequiereRevision):
        proporciones_municipales([(None, D("1000"))])


# --- C ------------------------------------------------------------------------------

def test_c_ituango_no_cambia():
    con_fila = {k: v for k, v in _razones(ituango()).items() if k != NO_ATRIBUIBLE}
    assert con_fila == _razones(ituango(con_fila=False)) and sum(con_fila.values()) == 1
    assert _de_las_ventas(ituango())["CORANTIOQUIA"] == D("1.83379")
    assert dm.porcentajes_igac(ituango())[1] == _aplicado(ituango())["CORANTIOQUIA"]


# --- D ------------------------------------------------------------------------------

@pytest.mark.parametrize("d", [ayura(), manantiales(), betania()], ids=["La Ayurá", "Manantiales", "Betania"])
@pytest.mark.parametrize("kwh", ["1234567.89", "200795921.61", "8704.77", "0"])
def test_d_se_gira_el_tres_por_ciento_completo(d, kwh):
    k = liquidar_central(D(kwh), D("192.23886"), d)
    activas = [f for f in k.filas if f.participa]
    assert sum((f.razon for f in activas), Fraction(0)) == 1          # el 3 % completo, exacto
    assert k.a_transferir == k.bolsa_car_pnn + k.diferencia and abs(k.diferencia) <= D("0.00002")
    na = next(f for f in k.filas if not f.participa)
    assert (na.monto, na.porcentaje, na.razon) == (D("0.00"), D("0.00000"), 0)
    assert na.porcentaje_igac > 0 and na.s2_ha is not None      # la fila del IGAC se conserva
    assert not hasattr(k, "retenido")


def test_si_queda_un_solo_beneficiario_recibe_todo():
    assert _aplicado(ayura())["CORNARE"] == _aplicado(manantiales())["CORANTIOQUIA"] == D("100.00000")


# --- bloqueo: sin denominador no se inventa un reparto ----------------------------------

@pytest.mark.parametrize("filas, falta", [
    ((F_("CVC", None, D("5")), F_(NO_ATRIBUIBLE, D("3"), D("3"))), "S1_T = 0"),
    ((F_("CVC"), F_(NO_ATRIBUIBLE, D("3"), D("3"))), "S1_T = 0"),
])
def test_bloquea_si_el_total_de_car_y_parques_es_cero(filas, falta):
    d = Delimitacion(modo="hectareas", trae_s2=True, filas=filas)
    with pytest.raises(RequiereRevision, match=falta):
        dm.razones(d)
    r = dm.validar(d, {"CVC"}, True, "2026-12-01")
    assert not r.ok and any("Requiere revisión jurídica y del IGAC" in e for e in r.errores)


def test_bloquea_porcentajes_con_parte_no_atribuible():
    """Sin hectáreas no se puede excluir en S1 y S2 por separado."""
    d = Delimitacion(modo="porcentaje", filas=(F_("CVC", porcentaje=Fraction(90)), F_(NO_ATRIBUIBLE, porcentaje=Fraction(10))))
    with pytest.raises(RequiereRevision, match="hectáreas"):
        dm.razones(d)


def test_en_el_mes_la_central_bloqueada_sale_sin_monto(con):
    _capacidad_2025(con)
    _generacion_dic(con)
    repo.guardar_tvb(con, 2026, D("200"), "sintética")
    p = repo.crear_proyecto(con, "Solo urbana", codigo_submercado="PCH1")
    d = repo.crear_delimitacion(con, p, "RAD-U", "2026-11-11", "2026-12-01", "hectareas",
                                [{"autoridad": "CVC"}, {"autoridad": NO_ATRIBUIBLE, "s1_ha": D("5")}], pdf_sha256="e" * 64)
    assert not repo.confirmar_delimitacion(con, d).ok
    repo.marcar_vigente(con, d)            # p. ej., confirmada antes de este criterio
    c = lm.calcular_mes(con, PERIODO).centrales[0]
    assert c.estado == "requiere_revision" and c.calculo is None
    assert c.motivo == "Requiere revisión jurídica y del IGAC"


# --- migración de una base anterior (v6) -----------------------------------------------

def _a_v6(c):
    """Devuelve una base nueva al estado v6, con la sigla y el CHECK antiguos."""
    c.commit()
    c.execute("PRAGMA foreign_keys = OFF")
    c.executescript("""
        CREATE TABLE a6 (sigla TEXT PRIMARY KEY, tipo TEXT NOT NULL CHECK (tipo IN ('CAR','PNN','SIN_ASIGNAR')), nombre TEXT NOT NULL);
        INSERT INTO a6 SELECT replace(sigla,'NO_ATRIBUIBLE','SIN_ASIGNAR'), replace(tipo,'NO_ATRIBUIBLE','SIN_ASIGNAR'), nombre FROM autoridades;
        DROP TABLE autoridades; ALTER TABLE a6 RENAME TO autoridades;
        UPDATE delimitacion_filas SET autoridad_sigla = 'SIN_ASIGNAR' WHERE autoridad_sigla = 'NO_ATRIBUIBLE';
        UPDATE liquidacion_filas SET autoridad_sigla = 'SIN_ASIGNAR' WHERE autoridad_sigla = 'NO_ATRIBUIBLE';
        ALTER TABLE delimitacion_filas DROP COLUMN tipo_area; ALTER TABLE delimitacion_filas DROP COLUMN alerta;
        ALTER TABLE liquidacion_filas DROP COLUMN tipo_area; ALTER TABLE liquidacion_filas DROP COLUMN porcentaje_igac;
        PRAGMA user_version = 6;
    """)


def test_una_base_v6_se_migra_sin_tocar_cifras_y_con_respaldo(tmp_path):
    from datos.maestro_autoridades import cargar_maestro
    ruta = tmp_path / "liq.db"
    c = repo.abrir(ruta)
    repo.cargar_autoridades(c, cargar_maestro().values())
    _capacidad_2025(c)
    _generacion_dic(c)
    repo.guardar_tvb(c, 2026, D("200"), "sintética")
    p = repo.crear_proyecto(c, "PCH La Ayurá", codigo_submercado="PCH1")
    d = repo.crear_delimitacion(
        c, p, "2420SGEO-2026-0001202-EE", "2026-11-11", "2026-12-01", "hectareas",
        [{"autoridad": f.autoridad, "s1_ha": f.s1_ha, "s2_ha": f.s2_ha} for f in ayura().filas],
        pdf_sha256="e" * 64, trae_s2=True, paramo_declarado=False)
    assert repo.confirmar_delimitacion(c, d).ok
    lm.guardar_mes(c, lm.calcular_mes(c, PERIODO))
    with c:   # como se guardaba antes: la parte urbana con monto
        c.execute("UPDATE liquidacion_filas SET monto = '2037.88', razon = '1/2' WHERE autoridad_sigla = ?", (NO_ATRIBUIBLE,))
        c.execute("UPDATE liquidaciones SET parametros_version = 'decreto-800-2026-v1'")
    _a_v6(c)
    c.close()

    c = repo.abrir(ruta)
    assert c.execute("PRAGMA user_version").fetchone()[0] == 7
    assert c.execute("PRAGMA foreign_key_check").fetchall() == []
    assert c.execute("SELECT count(*) FROM autoridades WHERE sigla = 'SIN_ASIGNAR'").fetchone()[0] == 0
    f = next(x for x in repo.filas_delimitacion(c, d) if x["autoridad_sigla"] == NO_ATRIBUIBLE)
    assert (f["s1_ha"], f["tipo_area"]) == ("3607.99334", "urbana") and "El Retiro" in f["alerta"]
    with pytest.raises(sqlite3.IntegrityError):
        c.execute("INSERT INTO autoridades VALUES ('X', 'SIN_ASIGNAR', 'X')")

    # Lo guardado no se recalcula solo: se conserva, se señala y se vuelve a guardar a mano.
    guardadas = lm.liquidaciones_guardadas(c, PERIODO)
    assert lm.con_criterio_anterior(guardadas) == ["PCH La Ayurá"]
    mes = lm.calcular_mes(c, PERIODO)
    assert [x.nombre for x in lm.pendientes_de_guardar(c, mes)] == ["PCH La Ayurá"]
    lm.guardar_mes(c, mes)
    assert lm.con_criterio_anterior(lm.liquidaciones_guardadas(c, PERIODO)) == []
    assert c.execute("SELECT count(*) FROM liquidaciones").fetchone()[0] == 2     # la anterior sigue ahí
    c.close()

    copias = list(tmp_path.glob("liq-respaldo-v6-antes-v7-*.db"))
    assert len(copias) == 1
    vieja = sqlite3.connect(copias[0])
    assert vieja.execute("SELECT count(*) FROM autoridades WHERE sigla = 'SIN_ASIGNAR'").fetchone()[0] == 1
    vieja.close()
    repo.abrir(ruta).close()                                   # abrirla otra vez no hace nada
    assert len(list(tmp_path.glob("*respaldo*"))) == 1
