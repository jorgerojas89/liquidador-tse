# CLAUDE.md — Liquidador TSE

> Reglas **vigentes**. El porqué de cada decisión, con fecha, está en
> `docs/decisiones.md`: léelo antes de cambiar algo que aquí parezca raro.
> Este archivo se carga en cada sesión: mantenerlo corto (ver «Mantenimiento»).

## Qué es

Herramienta **interna de la ONVS** (Minambiente) que hace dos cosas y nada más:

1. **Establecer porcentajes.** De cada **delimitación del IGAC** (no se llaman
   certificaciones ni oficios) sale la participación de cada autoridad ambiental
   (CAR o Parques Nacionales) en cada proyecto hidroeléctrico.
2. **Liquidar el mes.** Con la generación de XM calcula el valor a transferir a
   cada autoridad.

Versión actual: **1.0** (2026-12-15). Esquema de la base: **v7**.

## Qué NO es

- **Sin geovisor, mapa ni cartografía.** Cero geometría en el repositorio.
- **Sin usuarios, roles ni login.** La usa una persona de la ONVS.
- **Sin extracción automática del PDF.** Las cifras se digitan y el PDF se
  adjunta. (`herramientas/precarga_delimitaciones.py` fue una precarga única,
  aparte de la app.)
- Sin simulador, dashboard de indicadores, 3 % de municipios ni conexión en
  línea a XM o a la CREG. Sin Docker, Node ni PostgreSQL.
- Sin vista pública **en esta app**. La 2.0 será una web de consulta aparte:
  decidida, **sin construir** hasta el visto bueno de Jorge.

Única excepción a «sin simulador»: la pantalla de **Proyecciones**.
Si algo de esta lista aparece en una petición, pregunta antes de construirlo.

## Cadena de cálculo

```
ventas_brutas = generación_kWh (XM) × TVB_$/kWh (CREG, año del periodo)
bolsa_CAR_PNN = 3 % × ventas_brutas      (mitad del 6 % del art. 45, Ley 99/1993)
monto_i       = bolsa_CAR_PNN × pct_i    (pct_i: Decreto 800 de 2026)
```

- **Fórmula 1** (sin S2): `pct_i = S1_i / S1_T`
- **Fórmula 2** (con S2): `pct_i = (1 − α)·(S1_i / S1_T) + α·(S2_i / S2_T)`, α = 0,5228

La fórmula la decide lo que trae la delimitación, no la aplicación. S1_T y S2_T
suman **solo las filas de CAR y Parques**, no el total del IGAC.

## Reglas obligatorias

El código las cita por número: **no renumerar**.

1. **La aplicación no mide; divide.** Las hectáreas (o los %) se digitan. Nada
   sale de geometría, y S2_i no se deduce sumando hectáreas sueltas.
2. **Sin delimitación vigente no se liquida.** Nunca partes iguales ni
   estimaciones. Un dato ausente es `NULL`, no cero. **Mes parcial:** si la
   delimitación empieza a regir después del día 1, se liquida desde ese día
   (incluido) hasta el último, con la generación por día.
3. **Confirmación explícita.** Queda en `borrador` hasta confirmarla contra el
   PDF; solo las `vigente` liquidan. Una nueva reemplaza a la anterior desde su
   vigencia; nunca se borra.
4. **Validaciones antes de confirmar** (`motor/delimitacion.py`). Σ razones = 1
   exacto; hectáreas > 0 o N/A (un cero digitado no se acepta); S2_i ≥ S1_i
   (N/A = 0); columna S2 presente o ausente; Σ filas = total declarado; páramo ⇒
   trae S2, sin páramo ⇒ S2_i = S1_i; autoridad en el maestro (o
   `NO_ATRIBUIBLE`); proyecto enlazado a una central de XM; fecha de vigencia no
   anterior al documento; PDF adjunto. Si no cuadra se muestra la diferencia: la
   app no ajusta sola.
5. **Precisión.** `Decimal` o `Fraction` siempre, `float` nunca. Se calcula con
   la **fracción exacta** de hectáreas; el % con 5 decimales es solo referencia.
   El dinero va con **5 decimales y sin asignar residuos** a nadie: si la suma
   difiere de la bolsa en la última cifra, se informa.
6. **α, 6 % y 3 % centralizados** en `motor/parametros.py`. No se editan en la app.
7. **Trazabilidad.** Cada liquidación guarda el SHA-256 del archivo de XM, la TVB
   y su año, el identificador y hash del PDF, las hectáreas y los % usados.
   Recalcular crea una versión nueva, no pisa la anterior.
8. **Explicabilidad.** Cada monto se despliega paso a paso, con su cita normativa.
9. **Umbral del art. 45.** Solo empresas con potencia instalada total
   > 10.000 kW: por **empresa**, no por central.
10. **El motor corre solo.** `motor/` no importa base de datos ni interfaz.
11. **Datos reales o marcados.** Si falta un insumo, decirlo y usar datos
    sintéticos rotulados. Nunca inventar cifras presentándolas como reales.
12. **Idioma.** Español colombiano en todo lo que ve el usuario.
13. **Versiones de XM.** Se guardan todas (TX1…TX5, TXF). **Solo la TXF da una
    liquidación oficial**; con las demás es `preliminar` y así se rotula. Una TXF
    incompleta no tapa a una preliminar que cubre el mes entero.

