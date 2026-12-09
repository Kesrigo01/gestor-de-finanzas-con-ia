# Arquitectura del MVP

Base: [requisitos](requisitos.md). Decisión: [ADR 0001](adr/0001-arquitectura-mvp.md). Fecha: 2026-12-02.

## 1. Stack

Un monolito modular en Python y una base de datos, en dos contenedores. Un solo lenguaje de servidor. La interfaz React se compila con Vite solo al construir; Node no entra en la imagen final (ADR 0002).

| Capa | Elección |
|---|---|
| API y web | Python 3.14, FastAPI, Pydantic, Uvicorn |
| Interfaz | React 19, TypeScript 6, Vite 8, Tailwind 4, react-router, motion, lucide-react. Compilado en `interfaz/dist` y servido por FastAPI; consume la API JSON |
| Datos | PostgreSQL 17, SQLAlchemy 2 (síncrono), psycopg 3, Alembic |
| IA | SDK oficial `anthropic`, modelo `claude-haiku-5-5`, tras la interfaz `ProveedorIA` |
| Ejecución | Docker Compose: `app` y `db`. Sin colas, Redis ni workers |
| Pruebas | pytest, PostgreSQL efímero, Playwright para Python; vitest y Playwright (E2E) para la interfaz |

Versiones exactas se fijan en el lockfile al implementar. Las llamadas de IA usan endpoints síncronos (`def`), que FastAPI ejecuta en su pool de hilos.

## 2. Componentes

```mermaid
flowchart LR
  N[Navegador] -->|127.0.0.1:8000| W[Web y API FastAPI]
  W -->|sirve interfaz/dist| F[Interfaz React]
  F -->|API JSON| W
  W --> I[Importación CSV]
  W --> M[Movimientos y presupuestos]
  W --> C[Clasificación]
  W --> R[Resúmenes y consejos]
  W --> P[Predicción]
  I --> DB[(PostgreSQL)]
  M --> DB
  C --> DB
  R --> DB
  P --> DB
  C --> G[Servicio IA: saneador, caché, tope, validador]
  R --> G
  G --> DB
  G -->|HTTPS, datos mínimos| H[API de Claude Haiku]
```

Cada módulo separa `rutas` → `servicio`; el acceso a datos va en el servicio, sin capa de repositorio. Solo el módulo `ia` importa el SDK. La predicción no usa IA. Toda consulta filtra por `usuario_id`.

## 3. Modelo de datos

```mermaid
erDiagram
  usuarios ||--o{ cuentas : tiene
  usuarios ||--o{ categorias : define
  usuarios ||--o{ perfiles_csv : configura
  cuentas ||--o{ transacciones : contiene
  categorias |o--o{ transacciones : clasifica
  categorias ||--o{ reglas_clasificacion : asigna
  categorias ||--o{ presupuestos : limita
  cuentas ||--o{ importaciones : recibe
  perfiles_csv ||--o{ importaciones : interpreta
  importaciones ||--o{ importacion_filas : prepara
  importaciones |o--o{ transacciones : crea
  usuarios ||--o{ resumenes : recibe
  usuarios ||--o{ consejos : recibe
  usuarios ||--o{ predicciones : recibe
  usuarios ||--o{ respuestas_ia : guarda
  usuarios ||--o{ consumo_ia : genera
  consumo_ia_mensual ||--o{ consumo_ia : acumula
```

### Convenciones

- Salvo indicación, cada tabla tiene `id uuid PK DEFAULT gen_random_uuid()`, `usuario_id uuid NOT NULL` FK a `usuarios`, `creado_en` y `actualizado_en timestamptz NOT NULL DEFAULT now()`.
- Toda tabla referida por otra de usuario tiene `UNIQUE (usuario_id, id)`. Las FK entre ellas son compuestas `(usuario_id, x_id)`, para impedir cruces entre usuarios. Borrado `RESTRICT` por defecto.
- Dinero: `numeric(18,2)`, `Decimal` en Python y cadena en JSON (`"-45000.00"`). El navegador formatea con `Intl`; nunca suma. Convertir a número solo se permite para dibujar.
- Moneda `char(3)` en la cuenta. El MVP solo acepta `COP` (`CHECK`); los cálculos no mezclan monedas.
- `fecha` es `date`, entre 2000-01-01 y 2100-12-31: los movimientos rechazan otras fechas y la importación la marca `fecha_fuera_de_rango`. El mes se guarda como `date` con `CHECK` de día 1; en la API (`AAAA-MM`) también va de 2000 a 2100. Zona: `America/Bogota`.
- Importe con signo: negativo sale, positivo entra. Gasto neto = `-SUM(importe)` con `tipo='gasto'` (un reembolso es gasto positivo). Ingreso = `SUM` con `tipo='ingreso'`. Las transferencias, incluido el pago de tarjeta, no cuentan. Balance = ingreso − gasto.
- Todos los cálculos excluyen `anulada_en IS NOT NULL`.

### Tablas

