# Diseño visual e interfaz React (t8)

Decisión: [ADR 0002](adr/0002-interfaz-react.md). Fecha: 2026-12-03. Describe lo propuesto; la API se contrastó con el código de t2–t3 y con t4 **en curso**, que puede cambiar. Los números de línea «C:n» son del archivo del encargo de Corbel.

La usa una persona para saber en qué va su mes y mantener clasificados sus movimientos. Textos en español con trato de usted, COP, `es-CO`, zona `America/Bogota`.

## 1. Flujo

```mermaid
flowchart LR
  subgraph Construcción
    S[interfaz/ React y TS] -->|pnpm install + vite build| D[interfaz/dist]
  end
  D -->|COPY| F[FastAPI 127.0.0.1:8000]
  N[Navegador] -->|rutas listadas: index.html| F
  N -->|/static/app/*| F
  N -->|/api/v1, mismo origen| F
  F --> P[(PostgreSQL)]
```

## 2. Corbel → dato real

### Se conserva con datos existentes

| Elemento | Dato | Endpoint |
|---|---|---|
| Barra superior con píldora (`PillTabs`) | Resumen, Movimientos, Presupuestos, Importar, Más | Rutas de la SPA |
| Dock | Ajustes, Reglas, Clasificación, tema; en móvil: inicio, movimientos y «Más» | Rutas de la SPA |
| Marca `storeName` | Texto fijo «Gestor de finanzas», logotipo propio | — |
| Fecha fija «October 2026» | Mes de `?mes=`, anterior/siguiente y nota de mes parcial | `GET /dashboard?mes=` |
| KPI 1–3 | Ingreso, gasto neto, balance y su comparación (`comparacion.*`) | `GET /dashboard` |
| MiniBars y Spark de KPI | Últimos meses de ingreso, gasto o balance; hueco si `tiene_datos=false` | `GET /graficos/evolucion` |
| Barras con lente | 12 meses; selector Gasto / Ingreso / Balance. Balance diverge desde cero. Tooltip con los tres | `GET /graficos/evolucion` |
| Línea y tabla de evolución (t3) | La misma serie, en tabla visible por teclado bajo el gráfico | Ídem |
| Presupuesto por categoría (t3) | Barra por categoría con gastado, restante y estado | `GET /dashboard` → `presupuestos` |
| Tabla de categorías (t3) | Gasto, anterior, diferencia y porcentaje | `GET /dashboard` → `categorias` |
| Real frente a previsto (t3, t6) | Gasto real; previsto congelado con rango, o «Aún no disponible» si no hay | `GET /graficos/real-vs-previsto` |
| Tabla de pedidos | Movimientos paginados | `GET /transacciones` |
| Pestañas de estado | Todos / Gastos / Ingresos / Transferencias, sin conteos (la API no los da) | `tipo=` |
| Búsqueda y chips | `texto`, cuenta, categoría, fechas, `sin_categoria`, `con_sugerencia` | `GET /transacciones` |
| Hoja lateral | Alta, edición, detalle y sugerencia de un movimiento | `POST`, `PATCH /transacciones…` |
| Pasos de entrega | Los cuatro pasos de importación | `/perfiles-csv`, `/importaciones` |
| Barra «cambios sin guardar» | Borrador de palabras ocultas | `GET, PUT /ajustes/privacidad` |
| Selector de paleta y tema | Preferencia del dispositivo | `localStorage` |
| Toasts | Resultado real de una acción; los errores persisten | — |
| Entradas, contadores, malla de fondo | Solo presentación | — |

Subir no siempre es bueno: en gasto, la variación usa color neutro y texto («más que», «menos que»); no se hereda verde = sube.

### Requiere un dato nuevo del servidor

Todo aditivo, calculado en SQL con `numeric`, filtrado por `usuario_id` y sin anuladas. Hasta que exista, el elemento no se muestra.

