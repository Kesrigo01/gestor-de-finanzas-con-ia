# ADR 0002: Interfaz en React a partir de Corbel

- Estado: Aceptada. Licencia de Corbel confirmada (MIT) el 2026-12-08; implementada en t8.
- Fecha: 2026-12-03
- Detalle: [diseño visual](../diseno-visual.md). Antecedente: [ADR 0001](0001-arquitectura-mvp.md).

## Contexto

El usuario pidió reemplazar la interfaz Jinja2/JavaScript por React, partiendo del componente «Corbel» (dashboard de ventas, unas 3 100 líneas en un archivo): estructura shadcn, Tailwind, TypeScript, `motion` y `lucide-react`, con sus datos reales en español y COP. El componente trae datos inventados, páginas bloqueadas con publicidad y un `<style>` en línea que la CSP actual rechaza.

Se mantienen: API JSON, PostgreSQL, cálculo en servidor, `Decimal` como cadena, ejecución local en `127.0.0.1:8000` y CSP `default-src 'self'`.

## Decisión

1. **SPA estática.** React + TypeScript + Vite en `interfaz/`. El compilado (`interfaz/dist`) lo sirve FastAPI en el mismo origen. Sin SSR ni servidor Node en ejecución.
2. **Node solo al construir.** Etapa nueva del Dockerfile (`pnpm install --frozen-lockfile` y `pnpm run build`); la imagen final copia `interfaz/dist` y no contiene Node, pnpm ni `node_modules`.
3. **Rutas.** FastAPI devuelve `index.html` para una lista explícita de rutas, sin comodín: una ruta desconocida sigue en 404 y `/api` nunca devuelve HTML. Convivencia temporal en `/nueva/…`; al alcanzar paridad ocupa las rutas actuales.
4. **CSP intacta.** Estilos en archivo, recursos sin `data:`, tipografía local. Nada exige relajarla (evidencia y límites en el diseño visual §4; la prueba E2E decide).
5. **Componentes.** `components/ui` con piezas propias pequeñas extraídas de Corbel. Diálogos con `<dialog>` nativo y selectores nativos. No se usan los componentes de shadcn basados en Radix que bloquean el desplazamiento inyectando `<style>` (por confirmar en su código si algún día se necesitan).
6. **Dependencias de ejecución**, lista cerrada: `react`, `react-dom`, `react-router`, `motion`, `lucide-react`. Sin biblioteca de gráficos, de estado ni de datos. Chart.js se retira con la interfaz vieja.
7. **Cifras.** El navegador formatea y dibuja; no suma, promedia ni calcula porcentajes. Lo que Corbel calculaba y sea útil pasa al servidor (diseño visual §2). Un número se convierte a flotante solo para posiciones y animación; el texto final sale de la cadena del servidor.

### Qué sustituye del ADR 0001

Solo la segunda frase de la decisión 1 («Interfaz con Jinja2, JavaScript nativo y Chart.js local») y el descarte de la alternativa «React + API separada». También quedan superadas las menciones equivalentes de `arquitectura.md` §1, §11 y §12, que se actualizarán al completar la paridad, no antes. La consecuencia «JavaScript nativo exige disciplina al crecer» deja de aplicar. Todo lo demás sigue vigente, incluido el monolito y los dos contenedores.

## Versiones

Se fijan exactas en `package.json` (sin `^`) y en `pnpm-lock.yaml`; la imagen de Node, por versión y digest. Consulta del 2026-12-03 mediante buscador, con extractos; no se abrió el registro npm. Reconfirmar con `npm view <paquete> version license engines peerDependencies` al crear el lockfile.