## Criterios que suelen confundir

- **Área no atribuible** («Autoridad ambiental urbana o área en litigio»,
  `NO_ATRIBUIBLE`): no participa en el reparto; CAR y Parques reciben el 100 % y
  nada queda retenido. La fila se conserva con 0 % y $ 0. Prohibido repartirla a
  prorrata o dividir por (1 − % excluido). Si S1_T o S2_T queda en 0 y la fórmula
  lo necesita: sin monto, «Requiere revisión jurídica y del IGAC».
- **Central compartida:** GUATRON (Guadalupe III, IV y Troneras) y PAJARITO
  (I y II) son un solo código en XM. Se liquida **una vez por central**, solo si
  sus delimitaciones reparten igual y todas rigen el periodo.
- **Sin generación ≠ sin dato.** 0 kWh en los días liquidados: $ 0,00 rotulado
  «Sin generación». Central sin fila en todo el mes: «No liquidados», sin monto.
- **Sin monto, nunca cero:** sin central, sin delimitación, sin generación, mes
  incompleto, sin TVB del año, bajo el umbral o sujeción sin determinar.
- **Vigencia:** las 37 delimitaciones rigen desde el **25-11-2026**, hacia
  adelante. La generación anterior es dato histórico. Primer mes: noviembre de
  2026, del 25 al 30. Se liquida un solo tramo por mes.
- **Corregir una confirmada:** se registra otra con el mismo radicado y la misma
  vigencia. De una confirmada solo se ajusta la fecha, nunca las cifras.
- **TVB:** nunca se usa la de otro año.
- **Guardar** crea versión solo de lo que cambió, en una sola transacción. Se
  exporta lo guardado, no lo calculado en pantalla.
- **Proyecciones:** estimación rotulada «ESTIMACIÓN». No guarda en la base ni
  crea liquidaciones, y su TVB sugerida nunca pasa a la tabla `tvb`.

## Pantallas

Cuatro principales, no más: **Delimitaciones**, **Generación XM**,
**Liquidación** y **Exportar**. Aparte, **Parámetros** y **Proyecciones**.

- Estilo solo en `.streamlit/config.toml`, sin CSS propio.
- Tablas siempre con `comun.ver_tabla(comun.tabla(...))`: ordenan por el
  `Decimal` exacto y pintan formato colombiano.
- Estado con `comun.franja` e insignias con ícono **y** texto, nunca solo color.
- Lo que bloquea va visible; lo informativo, en `help=` o desplegables.

## Estructura

Python 3.12 · SQLite · Streamlit · openpyxl · reportlab · pytest.

```
motor/         cálculo puro: delimitacion, liquidacion, proyeccion, parametros
datos/         base (repositorio, esquema.sql), lectura de XM y CREG, liquidar_mes, exportar
app.py paginas/   Streamlit (comun.py = piezas compartidas)
herramientas/  precarga única
tests/
docs/          decisiones.md, revisiones e historico/
insumos/       archivos fuente; a Git solo van los README y los CSV
almacen/       liquidador.db y PDF adjuntos; NUNCA va a Git
```

## Comandos

```
python -m pytest -q          # 174 pruebas; 4 se omiten si faltan los Excel de insumos/
streamlit run app.py         # app con la base real
```

Para probar cambios, usar una copia de la base: `Ver antes de publicar.command`
(puerto 8502) o la variable `LIQUIDADOR_BD`. Nunca probar contra
`almacen/liquidador.db`.

## Git: el repositorio es PÚBLICO

`github.com/jorgerojas89/liquidador-tse`. Antes de cada commit, `git status`:

- **No suben:** `almacen/`, los PDF, Excel y documentos de `insumos/` (hay
  borradores no publicados en `normativa/`) ni `docs/privado/`.
- **Nada del servidor** (nombres de equipo, red, accesos) en archivos públicos:
  va en `docs/privado/`. Si existe `docs/privado/publicacion-web.md`, leerlo
  antes de tocar el servidor o la web 2.0.
- Un cambio por commit, con mensaje en español y las pruebas en verde.
- Solo una sesión de Claude a la vez sobre la carpeta.

## Pendientes

- **IGAC:** PCH La Ayurá (unas 261 ha que parecen de El Retiro) y Minicentral
  Manantiales (es páramo, no suelo urbano).
- **Por confirmar con Jorge:** TXF en septiembre y octubre de 2026 (choca con «la
  firme sale ~3 meses después»), y tratar un día ausente en un mes cubierto como
  «sin generación».
- **Por confirmar con la ONVS:** incluir la eólica en el umbral (hoy no cambia nada).
- **TVB:** la serie CREG y los PPC-CVA de XM difieren en el 4.º–5.º decimal en
  2022-2025. Coinciden en 2026 (192,23886). Definir cuál manda y citar las
  resoluciones CREG.
- Maestro oficial de centrales con capacidad nominal (hoy se aproxima).
- `ParametrosDecreto800.vigente_desde` sigue en «pendiente».

## Mantenimiento de este archivo

- Aquí solo va lo **vigente**. Si una decisión cambia, se **reemplaza** la regla
  y el porqué, con fecha, se agrega a `docs/decisiones.md`.
- Los fallos corregidos se explican en el commit, no aquí.
- Si pasa de unos 12 KB, es hora de recortarlo.