| Tabla | Columnas propias | Claves, restricciones e índices |
|---|---|---|
| `usuarios` (sin `usuario_id`) | `nombre varchar(80)`, `zona_horaria varchar(50)`, `palabras_ocultar text[]` | Semilla: un usuario local |
| `cuentas` | `nombre varchar(80)`, `tipo varchar(20)` (`ahorros`, `corriente`, `tarjeta`, `efectivo`, `otra`), `moneda char(3)`, `activa bool`. Sin número de cuenta | `UNIQUE(usuario_id,nombre)` |
| `categorias` | `nombre varchar(60)`, `naturaleza varchar(10)` (`gasto`, `ingreso`), `activa bool` | `UNIQUE(usuario_id,naturaleza,nombre)` |
| `transacciones` | `cuenta_id uuid`, `categoria_id uuid NULL`, `importacion_id uuid NULL`, `fecha date`, `importe numeric(18,2)`, `tipo varchar(15)` (`gasto`, `ingreso`, `transferencia`), `descripcion varchar(300)`, `comercio_normalizado varchar(160)`, `origen varchar(10)` (`manual`, `csv`), `origen_categoria varchar(10)` (`manual`, `regla`, `ia`, `ninguno`), `confianza numeric(4,3) NULL`, `regla_id uuid NULL`, `categoria_sugerida_id uuid NULL`, `confianza_sugerida numeric(4,3) NULL`, `huella char(64) NULL`, `ocurrencia int NULL`, `anulada_en timestamptz NULL` | FK compuestas a cuenta, categorías, regla e importación. `CHECK(importe<>0)`; confianzas 0–1; huella y ocurrencia ambas nulas o ambas con valor. `UNIQUE(cuenta_id,huella,ocurrencia)`. Índices `(usuario_id,fecha DESC,id)`, `(usuario_id,categoria_id,fecha)`, `(usuario_id,comercio_normalizado)`, `(cuenta_id,fecha,importe)` |
| `reglas_clasificacion` | `categoria_id uuid`, `naturaleza varchar(10)`, `tipo_patron varchar(10)` (`exacto`, `prefijo`, `contiene`), `patron varchar(160)`, `prioridad int`, `origen varchar(12)` (`usuario`, `correccion`), `activa bool` | `UNIQUE(usuario_id,naturaleza,tipo_patron,patron)`; índice `(usuario_id,activa,prioridad)` |
| `presupuestos` | `categoria_id uuid`, `mes date`, `importe numeric(18,2)` | `CHECK(importe>=0)`; `UNIQUE(usuario_id,categoria_id,mes)` |
| `perfiles_csv` | `nombre varchar(80)`, `version int`, `configuracion jsonb`, `activo bool` | `UNIQUE(usuario_id,nombre,version)`. Versiones inmutables: editar crea otra |
| `importaciones` | `cuenta_id uuid`, `perfil_id uuid`, `archivo_sha256 char(64)`, `estado varchar(15)` (`previa`, `confirmada`, `descartada`), `total int`, `nuevas int`, `duplicadas int`, `errores int`, `expira_en timestamptz`, `confirmada_en timestamptz NULL` | Único parcial `(cuenta_id,archivo_sha256) WHERE estado='confirmada'`; índice `(estado,expira_en)` |
| `importacion_filas` | `importacion_id uuid`, `numero int`, `fecha date NULL`, `importe numeric(18,2) NULL`, `tipo varchar(15) NULL`, `descripcion varchar(300) NULL`, `huella char(64) NULL`, `ocurrencia int NULL`, `estado varchar(20)` (`nueva`, `duplicada`, `posible_duplicada`, `error`), `accion varchar(15)` (`importar`, `omitir`, `vincular`; NULL = posible duplicada sin decidir), `transaccion_candidata_id uuid NULL`, `enviar_ia bool`, `error_codigo varchar(40) NULL` | `UNIQUE(importacion_id,numero)`; FK con `CASCADE`. Se borran al confirmar, descartar o vencer |
| `resumenes` | `mes date`, `datos jsonb`, `datos_hash char(64)`, `plantilla text`, `texto text`, `origen varchar(10)` (`ia`, `plantilla`), `respuesta_ia_id uuid NULL`, `ia_estado varchar(20) NULL` | `UNIQUE(usuario_id,mes)` |
| `consejos` | `mes date`, `regla varchar(40)` (una de las cuatro reglas), `plantilla text`, `clave varchar(160)`, `evidencia jsonb`, `evidencia_hash char(64)`, `texto text`, `origen varchar(10)`, `estado varchar(12)` (`activo`, `descartado`, `obsoleto`), `respuesta_ia_id uuid NULL` | `UNIQUE(usuario_id,mes,regla,clave)` |
| `predicciones` | `mes date`, `ambito varchar(15)` (`total`, `categoria`, `sin_categoria`), `categoria_id uuid NULL` (nulo en `total` y `sin_categoria`), `metodo varchar(30)`, `valor numeric(18,2) NULL`, `minimo numeric(18,2) NULL`, `maximo numeric(18,2) NULL`, `meses_historia int`, `advertencias jsonb`, `mae_modelo numeric(18,2) NULL`, `mae_base numeric(18,2) NULL`, `datos_hash char(64)`, `detalle jsonb` | `UNIQUE NULLS NOT DISTINCT(usuario_id,mes,ambito,categoria_id)`; `CHECK` de coherencia entre ámbito y categoría, cifras no negativas y `mínimo ≤ valor ≤ máximo` |
| `respuestas_ia` | `proposito varchar(20)`, `clave char(64)`, `modelo varchar(60)`, `version_prompt varchar(20)`, `respuesta jsonb` (validada) | `UNIQUE(usuario_id,clave)`. No guarda el prompt |
| `consumo_ia_mensual` (sin `id` ni `usuario_id`) | `mes date PK`, `reservado_usd numeric(12,8)`, `gastado_usd numeric(12,8)` | Ambos `>=0`. Tope global de la instalación; la fila serializa reservas |
| `consumo_ia` | `mes date` FK, `proposito varchar(20)`, `modelo varchar(60)`, `version_prompt varchar(20)`, `estado varchar(12)` (`reservado`, `completado`, `fallido`, `incierto`), `reserva_usd numeric(12,8)`, `costo_usd numeric(12,8) NULL`, `precio_entrada numeric(12,6)`, `precio_salida numeric(12,6)`, `tokens_entrada int NULL`, `tokens_salida int NULL`, `id_solicitud varchar(100) NULL`, `error_codigo varchar(40) NULL` | Índices `(usuario_id,mes)` y `(estado,creado_en)` |