| Pieza | Objetivo | Estado |
|---|---|---|
| Node (construcción) | 26, LTS activa desde 2026-10-28 | Extracto del [calendario oficial](https://github.com/nodejs/release); parche exacto por fijar |
| Vite | 8.x; exige Node 20.19+ o 22.12+ | [Anuncio 8](https://vite.dev/blog/announcing-vite8) y [8.1](https://vite.dev/blog/announcing-vite8-1); última versión y requisito de 8.1+ por verificar |
| React y react-dom | 19.3.1 | [npm](https://www.npmjs.com/package/react-dom) (extracto); reconfirmar |
| Tailwind CSS y `@tailwindcss/vite` | 4.x | Por verificar; compatibilidad con Vite 8 también |
| TypeScript, motion, lucide-react, react-router, `@vitejs/plugin-react` | Última estable compatible | Por verificar |
| vitest, Testing Library, jsdom, ESLint, openapi-typescript, axe-core | Última estable compatible; solo desarrollo | Por verificar |

## Licencias

| Pieza | Situación |
|---|---|
| Componente Corbel | **Pendiente y bloqueante para publicar.** El encargo no incluye licencia; dice «a free piece», lo que no es una licencia. El extracto de [su página en 21st.dev](https://21st.dev/@codeandchill/components/corbel-sales-dashboard) lo etiqueta `mit`, pero no se vio el texto ni se comprobó que corresponda a esta copia. El usuario debe confirmarlo en la fuente y guardar texto, titular y fecha |
| Aplicación Corbel completa | Producto aparte: no se usa ni se imita. Sus bocetos (`LockedView`, `SKETCH`) y textos se eliminan |
| react-dom | MIT según el extracto de npm |
| Urbanist (opcional) | SIL OFL 1.1 según [su repositorio](https://github.com/coreyhu/Urbanist); incluir `OFL.txt` y revisar nombre reservado |
| Resto, directo y transitivo | Por verificar con inventario del lockfile. Admitidas: MIT, ISC, BSD, Apache-2.0, OFL, 0BSD; MPL-2.0 solo en herramientas de desarrollo. Cualquier otra se decide |

El aviso requerido por cada licencia distribuida va en `interfaz/LICENCIAS.md`. Los comentarios con enlaces promocionales se eliminan, pero no el aviso de autoría que la licencia exija.

## Cadena de suministro

- `pnpm install --frozen-lockfile` siempre; `interfaz/pnpm-workspace.yaml` con `ignoreScripts: true`, `allowBuilds: {}`, `strictDepBuilds`, `saveExact: true` y registro oficial. Los binarios de Vite/Rolldown, Tailwind y lightningcss se distribuyen como dependencias opcionales por plataforma, así que se espera que funcione sin scripts: se comprueba en la primera tarea. Si uno lo exige, se ejecuta solo ese paquete (`pnpm rebuild <paquete>` y alta en `allowBuilds`), documentado.
- El lockfile debe tener las variantes Linux glibc x64 (y arm64 si se usa). Imagen `slim`, no Alpine, para coincidir con el portátil.
- La etapa de construcción no recibe `.env`, argumentos secretos ni `app/`. Ninguna variable `VITE_*` lleva secretos: quedan en el JavaScript público.
- Sin `npx`, `shadcn add` ni instaladores con clave en la construcción. Los componentes se incorporan a mano y se revisan.
- `pnpm audit --prod` como control manual; las actualizaciones van en cambios separados con revisión del lockfile. Preferir versiones con al menos 7 días, salvo parche de seguridad.
- Sin telemetría, CDN, analítica ni mapas de código publicados.

## Alternativas

| Alternativa | Motivo de descarte |
|---|---|
| Mantener Jinja2 y portar solo el CSS | Contradice la decisión del usuario |
| Next.js u otro SSR | Servidor Node en ejecución, más superficie y sin beneficio para un usuario local. Además, hidratación con scripts en línea frente a la CSP |
| Servidor estático aparte (Nginx) | Otro contenedor y otro origen; exigiría CORS |
| Compilado versionado en git | Evita Node al desplegar, pero el binario revisado puede no corresponder al fuente |
| Pegar Corbel sin dividir | `<style>` bloqueado, datos falsos, defectos de accesibilidad y sin división por ruta |
| Conservar Chart.js | Duplica lo que Corbel dibuja en SVG/CSS y no comparte paletas |
| Relajar la CSP con `unsafe-inline` o nonce | Innecesario |

## Consecuencias

- A favor: componentes tipados contra la API, navegación sin recargas y la estética elegida.
- En contra: segundo ecosistema (npm) con actualizaciones y riesgo de suministro; construcción más lenta; sin JavaScript no hay interfaz (la actual tampoco carga datos sin él).
- Durante la migración conviven dos interfaces; lo nuevo de t5/t6 se hace solo en React. t4 termina en la vieja y se porta.
- Desarrollo: se valida con el compilado servido por FastAPI. El servidor de Vite inyecta estilos y código en línea y usa otro origen: se limita a datos simulados. No se usa un proxy que falsifique `Origin`, porque anularía la protección de escrituras.
- Las pruebas de `test_web.py` ligadas a plantillas y módulos se sustituyen por equivalentes, no se eliminan sin más.
- Costo mensual: 0 USD; se ejecuta en local. No se usa capa gratuita de AWS. En el futuro `interfaz/dist` puede ir a S3 + CloudFront en el mismo dominio que la API, sin Node; los costos del ADR 0001 no cambian.

## Nota t9 (2026-12-08): pnpm en lugar de npm

El gestor de paquetes de `interfaz/` pasa de npm a pnpm 12.25.1 (`packageManager` en `package.json`; hash de integridad en `pnpm-lock.yaml`). Migrado con `pnpm import` desde el `package-lock.json`: mismas versiones directas y transitivas (306 paquetes; solo faltan los respaldos wasm32 que npm registraba como opcionales y que no se instalan en Linux x64/arm64). El `overrides` de TypeScript para openapi-typescript pasa a `openapi-typescript>typescript: 6.0.3` en `pnpm-workspace.yaml`, junto con la política sin scripts (antes `.npmrc`). El Dockerfile instala pnpm desde el registro de npm con versión exacta y comprueba el sha512 de cada tarball (envoltorio y binario nativo glibc amd64/arm64) antes de instalarlo, porque Node 26 no trae corepack; la imagen final sigue sin Node ni pnpm.

## Reversión

Hasta el cambio de rutas, retirar `/nueva` no afecta nada. El cambio de rutas y el borrado de la interfaz vieja son dos commits separados, con una versión usable entre ambos: revertir el primero la restaura. No hay migraciones de datos; los campos nuevos de la API son aditivos.