| Elemento | Propuesta | Cálculo explicable |
|---|---|---|
| Medidor («Sales score») | «Presupuesto usado»: `dashboard.presupuesto_total {presupuesto, gastado, restante, porcentaje_usado, excedido}` o nulo | `sum(gastado)/sum(presupuesto)` solo de categorías con presupuesto > 0. La interfaz muestra la fórmula, las categorías incluidas y los importes. Arco limitado a 0–100 %, texto sin limitar. Sin presupuestos: vacío con enlace. No es una nota financiera |
| Mapa de calor | `GET /graficos/calendario?mes=` → días `{fecha, semana, dia_semana, gasto, movimientos, nivel}` y `maximo` | Semanas del mes (filas, lunes a domingo) × día. Gasto neto diario. `nivel` 0–4: 0 si ≤0; si no, `ceil(4·gasto/máximo)`. Días fuera del mes no son cero. Reembolso neto: nivel 0, importe exacto en el detalle |
| Dona | `dashboard.distribucion [{tipo, categoria_id, nombre, gasto, participacion}]` | Cuatro mayores + «Otras»; `tipo`: `categoria`, `sin_categoria`, `otras`. Sobre gastos netos positivos; decimales ajustados por mayor residuo para sumar 100,0. Categorías con reembolso neto: campo `excluidas` con aviso |
| KPI 4 y su anillo | «Por clasificar»: `dashboard.clasificacion {clasificables, pendientes, porcentaje_clasificado}` | Gastos e ingresos del mes; pendiente = sin categoría |
| Línea «avg» | `evolucion.promedios {ingreso, gasto, balance, meses_incluidos}` | Meses con datos y **completos** del rango; se excluye el mes en curso |
| Valor anual de la cabecera | Eliminado | Sumar en el navegador no está permitido |

Los ejes (marcas redondeadas) y geometría se calculan en el navegador como dibujo; no son cifras del usuario. Las confianzas se muestran con `Intl` en estilo porcentaje a partir de la cadena, sin multiplicar a mano.

### Se elimina

Pedidos, productos, envíos, clientes, canales Online/In store, visitas y conversión; equipo, avatares, invitaciones y perfil (no hay autenticación); campana y notificaciones; odómetro y «live now»; Equaliser; puntuación 86/100 y sus frases; pronóstico inventado y comparación interanual; `LockedView`, bocetos y candados; enlaces promocionales; ajustes de tienda, zonas, moneda y avisos por correo. La exportación CSV también: la API no tiene ese uso; si se quiere, será un endpoint con protección contra fórmulas de hoja de cálculo.

## 3. Pantallas, rutas y paridad

Se conservan las URL actuales. Orden de navegación: primero lo diario.

| Ruta | Acción principal | Paridad obligatoria | Endpoints |
|---|---|---|---|
| `/?mes=` | Ver cómo va el mes | Mes validado sin llamar a la API, anterior/siguiente, parcial, comparación con textos de base no positiva, vacío con acciones, cinco bloques con tabla alternativa, `excedido` | `/dashboard`, `/graficos/*` |
| `/movimientos` | Agregar o clasificar | Filtros (aplicar/limpiar), cursores de 25, retroceso si la página queda vacía, alta, edición con cuenta bloqueada, anular con confirmación, categoría en línea, `recordar`, origen y confianza, aceptar sugerencia, transferencias sin categoría | `/transacciones`, `/cuentas`, `/categorias` |
| `/cuentas`, `/categorias` | Crear | Renombrar, activar/desactivar, tipo o naturaleza, foco al volver | `/cuentas`, `/categorias` |
| `/reglas` | Crear regla | Orden de precedencia, aplicar a pendientes, conteo `aplicadas`, activar, eliminar con confirmación | `/reglas` |
| `/clasificacion` | Clasificar pendientes | Estado y consumo de IA, aviso 80 %, motivos, sugerencias, máximo 500 IDs, reclasificar explícito, solo reglas, **textos y categorías exactos** de la previa, categorías omitidas, exclusión, resultado | `/ia/consumo`, `/clasificacion/*`, `/transacciones` |
| `/presupuestos?mes=` | Guardar importe | Categorías activas de gasto y desactivadas con presupuesto; validación por fila | `/presupuestos`, `/categorias` |
| `/importar` | Confirmar previa | Cuatro pasos, inspección con autodetección única, tres modos de importe, reutilizar/versionar perfil al reintentar, duplicados (todas las páginas), vincular solo si hay candidata, errores aceptados, textos para IA y categorías de envío, descartar, resultado con `X-Clasificacion` | `/perfiles-csv`, `/importaciones`, `/clasificacion/categorias-envio` |
| `/ajustes` (nueva) | Guardar privacidad | Palabras ocultas (máx. 100, 2–60 caracteres), apariencia y estado de IA de solo lectura | `/ajustes/privacidad`, `/ia/consumo` |