Semilla idempotente: un usuario y categorías básicas. Los nombres son editables.

## 4. API

Prefijo `/api/v1`. JSON salvo la carga CSV. Errores `application/problem+json` con `codigo`, sin datos financieros. Listas con cursor (`limite` 50, máximo 200). Un recurso ajeno devuelve 404. Una transacción por petición: se confirma antes de enviar la respuesta (sesión con `scope="function"`).

| Método y ruta | Uso |
|---|---|
| `GET /salud` | API y base de datos; no prueba la IA |
| `GET, POST /cuentas`; `PATCH /cuentas/{id}` | Listar, crear, editar o desactivar |
| `GET, POST /categorias`; `PATCH /categorias/{id}` | Ídem |
| `GET, POST /transacciones` | Filtros `desde`, `hasta`, `cuenta_id`, `categoria_id`, `tipo`, `texto`, `sin_categoria`, `incluir_anuladas`, `con_sugerencia` |
| `PATCH, DELETE /transacciones/{id}` | Editar, o anular (lógico). Cambiar categoría acepta `recordar` (por defecto `true`; con `true` crea o actualiza la regla exacta) |
| `GET, POST /perfiles-csv`; `PUT /perfiles-csv/{id}` | Mapeos; `PUT` crea versión |
| `POST /perfiles-csv/inspeccionar` | Multipart: devuelve columnas y 10 filas, sin guardar |
| `POST /importaciones` | Multipart `cuenta_id`, `perfil_id`, `archivo`: crea previa (201) |
| `GET /importaciones/{id}`; `GET /importaciones/{id}/filas` | Estado y filas; cada fila lleva `candidata` y, si la IA está habilitada, `texto_ia` |
| `PATCH /importaciones/{id}/filas/{numero}` | Acción y `enviar_ia` |
| `POST /importaciones/{id}/confirmar`; `DELETE /importaciones/{id}` | Confirmar (idempotente), descartar. Confirmar acepta `textos_ia` y `categorias_ia` aprobados; sin ellos no se envía nada. El resultado de la clasificación va en la cabecera `X-Clasificacion` |
| `GET, POST /reglas`; `PATCH, DELETE /reglas/{id}` | Reglas |
| `POST /clasificacion/previa` | IDs (máx. 500): textos saneados exactos y nombres de categoría que se enviarían. `ia_estado` null = envío permitido; `deshabilitada`, `tope_agotado` o `bloqueada` = no se envía |
| `POST /clasificacion/ejecutar` | IDs (máx. 500), `usar_ia`. Con `usar_ia`, son obligatorios `textos` y `categorias` aprobados en la previa (listas vacías = no enviar). Devuelve conteos (incluido `textos_omitidos`) y `ia_estado`. Las casillas vienen desmarcadas |
| `GET /clasificacion/categorias-envio` | Nombres de categoría que podrían salir a la IA, y cuántos se excluyen |
| `GET, PUT /ajustes/privacidad` | `palabras_ocultar` (máx. 100, 2–60 caracteres): no salen a la IA; se borran de los textos y excluyen categorías |
| `POST /transacciones/{id}/sugerencia/aceptar` | Convierte la sugerencia en corrección manual |
| `GET /presupuestos?mes=`; `PUT /presupuestos/{categoria_id}/{mes}` | Leer, crear o reemplazar |
| `GET /dashboard?mes=` | Totales, categorías, presupuesto, comparación y reparto por categoría (`distribucion`) |
| `GET /graficos/evolucion?desde=&hasta=`; `GET /graficos/real-vs-previsto?desde=&hasta=` | Series mensuales. `desde` y `hasta` son opcionales (por defecto, 12 meses hasta el actual); máximo 36 meses. Evolución incluye `promedios` (nulos si ningún mes cumple; un mes con solo transferencias no cuenta). Real frente a previsto muestra el gasto real y el total previsto congelado con su rango (`previsto_estado` `disponible` o `no_disponible`; solo los meses que ya empezaron tienen previsto) y no compara con presupuesto |
| `GET /graficos/calendario?mes=` | Mes en cuadrícula: por día, gasto neto, número de movimientos y nivel (0–4) |
| `GET /resumenes/{mes}`; `POST /resumenes/{mes}/previa`; `POST /resumenes/{mes}/generar` | Leer (`sin_generar`, `vigente` o `desactualizado`; nunca llama a la IA); previa con la entrada exacta y su `huella`; generar (`usar_ia` exige las `aprobadas` de la previa; 409 `aprobacion_invalida` si no coinciden, 409 `mes_sin_datos`) |
| `GET /consejos?mes=`; `POST /consejos/{mes}/previa`; `POST /consejos/{mes}/generar`; `PATCH /consejos/{id}` | Leer (`no_disponible` si el mes no terminó), previa, generar (409 `mes_incompleto`), descartar o restaurar (409 si está obsoleto) |
| `GET /predicciones/{mes}`; `POST /predicciones/{mes}/generar` | Leer (`sin_generar`, `vigente`, `desactualizado` o `congelado`; nunca escribe) y generar; solo el mes siguiente al actual (409 `mes_no_permitido`) |
| `GET /ia/consumo?mes=` | Tope, gastado, reservado, disponible y estado |

