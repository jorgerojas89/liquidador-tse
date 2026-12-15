"""
Liquidación de una central en un mes, a partir de su delimitación (paso 5).

Sin base de datos ni interfaz (CLAUDE.md, regla 10): recibe la generación, la
TVB y la delimitación en memoria y devuelve la cadena completa.

    ventas_brutas = generación_kWh × TVB_$/kWh
    bolsa_CAR_PNN = 3 % × ventas_brutas          (pesos con 5 decimales)
    monto_i       = bolsa × participación_i       (relación exacta de hectáreas, solo CAR y Parques)

Diferencias con `liquidar_proyecto`, el orquestador heredado del SISTSE (se
retiró de `motor/tse_calculator.py` el 2026-11-15; sus casos de prueba corren
ahora contra este motor):
  * El reparto sale de `motor.delimitacion.razones`, de modo que sirve igual
    para hectáreas (Fórmulas 1 y 2) y para el modo `porcentaje`.
  * El umbral del art. 45 es por EMPRESA y lo decide quien llama (necesita la
    capacidad de toda la empresa, que no está en la delimitación). Aquí no se
    mira la capacidad de la central.

Cada monto es la fracción exacta expresada en pesos con 5 decimales. No se
ajusta ningún residuo: la app no le suma ni le resta nada a nadie y cada entidad
aproxima (Jorge, 2026-12-15). La suma puede diferir de la bolsa en la última
cifra; esa diferencia se informa (`diferencia`).

La fila no atribuible a un sujeto activo se conserva con 0 % y $ 0: el 3 %
completo se transfiere a las CAR y Parques y nada queda retenido (Jorge,
2026-12-15).
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, localcontext
from fractions import Fraction

from motor import delimitacion as dm
from motor.parametros import PARAMETROS_VIGENTES, ParametrosDecreto800
from motor.tse_calculator import TseCalculatorError, a_fraccion, dinero

CERO = Decimal("0.00000")

CITA_VENTAS = ("Art. 2.2.9.2.1.2 del Decreto 1076 de 2015 (sust. Decreto 800 de 2026): ventas brutas = "
               "generación propia × tarifa de venta en bloque de la CREG.")
CITA_TSE = "Art. 45 de la Ley 99 de 1993, modificado por el art. 24 de la Ley 1930 de 2018: 6 % de las ventas brutas."
CITA_BOLSA = ("Art. 2.2.9.2.1.5, numeral 1, del Decreto 1076 de 2015 (sust. Decreto 800 de 2026): 3 % para las "
              "corporaciones autónomas regionales o Parques Nacionales Naturales.")
CITA_FORMULA = {
    1: "Art. 2.2.9.2.1.5, numeral 1 — Fórmula 1: S1ᵢ / S1_T.",
    2: "Art. 2.2.9.2.1.5, numeral 1 — Fórmula 2: (1 − α)·S1ᵢ/S1_T + α·S2ᵢ/S2_T.",
    None: "Porcentajes digitados tal como vienen en la delimitación del IGAC.",
}
CITA_UMBRAL = ("Art. 45 de la Ley 99 de 1993: empresas cuya potencia nominal instalada total supere "
               "los 10.000 kW (por empresa, no por central).")


def _decimal_exacto(f: Fraction) -> Decimal:
    """Fracción de denominador 2ᵃ·5ᵇ → Decimal sin pérdida."""
    with localcontext() as ctx:
        ctx.prec = 80
        d = (Decimal(f.numerator) / Decimal(f.denominator)).normalize()
        return d.quantize(Decimal(1)) if d.as_tuple().exponent > 0 else d  # «7E+3» → «7000»


@dataclass(frozen=True)
class FilaLiquidada:
    autoridad: str
    s1_ha: Decimal | None
    s2_ha: Decimal | None
    razon: Fraction              # relación exacta de hectáreas; Σ = 1
    porcentaje: Decimal          # «% aplicado (solo CAR y PNN)», 5 decimales, de referencia
    monto: Decimal               # pesos, 5 decimales
    ajuste_residuo: bool = False  # en desuso: la app no asigna residuos (2026-12-15)
    porcentaje_igac: Decimal | None = None   # «% con todas las áreas (IGAC)», informativo
    tipo_area: str | None = None             # solo la fila no atribuible

    @property
    def participa(self) -> bool:
        return self.autoridad != dm.NO_ATRIBUIBLE


@dataclass(frozen=True)
class LiquidacionCentral:
    generacion_kwh: Decimal
    tvb_pesos_kwh: Decimal
    ventas_brutas: Decimal       # exacta, sin redondear
    tse_total: Decimal           # 6 %, 5 decimales (solo informativo)
    bolsa_car_pnn: Decimal       # 3 %, 5 decimales
    formula: int | None          # 1, 2 o None (modo porcentaje)
    sin_paramo_con_s2: bool      # trae S2 = S1 sin páramo: la Fórmula 2 da lo mismo que la 1
    filas: tuple[FilaLiquidada, ...]
    parametros_version: str
    alpha: Decimal

    @property
    def a_transferir(self) -> Decimal:
        """Lo que reciben las CAR y Parques: la bolsa completa (ver `diferencia`)."""
        return sum((f.monto for f in self.filas if f.participa), CERO)

    @property
    def diferencia(self) -> Decimal:
        """Suma de los montos menos la bolsa: solo redondeo de la 5.ª cifra
        decimal de peso. Se informa; no se asigna a nadie."""
        return self.a_transferir - self.bolsa_car_pnn

    def texto_formula(self) -> str:
        texto = CITA_FORMULA[self.formula]
        if self.formula == 2:
            texto += f" α = {str(self.alpha).replace('.', ',')}."
            if self.sin_paramo_con_s2:
                texto += " La delimitación no declara páramo y trae S2ᵢ = S1ᵢ: el resultado es el de la Fórmula 1."
        if any(not f.participa for f in self.filas):
            texto += " Los totales suman solo CAR y Parques (ver «Criterio aplicado»)."
        return texto


def liquidar_central(
    generacion_kwh: Decimal,
    tvb_pesos_kwh: Decimal,
    delimitacion: dm.Delimitacion,
    parametros: ParametrosDecreto800 = PARAMETROS_VIGENTES,
) -> LiquidacionCentral:
    """Liquida el 3 % de una central para un mes. La delimitación debe estar
    ya validada (`motor.delimitacion.validar`)."""
    for nombre, v in (("generación", generacion_kwh), ("TVB", tvb_pesos_kwh)):
        if not isinstance(v, Decimal):
            raise TseCalculatorError(f"La {nombre} debe ser Decimal, no {type(v).__name__}.")
        if v < 0:
            raise TseCalculatorError(f"La {nombre} no puede ser negativa.")

    ventas = a_fraccion(generacion_kwh) * a_fraccion(tvb_pesos_kwh)
    bolsa_exacta = ventas * a_fraccion(parametros.porcentaje_car_pnn)
    bolsa = dinero(bolsa_exacta, parametros.decimales_dinero)

    filas = [{
        "autoridad_id": f.autoridad, "s1_ha": f.s1_ha, "s2_ha": f.s2_ha, "razon": r.razon,
        "porcentaje": r.porcentaje, "monto": dinero(r.razon * bolsa_exacta, parametros.decimales_dinero),
        "porcentaje_igac": igac, "tipo_area": None if f.participa else (f.tipo_area or "por_aclarar"),
    } for f, r, igac in zip(delimitacion.filas, dm.razones(delimitacion, parametros),
                            dm.porcentajes_igac(delimitacion, parametros))]
    if any(f["monto"] for f in filas if f["autoridad_id"] == dm.NO_ATRIBUIBLE):
        raise TseCalculatorError("El área no atribuible no puede recibir monto.")

    return LiquidacionCentral(
        generacion_kwh=generacion_kwh,
        tvb_pesos_kwh=tvb_pesos_kwh,
        ventas_brutas=_decimal_exacto(ventas),
        tse_total=dinero(ventas * a_fraccion(parametros.porcentaje_tse_total), parametros.decimales_dinero),
        bolsa_car_pnn=bolsa,
        formula=dm.formula(delimitacion),
        sin_paramo_con_s2=bool(delimitacion.modo == "hectareas" and delimitacion.trae_s2
                               and delimitacion.paramo_declarado is False),
        filas=tuple(FilaLiquidada(
            autoridad=f["autoridad_id"], s1_ha=f["s1_ha"], s2_ha=f["s2_ha"], razon=f["razon"],
            porcentaje=f["porcentaje"], monto=f["monto"],
            porcentaje_igac=f["porcentaje_igac"], tipo_area=f["tipo_area"],
        ) for f in filas),
        parametros_version=parametros.version,
        alpha=parametros.alpha,
    )
