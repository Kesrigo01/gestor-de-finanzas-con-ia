# Requisitos — Gestor de finanzas con IA

Estado: alcance confirmado por Kevin (2026-12-02).

## Funciones
| Función | Qué hace | Cómo | Terminado cuando |
|---|---|---|---|
| Clasificación automática | Asigna categoría a cada gasto | Reglas por comercio y correcciones previas; IA solo si no hay coincidencia | Guarda categoría, origen y confianza; una corrección del usuario se reutiliza |
| Resumen mensual | Totales, categorías y comparación con el mes anterior | SQL calcula; la IA solo redacta | Las cifras del texto coinciden con la base de datos |
| Consejos de ahorro | Sugerencias según los gastos reales | Reglas detectan (excesos, suscripciones, subidas); la IA explica | Cada consejo cita los datos que lo sustentan |
| Predicción de gastos | Estima el próximo mes, total y por categoría | Recurrentes + promedio móvil; modelo estadístico con más historia | Muestra rango; avisa si hay menos de 3 meses; se mide contra promedio simple |

Principio: los números los calcula el código; la IA clasifica lo ambiguo y redacta.

## Componentes
- **Dashboard**: gasto e ingreso del mes, balance, movimientos con categoría editable, resumen, consejos, predicción.
- **Gráficos**: gasto por categoría (barras), evolución mensual (línea), real frente a previsto, presupuesto por categoría.
- **IA**: servicio aislado tras una interfaz, salida JSON validada, respuestas guardadas para no repetir costos. Si falla, la app sigue funcionando.
- **Base de datos** (PostgreSQL): `usuarios`, `cuentas`, `categorias`, `transacciones`, `reglas_clasificacion`, `presupuestos`, `resumenes`, `consejos`, `predicciones`.

## Reglas transversales
- Dinero en decimal exacto, nunca coma flotante; moneda guardada por cuenta.
- A la IA se envía lo mínimo: sin nombres ni números de cuenta.
- Datos separados por usuario; secretos fuera del repositorio.
- Importación sin duplicados.

## Orden de construcción
1. Base de datos, API e importación de movimientos
2. Dashboard y gráficos
3. Clasificación
4. Resúmenes y consejos
5. Predicción

## Fuera del MVP
Conexión bancaria directa, app móvil, inversiones, pagos.

## Decisiones confirmadas
1. Despliegue: local con Docker; AWS después.
2. Usuarios: uno, con tablas preparadas para varios.
3. Entrada de datos: registro manual + CSV del banco.
4. Moneda: COP.
5. IA: modelo económico (Claude Haiku), nunca modelos gratuitos con datos financieros.
6. Tope mensual de IA: 10 USD, configurable.