`mes` en la API es `AAAA-MM`. La IA agotada o caída no produce error: 200 con `ia_estado` (`usada`, `cache`, `deshabilitada`, `tope_agotado`, `no_disponible`, `respuesta_invalida`) y resultado alternativo.

## 5. Importación CSV

El formato del banco es desconocido; no se incluye ningún perfil predefinido. El usuario crea uno en un asistente a partir de su archivo. La configuración se valida con Pydantic:

| Campo | Valores |
|---|---|
| `codificacion`, `delimitador`, `comillas` | `utf-8-sig`, `cp1252` o `latin-1`; carácter. Sugeridos y confirmados por el usuario |
| `filas_omitir`, `tiene_encabezado` | Entero ≥0; booleano |
| `columnas` | Por nombre o índice: `fecha`, `descripcion` obligatorias; `referencia` opcional |
| `formato_fecha` | Formato `strptime` explícito; no se adivina día/mes |
| `separador_decimal`, `separador_miles` | Explícitos y distintos; miles puede ser nulo |
| `modo_importe` | `con_signo` (columna, `invertir_signo`), `debito_credito` (dos columnas) o `importe_indicador` (columna, indicador y valores de débito y crédito) |
| `referencia_unica` | `false` por defecto; solo `true` si el usuario lo confirma |
| `patrones_transferencia` | Textos literales opcionales |

Columnas no mapeadas se descartan.

1. Límites: 5 MB, 10 000 filas, 300 caracteres por descripción. Se lee en memoria; el archivo no se guarda y su nombre no se usa.
2. Validar y mapear. Cada fila inválida lleva código de error. Tipo inicial: transferencia si coincide un patrón; si no, por signo. El usuario puede corregirlo después.
3. Detectar duplicados y crear la previa, válida 24 h. Las vencidas se purgan al arrancar y al crear otra: pasan a `descartada`. Operar sobre una previa vencida responde 410; una descartada por el usuario responde 409 mientras no venza.
4. La previa muestra conteos, errores, duplicados y los textos saneados que irían a IA; se puede excluir cada uno.
5. Confirmar bloquea importación y cuenta (`FOR UPDATE`), recalcula duplicados, inserta en una transacción y borra filas temporales. `nuevas` pasa a contar las importadas y `duplicadas` las no importadas (duplicadas, omitidas y vinculadas). Las filas con error se omiten solo tras aceptación explícita. Repetir devuelve el mismo resultado.
6. Después del commit se aplican reglas y, si está habilitada, IA. Un fallo aquí no deshace la importación.

### Deduplicación

- Archivo: SHA-256 igual ya confirmado en esa cuenta devuelve 409.
- Huella: SHA-256 de JSON canónico `[versión, cuenta_id, fecha, importe, descripcion_original_normalizada, referencia]`. La versión es la del algoritmo de huella, no la del perfil: con otra versión de perfil, las filas ya importadas salen como duplicadas (un archivo idéntico ya confirmado se rechaza antes, con 409). Con `referencia_unica` y referencia presente: `[versión, cuenta_id, "ref", referencia]`. Normalizar: Unicode NFKC, mayúsculas, espacios colapsados; no quitar dígitos.
- `ocurrencia`: orden 1..n de cada huella repetida dentro del archivo (con referencia única, siempre 1 y las repeticiones son duplicadas). La fila es duplicada si ya existe `(cuenta, huella, ocurrencia)`. Así, dos compras iguales se conservan y los archivos solapados no duplican.
- Si dos exportaciones parciales traen cada una solo una de dos compras idénticas, la segunda se marca duplicada; el usuario puede elegir `importar` y recibe ocurrencia `max+1`.
- Posible duplicado: misma cuenta e importe, fecha ±3 días, contra movimientos manuales, o CSV importados con otro perfil o versión. Requiere decidir `importar`, `omitir` o `vincular`; hasta entonces `accion` es NULL y confirmar responde 409 `decision_pendiente`. Vincular solo aplica a manuales sin huella: les asigna la huella y conserva sus datos.
- La huella no cambia al editar. Anular la conserva: reimportar no revive el movimiento. La restricción única es la garantía final ante concurrencia.

## 6. Clasificación

Solo gastos e ingresos no anulados. La primera coincidencia gana:

1. Categoría manual: nunca se sobrescribe.
2. Regla activa de la misma naturaleza: `correccion` antes que `usuario`; luego exacto, prefijo, contiene; luego prioridad menor, patrón más largo e ID. Confianza: exacto 1.000, prefijo 0.950, contiene 0.900.
3. Respuesta guardada de IA por ítem: clave de texto saneado, naturaleza y nombres de categoría (si cambian las categorías, la caché no sirve).
4. IA, en lotes de hasta 20 comercios distintos, solo con textos y categorías aprobados.
5. Sin categoría.

`comercio_normalizado`: mayúsculas sin acentos, espacios colapsados, secuencias de 4+ dígitos eliminadas. Es clave de clasificación; no sirve para deduplicar.

La IA recibe códigos temporales `T1…`, texto saneado, naturaleza y categorías con códigos `C1…`. Devuelve `[{item, categoria|null, confianza: alta|media|baja}]`, guardada como 0.900, 0.700 y 0.400. Se valida que estén todos los ítems una vez, los códigos existan y la naturaleza coincida. Con 0.700 o más se asigna; con menos queda como sugerencia. La confianza es heurística, no una probabilidad calibrada.

