"""
Tipo y alerta de la fila «Autoridad ambiental urbana o área en litigio» en las
delimitaciones del IGAC del 11-11-2026 (clasificación de Jorge, 2026-12-15).

El IGAC usa un solo rótulo para situaciones distintas. El tipo solo explica por
qué no participa; no cambia el cálculo. Las alertas son informativas: no
retienen dinero. Una fila que no está aquí queda «por aclarar».
"""
CLASIFICACION = {
    # radicado: (tipo, alerta)
    "2420SGEO-2026-0001202-EE": (   # PCH La Ayurá (autoridad urbana: AMVA)
        "urbana", "Confirmar con el IGAC unas 261 ha de esta área que parecen estar en El Retiro."),
    "2420SGEO-2026-0001208-EE": (   # Minicentral Manantiales
        "por_aclarar", "El área es páramo y no cuadra con suelo urbano: pedir aclaración al IGAC."),
    "2400DGIG-2026-0000630-EE": (   # Betania: «Area En Litigio Cauca - Huila»
        "litigio", "Litigio de límites Cauca - Huila."),
}


def clasificar(radicado: str) -> tuple[str, str | None]:
    return CLASIFICACION.get(radicado.strip(), ("por_aclarar", None))