Reglas de la previa: solo se envía lo que se mostró y quedó marcado. Cambiar selección, reclasificación o palabras ocultas invalida la previa y exige otra. Desmontar la pantalla la borra de memoria. Si no hay categorías o textos aprobados, el botón de IA se deshabilita. «Solo reglas» siempre está disponible.

**Huecos.** t5: tarjeta de resumen (texto, origen IA/plantilla, desactualizado, generar) y lista de consejos con evidencia visible y descartar. t6 (hecha): tarjeta «Gasto previsto del próximo mes» (siguiente al mes visto: total, rango, método, meses de historia, avisos, los dos MAE, tabla por categoría y botón de generar) y marcas de previsto con su rango en «Real frente a previsto». Las claves `resumen`, `consejos` y `prevision` del dashboard siguen devolviendo `estado: no_disponible`: la pantalla usa los endpoints propios de cada una.

Cada vista: cargando, vacío, error con «Reintentar» y éxito. Al recargar tras una acción se conserva el contenido previo marcado como ocupado.

## 4. CSP

Política vigente: `default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'`. **No se cambia.**

| Punto | Tratamiento |
|---|---|
| `<style>{STYLE}</style>` (C:2967) | Bloqueado: pasa a `estilos/corbel.css` |
| `style={{…}}` de React | En cliente fija propiedades por CSSOM, permitido. [MDN](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Headers/Content-Security-Policy/style-src) distingue asignar `element.style.x` (permitido) de `setAttribute('style')` y `cssText` (bloqueado). Sin SSR no hay atributos en el HTML |
| `motion`: valores | Se espera que use propiedades CSSOM, atributos SVG y Web Animations; comprobar con el compilado |
| `motion`: `AnimatePresence mode="popLayout"` | Inyecta un `<style>` (por eso existe `nonce` en [MotionConfig](https://motion.dev/docs/react-motion-config); el detalle de `PopChild` proviene de una auditoría de terceros, por verificar). **Prohibido.** Corbel usa `wait` y modo normal. También se prohíben `animateView` y los `<style>` de React |
| Transición circular de tema | CSS estático + `startViewTransition` + `animate()`; comprobar. Degradación: cambio instantáneo |
| Vite | Compilado con script externo. `assetsInlineLimit: 0`: `default-src` bloquearía `data:` en imágenes y fuentes. Sin mapas de código ni complementos que inyecten CSS por JS |
| Desarrollo con Vite | Inyecta en línea; no demuestra nada sobre la CSP |
| Radix Dialog/Select, toasts de terceros | Pueden inyectar estilos: no se usan |
| Tema sin parpadeo | `tema.js` clásico y externo en `<head>`, antes del CSS; valida `localStorage` y fija `data-theme`/`data-palette` en `<html>` |
| Tipografía | Urbanist variable en WOFF2 local, subconjunto latino, `font-display: swap`; o pila del sistema. Nunca Google Fonts |
| Iconos | SVG de lucide con importación por nombre |

Si el compilado produce una violación, se cambia el componente. No se conoce ninguna pieza obligatoria que exija relajarla.

## 5. Defectos de Corbel a corregir

| Dónde | Defecto | Corrección |
|---|---|---|
| C:1221–1223 | Regex y `join` con saltos literales: no compila | Desaparece con `doExport`; si volviera, `/[",\r\n]/` y `join("\r\n")` |
| C:139–140, `MONTHS`, `REV`… | Año y mes fijos, datos ficticios | API y URL; ninguna constante de muestra en producción |
| C:116–129 | Redondeo, USD y `en-US` | `Intl` es-CO sobre la cadena decimal |
| `Count` | Muestra valores intermedios y parte de 0 | Capa `aria-hidden`; texto accesible y cuadro final exactos. Directo con movimiento reducido |
| `axisMax`, `fillY`, `Spark`, `MiniBars`, dona | Escala máxima fija; división por cero o `NaN` con datos vacíos/iguales; sin negativos | Escala genérica, guardas y línea de cero |
| `InfoDot` | `title` + `role="note"` enfocable; inútil al tacto | Botón de 44 px con `aria-expanded` y texto descriptivo |
| Filas de pedidos | `<tr>` clicable y enfocable | Botón o enlace en una celda; fila no interactiva |
| `RevenueChart` | El clic se resuelve en el grupo por coordenada: con teclado puede elegir otro mes | `onClick` por botón; Enter y Espacio probados |
| `Heatmap` | Solo puntero; `role="img"` oculta datos | Tabla semántica, celdas enfocables con roving tabindex, detalle por foco y tacto |
| Dona | Segmentos solo con ratón; color como única clave | La lista es el control; SVG decorativo; texto y porcentaje |
| `Sheet` | Sin trampa de foco ni fondo inerte, título «Details» | `<dialog>` modal, `aria-labelledby`, foco de retorno y confirmación si hay borrador |
| `MoreSheet`, `MoreMenu` | Trampa solo entre botones; foco inconsistente | `<dialog>` / popover con Escape y retorno |
| `Segmented` | `tab` sin panel enlazado | Tabs con `aria-controls` solo si hay panel; filtros como grupo de radio |
| `PillTabs` | Botones para navegar; texto duplicado | Enlaces con `aria-current`; copia decorativa `aria-hidden`, sin focos |
| `Field` | Error y pista dentro del `<label>`, sin asociación | `aria-describedby`, `aria-invalid` y foco al primer error |
| `RiseTitle` | `nowrap` desborda en 360 px; `aria-label` en fragmentos | Texto real oculto + decoración, con salto de línea |
| Toasts | 2,8 s, sin cierre, temporizadores sin limpiar | Éxito 6 s; error persistente con `role="alert"` y cierre |
| `advance` | Efecto dentro del actualizador de estado | Se elimina; efectos en el manejador |
| `first.current` leído al dibujar, `setTimeout` de entrada | Frágil en StrictMode; contenido hasta 2 s tarde | Estado explícito y entradas ≤600 ms totales, solo la primera vez |
| `MotionConfig reducedMotion="user"` | Deja opacidad y otras animaciones; CSS y `animate()` aparte | Sin retardos, contadores, malla, pulsos, desplazamiento suave ni transición de tema al reducir movimiento |
| Vista en estado | Sin URL ni botón atrás | react-router |
| Texto de 11–12,5 px; controles de 28–36 px | Legibilidad y tacto | Cuerpo 16 px, secundarios ≥14 (ejes ≥12); objetivos ≥44 px |
| Contraste de `--cb-faint`, tiles y `--cb-c*` | Sin garantizar en 8 combinaciones | Medir: 4.5:1 texto, 3:1 controles; ajustar tokens |
| Selección por sombra, `outline:none` | Invisible en alto contraste | Contorno real y prueba `forced-colors` |
| `"use client"`, `isolate` raíz, mallas con `blur(60px)` | Innecesario o costoso | Quitar la directiva; mallas estáticas en móvil |
| Tokens shadcn incompletos (C:285) | Solo cinco variables | Mapa completo en `@theme inline` |

## 6. Estructura y configuración

```text
interfaz/
  package.json  pnpm-lock.yaml  pnpm-workspace.yaml  LICENCIAS.md
  components.json  tsconfig.json  vite.config.ts  eslint.config.js  index.html
  public/tema.js
  src/
    main.tsx  rutas.tsx
    components/ui/        # boton, campo, hoja, dialogo, segmentado, pildora, tabla, toast…
    components/graficos/  # medidor, barras-lente, calendario, dona, mini
    components/marco/     # barra, dock, menu-mas
    paginas/<pantalla>/
    lib/                  # cn, formato, mes, geometria, preferencias, recurso
    api/                  # cliente.ts, errores.ts, esquema.gen.ts, consultas.ts
    estilos/              # globals.css, corbel.css, fuentes.css
    assets/fuentes/
  pruebas/
```

**Rutas por defecto.** Hoy no hay React: no existe carpeta predeterminada. Se fija `interfaz/src/components` y `interfaz/src/estilos/globals.css`.

**Por qué `components/ui`.** Es el destino del alias `ui` de shadcn: los imports `@/components/ui/…` de componentes copiados funcionan, separa primitivas sin datos de pantallas con negocio y evita duplicados al incorporar piezas. Sin esa carpeta habría que reescribir imports y la CLI crearía otra. El archivo de Corbel no queda entero: se divide, y `components/ui` no importa la API.

**Configuración** ([manual](https://ui.shadcn.com/docs/installation/manual), [components.json](https://ui.shadcn.com/docs/components-json)):

- `components.json`: `rsc: false`, `tsx: true`, `tailwind.config` vacío (Tailwind 4), `css: src/estilos/globals.css`, `cssVariables: true`, `iconLibrary: lucide`, alias `@/components`, `@/components/ui`, `@/lib`, `@/lib/utils` (archivo con `cn`). Sin registros externos. Estilo por verificar en la versión elegida. La CLI no es necesaria.
- Tailwind 4 con `@tailwindcss/vite`: `globals.css` importa Tailwind, luego `corbel.css` (tokens fuera de capa, clases en `@layer components`). Clases completas en código, nunca armadas por interpolación.
- TypeScript `strict`, `noUncheckedIndexedAccess`, `exactOptionalPropertyTypes`, alias `@/*` igual en Vite, vitest y tsconfig. `tsc --noEmit` forma parte de la construcción.
- Vite: `base: '/static/app/'`, salida `dist`, sin mapas, manifiesto para medir tamaños.

**FastAPI.** Montar `interfaz/dist` en `/static/app` antes de `/static` (misma ruta relativa en local y contenedor). Función única para `index.html`, con `Cache-Control: no-store`; los estáticos siguen con `no-cache` y ETag. Si falta el compilado, la API arranca y las rutas HTML nuevas dan 503 comprensible. El `basename` sale de si la ruta empieza por `/nueva`; todos los enlaces son relativos a él.

**Docker.** Etapa `interfaz` (`node:26-slim` por digest): instalar pnpm con integridad comprobada, copiar manifiestos y `pnpm-workspace.yaml`, `pnpm install --frozen-lockfile`, copiar `interfaz/`, construir. `.dockerignore`: `interfaz/node_modules`, `interfaz/dist`. La etapa final copia solo `dist`; sigue no root y de solo lectura.

### Cliente de API

- Tipos generados con openapi-typescript desde el esquema de FastAPI exportado por un script local (no se publica `/openapi.json` en producción). El generado se versiona y una prueba detecta diferencias. Dinero: tipo de marca `Dinero = string`, sin operaciones aritméticas.
- Único `fetch` en `cliente.ts`: rutas relativas `/api/v1`, `credentials: 'same-origin'`, `X-App-Request: 1` en escrituras. **`Origin` lo pone el navegador**; es cabecera prohibida y no se simula. Multipart sin `Content-Type` manual.
- `ErrorApi {estado, codigo, titulo, errores}` desde `problem+json`; tabla de mensajes portada de `api.js`. Nunca se muestra el cuerpo crudo ni se registra en consola.
- 422 se asigna al campo; los demás al formulario o toast. Sin reintento automático de escrituras: un fallo de red puede haberse aplicado, por lo que se recarga antes de ofrecer repetir.
- `useRecurso(clave, carga)`: contador de secuencia descarta respuestas antiguas y las de un componente desmontado. No se aborta por defecto: las pruebas tratan `requestfailed` como fallo. Reintento manual.
- Tras mutar, se invalidan las claves afectadas (movimiento → dashboard, gráficos, sugerencias). Caché solo en memoria de la sesión; nada en service worker ni IndexedDB. Cursores opacos y reinicio al cambiar filtros.
- Error Boundary por ruta; si falla un trozo tras actualizar, ofrecer recargar, sin bucle. Texto de usuario siempre como nodo React; `dangerouslySetInnerHTML` prohibido.

### Preferencias

`localStorage`: `gestor.tema` (`claro`, `oscuro`, `sistema`) y `gestor.paleta` (`mono`, `pastel`, `ocean`, `sage`). Predeterminado: sistema + mono. Validar, tolerar almacenamiento bloqueado y sincronizar con el evento `storage`. Nunca datos financieros, filtros ni borradores.

### Rendimiento

División con `lazy` por pantalla; precarga al enfocar/pasar el puntero. `LazyMotion` estricto con `m` y `domAnimation`, sin `layout` (evita el paquete mayor). Presupuesto gzip, por medir y ajustar una vez: JS inicial ≤150 KB, cada ruta ≤40 KB, CSS ≤25 KB, fuente ≤60 KB. La construcción falla al superarlo. Sin cascadas: cargas paralelas como hoy. Gráficos de tamaño reservado (CLS <0,1); solo se animan transformación y opacidad cuando sea posible.

## 7. Pruebas

| Nivel | Contenido |
|---|---|
| vitest + Testing Library | Formato con importes de 16 cifras y centavos, meses y Bogotá, geometría con vacío/ceros/negativos, cliente (cabeceras, 204, HTML inesperado, red), secuencia de respuestas, preferencias inválidas, foco y formularios. Datos claramente sintéticos |
| ESLint y prueba de fuentes | Sustituyen `test_web.py`: prohibir `dangerouslySetInnerHTML`, `innerHTML`, `eval`, `popLayout`, URL externas, `<style>`, `parseFloat`, `toFixed` y `reduce` de dinero; `Number` sobre dinero solo en `lib/geometria` |
| pytest | Cálculos nuevos frente a suma independiente en `Decimal`, reembolsos, transferencias, anuladas, meses sin datos, febrero y años bisiestos, aislamiento de usuarios. Rutas HTML, 404, 503 sin compilado, host, CSP, caché, traversal |
| Contrato | Esquema generado sin diferencias; cabecera `X-Clasificacion` tipada a mano y probada |
| Playwright (Python) | Se adaptan los casos de `test_flujo`, `test_importacion_casos`, `test_clasificacion`, `test_robustez` y `test_movil`; fijación `base_interfaz` (`""` o `/nueva`) para ejecutar ambas interfaces. Selectores por rol/etiqueta; conservar `id` de campos cuando se usen. Se mantiene `Vigilante` completo |
| Casos nuevos | Atrás/adelante, recarga directa de cada ruta, respuesta vieja, doble envío, cambio de mes rápido, trozo ausente, previa invalidada, XSS en todas las vistas |
| CSP | `Vigilante` con el compilado y entorno de producción, recorriendo hoja, toasts, tema, paletas y salidas de animación; aserción de que ninguna petición sale del origen |
| Accesibilidad | axe ejecutado con `page.evaluate` (no como script insertado), 8 combinaciones tema×paleta; teclado completo, foco, zoom 200 %, `forced-colors`, `prefers-reduced-motion`; lector de pantalla manual |
| Adaptable | 360, 375, 768 y 1440 px; sin desborde, dock sin tapar acciones, teclado móvil y tablas apiladas con roles |
| Cifras | Cada cifra visible igual a la cadena de la API formateada, también al acabar la animación |

Las pruebas de Python que no necesitan interfaz siguen sin Node. E2E exige un compilado previo y falla con mensaje claro, no se omite en el control final.

## 8. Plan

Cada paso termina con sus pruebas verdes. Estado: todos los pasos 0–14 están hechos (t8 entregada).

| Paso | Qué y archivos | Terminado cuando | Estado |
|---|---|---|---|
| 0 | Licencia de Corbel y versiones: `interfaz/LICENCIAS.md` | El usuario confirma la licencia en la fuente; versiones e inventario verificados | Hecho |
| 1 | Andamio: `interfaz/` (manifiestos, lockfile, Vite, TS, Tailwind, `components.json`, ESLint, vitest) | `pnpm install --frozen-lockfile` sin scripts, tipos, pruebas y compilado en máquina limpia | Hecho |
| 2 | Tokens, fuentes, tema y paletas: `src/estilos`, `public/tema.js`, `lib/preferencias` | 8 combinaciones con contraste medido; sin estilos en línea en el HTML | Hecho |
| 3 | Primitivas: `components/ui` | Teclado, foco y movimiento reducido probados | Hecho |
| 4 | Cliente base: `api/cliente`, `errores`, `lib/recurso`, `formato` | Pruebas con respuestas simuladas; tipos aún provisionales | Hecho |
| 5 | Gráficos con propiedades: `components/graficos` | Vacío, ceros, negativos y accesibilidad | Hecho |
| 6 | Marco y rutas: `components/marco`, `rutas.tsx` | 360 px, atrás y 404 | Hecho |
| — | **Punto de espera: t4 integrada y en commit** | | |
| 7 | Servir compilado: `app/web/rutas.py`, `app/main.py`, `Dockerfile`, `.dockerignore`, `pruebas/api/test_web.py`, `pruebas/e2e/conftest.py` | `/nueva` en contenedor, CSP verde, `/` sin cambios | Hecho |
| 8 | Datos del servidor: `app/modulos/tablero/*`, `pruebas/api/test_tablero.py` | Cálculos de §2 probados | Hecho |
| 9 | Tipos: script de exportación, `api/esquema.gen.ts` | Sin diferencias con t4 y paso 8 | Hecho |
| 10a | Dashboard: `paginas/dashboard` | Paridad t3 y cifras exactas | Hecho |
| 10b | Cuentas, categorías y presupuestos | Paridad | Hecho |
| 10c | Movimientos y hoja | Paridad t3/t4 | Hecho |
| 10d | Importación | Paridad de todos los casos | Hecho |
| 10e | Reglas, clasificación y ajustes | Paridad t4, incluida previa exacta | Hecho |
| 11 | E2E comunes, axe, CSP, 360 px y tamaños: `pruebas/e2e`, `interfaz/pruebas` | Todos los casos pasan en ambas interfaces (salvo lo nuevo, solo React) | Hecho |
| 12 | Cambio de rutas: `app/web/rutas.py` | React en las URL actuales; revisión del usuario y de seguridad | Hecho |
| 13 | Retiro en commit aparte: `app/web/plantillas`, `estaticos/{js,css,vendor}`, dependencia Jinja2 si nadie más la usa, pruebas antiguas | Suite completa verde; ningún caso perdido | Hecho |
| 14 | `docs/arquitectura.md`, README y CHANGELOG | Descripción coincide con lo entregado | Hecho |

Paralelo antes de t4: 0 y 1; luego 2 y 4; luego 3 y 5; luego 6. El paso 0 no impide 1 ni 4, pero **nada derivado de Corbel (2, 3, 5 y 6) se incorpora al repositorio sin licencia confirmada**. t5 y t6 añaden su interfaz solo en React, idealmente tras 12.

Lista de paridad antes de 12: filas de §3 aprobadas, casos E2E actuales trazados uno a uno, sin violaciones CSP, sin errores de consola, 360 px, teclado y ninguna cifra calculada en cliente.

## 9. Dudas resueltas

1. Licencia de Corbel: MIT, confirmada en la fuente por el usuario el 2026-12-08 (`interfaz/LICENCIAS.md`).
2. Presupuesto 0 = «sin tope»: el servidor no marca `excedido` (`app/modulos/tablero/servicio.py`) y `porcentaje_usado` es nulo; el medidor solo toma categorías con presupuesto > 0.
3. Fuente: la del sistema (pila `system-ui` en `interfaz/src/estilos/corbel.css`); no se incluye Urbanist.
4. El medidor se mantiene como «Presupuesto usado» (solo categorías con tope; no es una nota financiera).