Una corrección guarda `manual`, confianza 1 y, con `recordar`, crea o actualiza una regla exacta; se aplica a futuros y a pendientes sin categoría. Cambiar un movimiento ya clasificado por regla o IA exige reclasificar explícitamente.

**Envío a la IA (t4).** Solo sale lo que el usuario aprobó en la previa (`textos`/`textos_ia` y `categorias`/`categorias_ia`). Un grupo se envía solo si su texto y todas las categorías que lo acompañan están aprobados; sin aprobación no sale nada. Límites: 500 IDs y 500 textos en `ejecutar`, 10 000 textos en `confirmar`; 200 categorías. Las categorías con palabra oculta, correo, URL o 4+ dígitos no se envían. Un movimiento solo se envía si no lo resuelve una regla.

Flujo de `ejecutar` (y de la confirmación de importación):
1. Transacción corta con bloqueo por usuario (`pg_advisory_xact_lock`, antes que las filas de movimientos): reglas y caché.
2. Llamadas a la IA sin transacción abierta. Antes de cada lote y reintento se releen palabras ocultas y categorías y se repite la comprobación. Plazo de 75 s por lote y 180 s para toda la operación (`IA_TIMEOUT_OPERACION_SEGUNDOS`); `tope_agotado`, `no_disponible` o `deshabilitada` detienen los lotes restantes.
3. Lo pagado se guarda en la caché y se confirma antes de aplicarlo.
4. Se aplica bajo bloqueo, revalidando cada movimiento: no anulado, no manual, misma naturaleza y mismo texto saneado, categoría activa y de esa naturaleza, y ninguna regla activa que coincida ahora (la regla gana a la IA).

La previa responde `ia_estado` `bloqueada` (sobrecosto) o `tope_agotado` sin lotes. Con IA deshabilitada, `ejecutar` responde `deshabilitada`.

## 7. Resumen y consejos

**Resumen.** SQL produce ingreso, gasto, balance, totales por categoría (incluida «Sin categoría») y diferencia con el mes anterior. Porcentaje nulo si la base es cero o negativa. Un mes en curso se marca parcial y se compara con el mes anterior completo, indicándolo.

La IA no recibe importes: recibe hechos cualitativos (sube, baja, estable; orden) y marcadores permitidos, como `{{gasto_total}}` o `{{cat_1_total}}`. Devuelve plantillas JSON. El código rechaza marcadores desconocidos, dígitos, `%` y numerales en palabras (lista configurada), sustituye valores desde `datos` y escapa el HTML. Se exigen los marcadores obligatorios. Con fallo se usa una plantilla local. `datos` y `datos_hash` permiten marcar el texto como desactualizado cuando cambian los movimientos; `GET` nunca llama a la IA.

**Consejos.** Solo meses completos. Umbrales configurables por archivo:

| Regla | Condición inicial |
|---|---|
| `exceso_categoria` | Gasto ≥120 % del promedio de los 3 meses previos y diferencia ≥50 000 COP |
| `presupuesto_superado` | Gasto > presupuesto |
| `suscripcion` | ≥3 cargos del comercio, separados 25–35 días, cada uno a ±10 % de la mediana |
| `subida_recurrente` | ≥3 cargos previos a 25–35 días, estables como arriba, y el último ≥10 % sobre su mediana |

`evidencia` guarda periodo, valores, fórmula, umbral e IDs de transacciones. La interfaz la muestra siempre. La IA explica con los mismos marcadores y validación; sin IA hay plantilla. Al regenerar, los que ya no aplican pasan a `obsoleto`; un descartado sigue así mientras no cambie su evidencia.

**Implementación (t5).** Los umbrales y la lista de numerales viven en `app/umbrales.toml` (otro archivo con `UMBRALES_ARCHIVO`); un archivo inválido impide arrancar. Precisiones sobre las reglas: `exceso_categoria` exige los 3 meses previos con datos (el promedio cuenta como cero el mes en que la categoría no tuvo gasto), un promedio positivo y compara con el promedio redondeado a centavos que muestra la evidencia; `suscripcion` y `subida_recurrente` buscan cargos del mismo `comercio_normalizado` en los 6 meses previos, con el último cargo dentro del mes y el tramo final estable más largo; si hay subida no se emite además suscripción. «Sin categoría» no entra en `exceso_categoria` (no hay categoría que aconsejar sobre ella). «Estable» en el resumen = variación menor del 2 % (el porcentaje ya redondeado a un decimal: 1,96 % llega como 2,0 y es «sube»). El hash de la evidencia ignora los nombres (renombrar no revive un descartado); un descartado que ya no aplica sigue descartado. Como máximo 12 consejos por mes y 6 llamadas de IA por generación (entradas iguales comparten una; el resto usa plantilla); el límite cuenta llamadas, y cada una puede llevar su reintento propio (§9). Un `generar` con IA toma un bloqueo asesor por usuario, mes y propósito en una conexión propia (sin transacción abierta); otro simultáneo responde 409 `generacion_en_curso`. Lo guardado se recalcula bajo el bloqueo por usuario, tras la llamada a la IA. Con la IA `bloqueada` (sobrecosto) `generar` responde 200 con `ia_estado` `bloqueada` y plantillas locales.

