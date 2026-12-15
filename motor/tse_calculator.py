"""
tse_calculator — Núcleo de cálculo de las Transferencias del Sector Eléctrico (TSE)

Traído de SISTSE `backend/services/tse_calculator.py` el 2026-11-11 (paso 1 del
orden de trabajo). Cambios: imports a `motor.parametros` y se retiró
`calcular_monto_municipios` (el 3% de municipios está fuera de alcance).

Depurado el 2026-11-15 (decisión de Jorge, revisión de código): se retiró lo
heredado que la aplicación no usaba — `liquidar_proyecto`, `distribuir_formula_1`
y `_2`, `es_sujeta_a_tse`, `calcular_ventas_brutas`, `calcular_tse_total`,
`calcular_monto_car_pnn`, `redondear` y sus estructuras —, que además aplicaba
el umbral del art. 45 por CENTRAL, contra la regla 9. La liquidación vive en
`motor/liquidacion.py`. Sus casos de prueba se pasaron a ese motor
(`tests/test_tse_calculator.py`). El original sigue en la carpeta del SISTSE.

Queda aquí lo que sí usa la aplicación: las razones de reparto del Decreto 800
(`calcular_razones_de_reparto`), la aritmética exacta (`a_fraccion`, `dinero`,
`presentar`) y el umbral por empresa (`es_empresa_sujeta_a_tse`).

Implementa el artículo 45 de la Ley 99 de 1993 (modificado por el art. 24 de la
Ley 1930 de 2018) y los artículos 2.2.9.2.1.2 y 2.2.9.2.1.5 del Decreto 1076 de
2015, TAL COMO FUERON SUSTITUIDOS por el Decreto 800 de 2026.

Texto fuente verificado línea a línea: `insumos/normativa/Decreto 800 Final.docx`
(leído y transcrito el 2026-08-26). Ante cualquier discrepancia entre este módulo
y el texto oficial del Decreto, manda el Decreto — repórtalo, no "ajustes" la
fórmula para que cuadre con un resultado esperado.

Regla de modularidad (CLAUDE.md, regla 10): este módulo NO importa nada de base de
datos, red ni framework web. Todo corre con datos en memoria, para poder testear
y auditar el cálculo de forma aislada.

=== Exactitud (decisión de Jorge, 2026-11-11, confirmada el 2026-12-15) ===
Las razones de reparto son la relación EXACTA de hectáreas (`Fraction`):
S1_i/S1_T y la mezcla con α = 5228/10000 son racionales, así que suman 1 sin
residuo. El Decreto habla de 5 decimales pero no prohíbe las fracciones; el
porcentaje con 5 decimales es solo de referencia y no entra al cálculo. El
dinero se expresa con 5 decimales (`dinero`) y no se ajusta: si la suma difiere
de la bolsa en la última cifra, la diferencia no se le asigna a nadie.
Nunca `float`.

=== Supuestos operativos (no definidos por el texto del Decreto) ===
Se documentan aquí y en `motor/parametros.py` (`ParametrosDecreto800`), y
quedan PENDIENTES DE CONFIRMACIÓN CON LA ONVS (decisión operativa tomada con
Jorge Rojas el 2026-08-26 para no bloquear el desarrollo):

  1. Desempate de redondeo en la mitad → ROUND_HALF_UP (dinero y presentación).
"""
from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
import math

from motor.parametros import ParametrosDecreto800, PARAMETROS_VIGENTES

CERO = Decimal("0")
UNO = Fraction(1)
# Fila «Autoridad ambiental urbana o área en litigio» del IGAC: no es sujeto
# activo del 3 % y no participa en el reparto (Jorge, 2026-12-15).
NO_ATRIBUIBLE = "NO_ATRIBUIBLE"

Numero = Decimal | Fraction


# ---------------------------------------------------------------------------
# Excepciones
# ---------------------------------------------------------------------------

