"""
Proporciones del componente MUNICIPAL del 3 % (Jorge, 2026-12-15).

La aplicación NO liquida el 3 % de los municipios (CLAUDE.md, «Qué NO es»):
aquí solo queda la regla de las áreas, con su prueba, porque es distinta de la
ambiental y no se deben confundir:

* Se excluyen únicamente las áreas SIN MUNICIPIO definido (litigio de límites)
  y se recalculan las proporciones entre los municipios.
* El suelo urbano NO se excluye: los municipios sí son beneficiarios.
"""
from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal
from fractions import Fraction

from motor.tse_calculator import REQUIERE_REVISION, RequiereRevision, TseCalculatorError, a_fraccion


def proporciones_municipales(areas: Iterable[tuple[str | None, Decimal]]) -> dict[str, Fraction]:
    """(municipio, hectáreas) → municipio → razón exacta (Σ = 1). Municipio None = área
    sin municipio definido: no entra al denominador."""
    validas: dict[str, Fraction] = {}
    for municipio, ha in areas:
        if a_fraccion(ha) < 0:
            raise TseCalculatorError(f"Área negativa: {municipio}.")
        if municipio is not None:
            validas[municipio] = validas.get(municipio, Fraction(0)) + a_fraccion(ha)
    total = sum(validas.values(), Fraction(0))
    if total <= 0:
        raise RequiereRevision(f"{REQUIERE_REVISION}: ningún municipio definido tiene área.")
    return {m: ha / total for m, ha in validas.items()}