**Validación de textos de la IA (t5).** La prosa admite solo letras latinas (Latin básico, Latin-1 y Latin Extendido-A), espacios y puntuación básica; se rechazan cualquier carácter numérico Unicode (`isnumeric`), numerales romanos y los numerales en palabras de `umbrales.toml` (plurales, múltiplos, fracciones y ordinales). Además, un verbo de cambio narrativo (subió, bajó, aumentó, disminuyó…) que contradice el hecho de su sujeto (gasto, ingreso o categoría) descarta el texto y se usa la plantilla local.

**Aprobación de la IA (t5).** La previa (`POST .../previa`) devuelve la entrada exacta (hechos cualitativos y marcadores) y su `huella`; la IA nunca recibe importes, nombres, fechas ni IDs. `generar` con `usar_ia` solo envía si cada huella fue aprobada y la releída antes de cada envío sigue igual. El texto se guarda con el HTML escapado; la interfaz revierte solo esas cinco entidades y lo muestra como texto.

## 8. Predicción

Cálculo con `Decimal`, sobre gasto neto mensual por categoría; un mes con datos pero sin gasto en la categoría vale cero. Solo meses calendario completos con algún movimiento; los meses sin datos se excluyen y se advierten. Se avisa si el último mes termina más de 5 días antes de fin de mes. «Meses de historia» = meses completos con datos, hasta 24.

| Historia | Método y rango |
|---|---|
| 0 | Sin predicción, con aviso |
| 1–2 | Promedio simple; rango: mínimo y máximo, ampliado al menos ±30 %. Aviso de historia insuficiente |
| 3–11 | Recurrentes (mediana de los 3 últimos cargos) + promedio de 3 meses del resto |
| ≥12 | Suavizado exponencial simple (alfa 0.1 a 0.9, paso 0.1, elegido dentro del entrenamiento) compite con el método anterior y el promedio simple |

Recurrente: comercio con cargos en los 3 últimos meses, separados 25–35 días y a ±10 % de la mediana. Se excluye del «resto». Valor mínimo 0.

Evaluación con origen móvil: entrenar con los primeros *k* meses (k≥3) y predecir el siguiente, sin ver el futuro. Base: promedio simple de toda la historia de entrenamiento. Se elige el menor MAE (empate: base). Con menos de 6 errores no se selecciona el método estadístico. Se guardan ambos MAE y la interfaz los muestra.

Rango con errores: ± percentil 80 de los errores absolutos (posición `ceil(0.8n)`); con menos de 6, ± el máximo. Con 3 meses (0 errores), ± el mayor entre 15 % y (máx−mín)/2. Es un rango empírico, sin garantía de cobertura. El total es la suma de categorías, pero su rango sale de errores del total. El mes objetivo se regenera hasta que empieza; después queda congelado para real frente a previsto.

**Implementación (t6).** `app/modulos/prediccion/metodos.py` es puro (sin base de datos) y `servicio.py` consulta, guarda y responde. Precisiones:

- Historia: meses con algún `gasto` o `ingreso` anteriores al mes en curso (los de solo transferencias no cuentan); como mucho los 24 más recientes. Se predice el mes siguiente al actual, aunque el mes en curso, incompleto, no entre en la historia. Los meses sin datos entre el primero de la historia y el último mes completo se avisan.
- «Sin categoría» es una fila propia (`ambito` `sin_categoria`) y suma al total, que usa `categoria_id` nulo con `ambito` `total`.
- 3–11 meses: manda siempre el método de recurrentes más promedio de 3 meses; la evaluación con MAE se guarda y se muestra, pero solo desde 12 meses se elige entre ese método, el suavizado y el promedio simple (menor MAE a centavos; empate: promedio simple, luego recurrentes). El guarda «menos de 6 errores no se elige el estadístico» está en `seleccionar`; con 12 meses o más siempre hay al menos 9 errores.
- Recurrente: sus 3 últimos cargos caen en los 3 últimos meses de la historia, separados 25–35 días y a ±10 % de su mediana (los umbrales de `suscripcion` de `umbrales.toml`; misma lógica que los consejos, `recurrente_final`). Su mediana va a la categoría del último cargo y todos sus cargos de la ventana salen del «resto» de su propia categoría.
- El suavizado elige alfa por menor MAE a un paso dentro del entrenamiento (empate: el menor alfa). Predicciones y errores se redondean a centavos; los MAE se comparan redondeados.
- Los errores del total, en cada origen, son la suma de las predicciones del método elegido por categoría frente al gasto total real; su MAE base es el del promedio simple del total.
- Reembolsos: con gasto neto negativo toda predicción (promedio simple incluido, también el de la base al evaluar) se recorta a 0. El total es la suma de las categorías ya recortadas; su rango sale de los errores del total y se recorta a mínimo 0, con `mínimo ≤ valor ≤ máximo` siempre (también con la ampliación ±30 % y con menos de 6 errores). En el método de recurrentes, el «resto» negativo cuenta como 0 (un reembolso ajeno no anula un recurrente) y así se guarda en `detalle.resto`.
- `mes` de la API: formato exacto `AAAA-MM` (7 caracteres).
- Avisos y detalle (alfa, recurrentes, resto, número de errores) se guardan en la fila (`advertencias` en la del total) y la API los devuelve ya redactados en español.
- `datos_hash` cubre versión, mes objetivo, historia, series, cargos, avisos y umbrales de recurrencia. `GET` lo recalcula para decir `vigente` o `desactualizado` mientras el mes no empieza; después es `congelado`. `generar` toma un bloqueo asesor por usuario y reemplaza las filas del mes.

## 9. Servicio de IA

### Modelo y contrato