class TseCalculatorError(Exception):
    """Error de dominio del motor de cálculo (datos de entrada inválidos)."""


class RequiereRevision(TseCalculatorError):
    """Sin el área no atribuible, la fórmula queda sin denominador. No se
    divide ni se inventa un reparto: lo debe revisar la parte jurídica y el IGAC."""


REQUIERE_REVISION = "Requiere revisión jurídica y del IGAC"


# ---------------------------------------------------------------------------
# Estructuras
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class AreaAutoridad:
    """Áreas de una autoridad ambiental i para un proyecto, en hectáreas,
    tal como las declara la delimitación del IGAC.

    s1_i: AIJAA_i ∩ ACHAA_i — intersección del área de influencia y la
          cuenca hidrográfica en la jurisdicción de i.
          (Art. 2.2.9.2.1.5, numeral 1, Decreto 1076/2015 sust. Decreto 800/2026)
    s2_i: (AIJAA_i∩ACHAA_i) ∪ (AIJAA_i∩APJAA_i) ∪ (ACHAA_i∩APJAA_i) —
          área de convergencia (al menos 2 de los 3 criterios) en la
          jurisdicción de i. Solo aplica cuando la delimitación trae S2.
          Si no aplica, queda en 0.
    """

    autoridad_id: str
    s1_i: Numero
    s2_i: Numero = CERO

    def __post_init__(self) -> None:
        a_fraccion(self.s1_i)  # rechaza float y texto no numérico
        a_fraccion(self.s2_i)
        if self.s1_i < CERO or self.s2_i < CERO:
            raise TseCalculatorError(
                f"Las áreas no pueden ser negativas (autoridad={self.autoridad_id})"
            )


@dataclass(frozen=True)
class RazonReparto:
    """Participación de una autoridad en el 3%.

    `razon` es la fracción EXACTA de la bolsa (Σ = 1) y es la que liquida.
    `porcentaje` es solo de referencia: razon × 100 con 5 decimales; por
    redondeo, los mostrados pueden no sumar 100,00000."""

    autoridad_id: str
    razon: Fraction
    porcentaje: Decimal
    formula_aplicada: int   # 1 o 2


# ---------------------------------------------------------------------------
# Aritmética exacta (Decreto 800, art. 2.2.9.2.1.2, parágrafo 2°; regla 5)
# ---------------------------------------------------------------------------

def a_fraccion(valor: Numero | int | str) -> Fraction:
    """Convierte a fracción exacta. Acepta Decimal, int, Fraction o texto
    («2900.92344», «3/7», «43,21875»). Rechaza float: un float ya perdió
    exactitud antes de llegar aquí (CLAUDE.md, regla 5)."""
    if isinstance(valor, bool) or isinstance(valor, float):
        raise TseCalculatorError(f"Valor no exacto (float) rechazado: {valor!r}")
    if isinstance(valor, str):
        texto = valor.strip().replace(" ", "")
        if "," in texto and "." not in texto:
            texto = texto.replace(",", ".")
        try:
            return Fraction(texto)
        except (ValueError, ZeroDivisionError) as e:
            raise TseCalculatorError(f"Valor no numérico: {valor!r}") from e
    if isinstance(valor, (Decimal, int, Fraction)):
        return Fraction(valor)
    raise TseCalculatorError(f"Tipo no admitido: {type(valor).__name__}")


def dinero(valor: Fraction | Decimal, decimales: int = PARAMETROS_VIGENTES.decimales_dinero) -> Decimal:
    """Pesos con 5 decimales, mitad hacia arriba, desde la fracción exacta.
    No se ajusta ningún residuo: cada entidad aproxima (Jorge, 2026-12-15)."""
    return presentar(valor, decimales)


def presentar(valor: Fraction | Decimal, decimales: int = 5) -> Decimal:
    """Cifra para MOSTRAR (no para calcular): redondeo half-up a `decimales`."""
    f = a_fraccion(valor) * (10 ** decimales)
    signo = -1 if f < 0 else 1
    entero = math.floor(abs(f) + Fraction(1, 2))
    return Decimal(signo * entero).scaleb(-decimales)


