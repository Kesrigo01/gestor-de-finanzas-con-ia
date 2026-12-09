# Changelog

Formato según [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).

## [Sin publicar]

### 2026-12-08 · t6 predicción

#### Añadido
- Predicción del gasto del mes siguiente, total y por categoría, sin IA y en `Decimal`: promedio simple (1–2 meses), recurrentes más promedio de 3 meses (3–11) y, desde 12 meses, suavizado exponencial (alfa 0.1–0.9 elegido solo con el entrenamiento) que compite con ambos. Evaluación con origen móvil frente al promedio simple (menor MAE, empate: base); rango por percentil 80 de los errores (máximo con menos de 6; regla especial con 3 meses); el total suma las categorías pero su rango sale de los errores del total.
- Avisos: meses sin datos excluidos, último mes que termina más de 5 días antes de fin de mes, historia insuficiente y sin historia. `datos_hash` marca la previsión como desactualizada; el mes objetivo se regenera hasta que empieza y luego queda congelado.
- API: `GET /predicciones/{mes}` y `POST /predicciones/{mes}/generar` (solo el mes siguiente; 409 `mes_no_permitido`). `GET /graficos/real-vs-previsto` devuelve el previsto congelado con su rango (`previsto_estado` `disponible`).
- Interfaz: tarjeta de previsión en el Resumen (total, rango, método, meses de historia, avisos, los dos MAE y tabla por categoría, botón de generar) y gráfico de real frente a previsto con su tabla equivalente.
- Migración `0003`: `predicciones.ambito` (`total`, `categoria`, `sin_categoria`) y `detalle`, restricciones de coherencia y clave única con el ámbito.

#### Cambiado
- La detección de cargos recurrentes de los consejos se factoriza en `recurrente_final` (`consejos/reglas.py`) y la predicción la reutiliza.

### 2026-12-08 · t5 resúmenes y consejos

#### Añadido
- Resumen mensual: cifras exactas por SQL/Decimal, texto con marcadores `{{...}}` redactado por IA (solo hechos cualitativos, nunca importes) o por plantilla local. `datos_hash` marca el texto como desactualizado; `GET` nunca llama a la IA.
- Validador de plantillas: rechaza marcadores desconocidos o ausentes, dígitos, `%`, HTML y numerales en palabras (lista en `app/umbrales.toml`); sustituye los valores y escapa el HTML.
- Consejos de ahorro (solo meses completos): `exceso_categoria`, `presupuesto_superado`, `suscripcion` y `subida_recurrente`, con umbrales en `app/umbrales.toml` (`UMBRALES_ARCHIVO` para otro archivo) y evidencia (periodo, valores, fórmula, umbral, IDs) siempre visible. Regenerar marca obsoletos y respeta los descartados mientras no cambie la evidencia.
- API: `GET /resumenes/{mes}`, `POST /resumenes/{mes}/previa|generar`, `GET /consejos?mes=`, `POST /consejos/{mes}/previa|generar`, `PATCH /consejos/{id}`.
- Aprobación explícita: la previa muestra la entrada exacta y su huella; `generar` con IA solo envía huellas aprobadas.
- Interfaz: página `/consejos` (resumen, consejos, previa con casilla de aprobación, evidencia) y paneles reales en la pantalla Resumen.
- Revisión de seguridad: IA `bloqueada` ya no da error; alfabeto latino y numerales ampliados en el validador; coherencia verbo-hecho; validación estricta de `umbrales.toml`; recálculo bajo bloqueo y candado por mes en `generar` con IA.
- `/consejos` entre las pestañas principales y el dock móvil.
- Migración `0002`: `consejos.plantilla`, `resumenes.ia_estado`, restricción de `regla` e índice.

### 2026-12-08 · t9 pnpm

#### Cambiado
- La interfaz usa pnpm 12.25.1 en lugar de npm: `pnpm-lock.yaml` y `pnpm-workspace.yaml` (sin scripts de instalación, versiones exactas, override de TypeScript para openapi-typescript) sustituyen a `package-lock.json` y `.npmrc`, con las mismas versiones resueltas. Docker instala pnpm con versión exacta y comprobación sha512; la imagen final sigue sin Node ni pnpm.

### 2026-12-08 · t8 interfaz React

#### Añadido
- Interfaz en React 19, TypeScript, Vite 8, Tailwind 4, react-router, motion y lucide-react (`interfaz/`), derivada del componente Corbel (MIT; autoría en cabeceras y en `interfaz/LICENCIAS.md`).
- Las páginas de siempre sirven la interfaz React; `/nueva/*` redirige con 308 y `/privacidad` a `/ajustes`. Sin compilado, responden 503 con un mensaje claro.
- Tablero: `GET /dashboard` devuelve reparto por categoría; nuevo `GET /graficos/calendario`; `GET /graficos/evolucion` devuelve `promedios` (los meses con solo transferencias no cuentan).
- Pruebas de la interfaz (`pnpm run check`: lint, tipos, vitest, contraste, tipos OpenAPI y compilado) y E2E con axe, CSP, 360 px y teclado.
- Docker: etapa Node para compilar la interfaz; la imagen final no contiene Node.

#### Cambiado
- Presupuesto 0 significa «sin tope».
- El medidor de presupuesto se muestra como «Presupuesto usado».
- Decisión de arquitectura: [ADR 0002](adr/0002-interfaz-react.md).

#### Eliminado
- Interfaz Jinja2 y JavaScript nativo (`app/web/plantillas`, `app/web/estaticos`), Chart.js 4.6.2 y la dependencia Jinja2.