`IA_MODELO=claude-haiku-5-5`. Precio de la API de Claude verificado el 2026-12-02 en un extracto de la documentación oficial: 0,10 USD por millón de tokens de entrada y 0,50 de salida, para prompts de hasta 100 000 tokens. Por encima: 0,50 y 2,50; el sistema no lo permite. Fuentes: [modelos](https://platform.claude.com/docs/en/models/overview), [precios](https://platform.claude.com/docs/en/about-claude/pricing), [salida estructurada](https://platform.claude.com/docs/en/build-with-claude/structured-outputs). Reconfirmar al implementar.

- `output_config.format` con JSON Schema, `thinking` desactivado, sin parámetros de muestreo, herramientas, caché de prompt ni lotes.
- El esquema usa `additionalProperties:false`; los límites de longitud y reglas de negocio los valida Pydantic. Se comprueba `stop_reason`: rechazo o corte por `max_tokens` es respuesta inválida.
- `max_tokens`: 2 000 clasificación, 1 500 resumen, 1 000 consejo. Prompt ≤40 000 bytes UTF-8 incluido el esquema.
- SDK con `max_retries=0`; 30 s por llamada y 75 s por lote (incluye espera y reintento); el transporte limita además el tiempo total del cuerpo de la respuesta. Un reintento propio como máximo (429, 408 o 5xx), con nueva reserva y solo si quedan al menos 1 s. Respuesta inválida no se reintenta. Nunca se cambia a otro proveedor o modelo.

Interfaz: `completar(proposito, entrada_minima, esquema) -> ResultadoIA(estado, datos)`; hay implementaciones `ClaudeHaiku` y `IAFalsa` (pruebas). Clave de caché: SHA-256 de propósito, modelo, versión del prompt y esquema, y entrada saneada; se acota por usuario.

### Tope

`IA_TOPE_USD_MENSUAL=10.00` por defecto, configurable; `0` desactiva. Mes calendario en `America/Bogota`, por fecha de reserva.

1. Consultar caché. Si hay acierto, costo cero.
2. Calcular el máximo: `(bytes_totales + 2 000) × precio_entrada + max_tokens × precio_salida`, por millón y redondeado hacia arriba. Los bytes son una cota conservadora de tokens.
3. En una transacción corta: bloquear la fila mensual; admitir solo si `gastado + reservado + máximo ≤ tope`; crear consumo `reservado`.
4. Llamar fuera de la transacción.
5. Conciliar una sola vez: mover el costo real de `usage` a gastado y liberar la reserva. Registrar también respuestas inválidas cobradas. Errores 503, 529 y otros 4xx o 429 son `fallido` y liberan. Tiempo límite, conexión, 408, 500, 502, 504 y otros 5xx no declarados son `incierto` y cargan la reserva completa.
6. Al arrancar, y antes de reservar, las reservas con más de 10 minutos pasan a `incierto`.

Si el costo real supera la reserva (inesperado), se registra completo, se bloquea la IA ese mes y se muestra alerta. Modelo sin precio configurado: IA deshabilitada. Cambiar el tope exige reiniciar; si queda por debajo de lo gastado, bloquea. Segunda barrera recomendada: límite de gasto en la consola del proveedor, con clave dedicada. El tope local no cubre usos externos de la clave ni impuestos.

Aviso en la interfaz al 80 %. **Al agotarse**: siguen importación, movimientos, reglas, caché, cifras, consejos, gráficos y predicciones; lo ambiguo queda sin categoría y los textos usan plantillas. No hay cola ni gasto automático al cambiar de mes; el usuario reintenta.

Estimación de uso: 25 lotes de clasificación (2 000 tokens de entrada y 1 500 de salida cada uno) más 10 textos (1 500 y 600) cuestan unos 0,03 USD al mes.

### Minimización

- Permitido: comercio saneado, naturaleza, nombres de categorías (clasificación; sin palabras ocultas, correos, URL ni 4+ dígitos) y hechos cualitativos con marcadores (textos).
- Prohibido: nombre del usuario, cuentas, saldos, importes, fechas exactas, referencias, IDs de base de datos, CSV y transacciones completas.
- El saneador quita correos, URL, secuencias de 4+ dígitos (separadas por cualquier puntuación o espacio), tokens con 4+ dígitos y `palabras_ocultar`; elimina caracteres de formato de ancho cero; limita a 80 caracteres. Las palabras ocultas se detectan sin distinguir mayúsculas, acentos, puntuación ni espacios intermedios, y con homógrafos cirílicos y griegos. No detecta iniciales («J. PEREZ») ni variantes fonéticas. No envía transferencias ni textos con patrones locales de pago entre personas. Si queda vacío o ambiguo, no se envía.
- El texto libre puede ocultar nombres que una expresión no reconoce: por eso la previa muestra el texto exacto y permite excluirlo. `IA_HABILITADA=false` por defecto.
- Los movimientos manuales se clasifican con reglas al guardar; con IA solo desde la acción con previa.
- El texto se envía como dato JSON delimitado, se declara no confiable y la respuesta no ejecuta acciones.
- No se guardan prompts ni se registran cuerpos. Revisar la retención del proveedor antes de habilitar.

## 10. Seguridad local

- Cabeceras de caché: la API responde `no-store`; `/static` responde `no-cache` (revalida). Las rutas de la interfaz responden `no-cache` (`index.html` se lee en cada petición); los archivos de `/static/app/assets/` llevan hash y son inmutables.
- Interfaz: las páginas (`/`, `/movimientos`, `/presupuestos`, `/importar`, `/cuentas`, `/categorias`, `/reglas`, `/clasificacion`, `/consejos`, `/ajustes`) sirven el mismo `index.html`; `/nueva/*` redirige con 308 y `/privacidad` a `/ajustes`. Sin `interfaz/dist`, responden 503 con un mensaje claro.
- `app` publica `127.0.0.1:8000:8000`; `db` no publica puertos. Red `datos` interna (app, db) y red `salida` solo para app. Dentro del contenedor, Uvicorn escucha en `0.0.0.0`; el límite es la publicación.
- Sin inicio de sesión en el MVP: se confía en la sesión del sistema operativo. `obtener_usuario_actual` devuelve el usuario local y es el único punto a sustituir. El `usuario_id` nunca viene del cliente. No exponer por túnel ni proxy.
- Contra sitios maliciosos y DNS rebinding: `TrustedHost` (`localhost`, `127.0.0.1`), `Origin` exacto y cabecera `X-App-Request: 1` en toda escritura, CORS deshabilitado.
- CSP `default-src 'self'`, sin scripts en línea; `nosniff`, `frame-ancestors 'none'`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` en la API. Mostrar texto con `textContent` o autoescape.
- `.env` ignorado por git y modo 600; `.env.example` sin valores reales. Variables: `POSTGRES_*`, `DATABASE_URL`, `ANTHROPIC_API_KEY`, `IA_*`. La clave solo llega a `app`.
- Contenedor no root, sistema de archivos de solo lectura con `/tmp` temporal, `no-new-privileges`, sin capacidades. Rol de aplicación sin DDL; migraciones con rol propietario en un servicio Compose de un solo uso.
- SQL parametrizado, límites de carga, logs sin descripciones, importes ni secretos. Documentación OpenAPI solo en desarrollo.
- Disco del portátil cifrado recomendado. Respaldo semanal con `pg_dump` cifrado fuera del repositorio y restauración probada.

## 11. Estructura

```text
compose.yaml  Dockerfile  pyproject.toml  alembic.ini  .env.example
app/
  main.py  config.py  db.py  seguridad.py  umbrales.toml
  modulos/
    cuentas/ categorias/ movimientos/ presupuestos/ importacion/
    clasificacion/ tablero/ resumenes/ consejos/ prediccion/
    ia/            # proveedor, saneador, caché, tope, validador, prompts
  web/
    rutas.py       # sirve interfaz/dist en las URL de la aplicación
interfaz/          # React + TypeScript + Vite (src/, scripts/, pruebas); dist/ al construir
migraciones/
pruebas/
  unitarias/ integracion/ api/ e2e/ datos/   # solo datos sintéticos
docs/
```

## 12. Pruebas

- **Unitarias**: importes y fechas, los tres modos CSV, huella y ocurrencia, precedencia de reglas, saneador, marcadores, reglas de consejos, predicción y límites (0, 1, 2, 3, 11, 12 meses).
- **Integración con PostgreSQL real**: migración desde cero, restricciones, FK entre usuarios, atomicidad, importaciones simultáneas, reservas concurrentes que no pasan el tope, bloqueo y recuperación.
- **API**: contratos, errores, límites, `Host`/`Origin`, aislamiento con dos usuarios de prueba.
- **IA falsa**: éxito, caché, JSON inválido, rechazo, corte, 429, tiempo límite, tope. Ninguna prueba automática llama al proveedor. Evaluación real manual, con datos sintéticos y presupuesto explícito.
- **E2E**: crear perfil, importar, reimportar sin duplicar, corregir categoría, dashboard, resumen sin IA, predicción.
- **Interfaz (`interfaz/`)**: `pnpm run check` ejecuta lint, tipos, vitest, contraste de 8 combinaciones tema×paleta, tipos OpenAPI y compilado. E2E en `pruebas/e2e` con axe, CSP, 360 px y teclado; requiere `interfaz/dist`.
- **Invariantes**: totales SQL = suma independiente en `Decimal`; cada cifra renderizada = `datos`; ningún dato prohibido llega al proveedor falso.

## 13. Plan de construcción

Se asume que t2–t6 son los cinco pasos del orden de construcción. Cada uno incluye sus pruebas y migración; la migración inicial crea el esquema completo.

| Tarea | Pasos independientes (en paralelo tras el primero) | Terminado cuando |
|---|---|---|
| t2 Base, API e importación | (1) Compose, configuración, migración, semilla; (2) cuentas, categorías, movimientos, presupuestos; (3) lector y perfiles CSV; (4) previa, deduplicación y confirmación (tras 3) | Alta manual e importación atómica sin duplicados |
| t3 Dashboard | (1) consultas; (2) interfaz base y movimientos; (3) gráficos | Cifras coinciden con SQL; estados vacíos. Resumen, consejos y previsto muestran «sin datos» |
| t4 Clasificación | (1) reglas y correcciones; (2) servicio IA y tope; (3) saneador y previa; (4) integración | Corrección reutilizada; tope nunca superado por reservas; funciona sin IA |
| t5 Resúmenes y consejos | (1) hechos y plantillas; (2) reglas y evidencia; (3) redacción IA e interfaz | Cifras exactas y evidencia visible |
| t6 Predicción | (1) series y recurrentes; (2) métodos y evaluación; (3) API y gráfico | Rango, avisos y MAE frente a base |

t4 y t6 pueden avanzar en paralelo tras t2; la interfaz de ambos necesita t3. t5 (1) y (2) no dependen de t4; (3) sí.