# ---------------------------------------------------------------------------
# Sujeción al tributo
# ---------------------------------------------------------------------------

def es_empresa_sujeta_a_tse(
    capacidad_empresa_kw: Decimal, parametros: ParametrosDecreto800 = PARAMETROS_VIGENTES
) -> bool:
    """Art. 45 Ley 99 de 1993: "Las empresas generadoras de energía
    hidroeléctrica cuya potencia nominal instalada total supere los 10.000
    kilovatios...". El sujeto es la EMPRESA y el umbral se mide sobre su
    potencia total, no sobre cada central. Estrictamente mayor.

    `capacidad_empresa_kw` es la suma de la capacidad de las centrales del
    agente generador según `ParametrosDecreto800.tipos_generacion_del_umbral`
    (ver `datos/sujecion_empresas.py`)."""
    return capacidad_empresa_kw > parametros.capacidad_minima_kw


# ---------------------------------------------------------------------------
# Reparto a partir de las hectáreas de la delimitación del IGAC
# (en el SISTSE se llamaba «oficio»; desde 2026-11-11, «delimitación»)
# ---------------------------------------------------------------------------

def calcular_razones_de_reparto(
    areas: Sequence[AreaAutoridad],
    hay_paramo: bool,
    parametros: ParametrosDecreto800 = PARAMETROS_VIGENTES,
) -> list[RazonReparto]:
    """Aplica la razón del Decreto a las hectáreas DECLARADAS en la delimitación.
    `areas` son las filas que entran al denominador: para liquidar, solo CAR y
    Parques (lo decide `motor.delimitacion.razones`).

    Art. 2.2.9.2.1.5 numeral 1 del Decreto 1076 de 2015, sustituido por el
    Decreto 800 de 2026:

        Fórmula 1 (sin S2):  S1_i / S1_T
        Fórmula 2 (con S2):  (1−α)·(S1_i/S1_T) + α·(S2_i/S2_T)

    Cálculo exacto con fracciones: no hay residuo de porcentaje ni ajuste.

    `hay_paramo` lo decide la DELIMITACIÓN, no la aplicación: es verdadero
    cuando trae S2_i. Si no la trae, no hay Fórmula 2.
    """
    if not areas:
        raise TseCalculatorError("La delimitación no declara ninguna autoridad ambiental.")

    s1 = [a_fraccion(a.s1_i) for a in areas]
    s2 = [a_fraccion(a.s2_i) for a in areas]
    s1_t, s2_t = sum(s1, Fraction(0)), sum(s2, Fraction(0))
    # Sin denominador no se divide ni se pasa a otra fórmula (Jorge, 2026-12-15).
    for nombre, total in (("S1_T", s1_t), *((("S2_T", s2_t),) if hay_paramo else ())):
        if total <= 0:
            raise RequiereRevision(
                f"{REQUIERE_REVISION}: {nombre} = 0. Ninguna CAR ni Parque Nacional tiene área en "
                f"{nombre[:2]} y la fórmula la necesita.")
    usa_formula_2 = hay_paramo
    alpha = a_fraccion(parametros.alpha)

    resultado = []
    for a, s1_i, s2_i in zip(areas, s1, s2):
        razon = (UNO - alpha) * (s1_i / s1_t) + alpha * (s2_i / s2_t) if usa_formula_2 else s1_i / s1_t
        resultado.append(RazonReparto(
            autoridad_id=a.autoridad_id,
            razon=razon,
            porcentaje=presentar(razon * 100, parametros.decimales_precision),
            formula_aplicada=2 if usa_formula_2 else 1,
        ))
    assert sum((r.razon for r in resultado), Fraction(0)) == UNO  # invariante exacto
    return resultado
