# ADR 0001: Arquitectura del MVP

- Estado: aceptada para el MVP (estimaciones de AWS por verificar).
- Fecha: 2026-12-02
- Detalle: [arquitectura](../arquitectura.md)

## Contexto

Gestor personal de finanzas mantenido por una persona. Confirmado: ejecución local con Docker, un usuario con tablas preparadas para varios, registro manual y CSV, COP, PostgreSQL y Claude Haiku. Nunca modelos gratuitos con datos financieros. Tope de 10 USD al mes, configurable. Los números los calcula el código. El formato del CSV es desconocido.

## Decisión

1. Monolito modular FastAPI (Python) con PostgreSQL 17 y dos contenedores. Interfaz con Jinja2, JavaScript nativo y Chart.js local.
2. Importes `numeric`/`Decimal`, cadenas en JSON. SQL y Python calculan; la IA no recibe importes y redacta con marcadores que el código sustituye y valida.
3. CSV con perfil configurable y versionado, previa y confirmación atómica. Deduplicación por archivo y por huella más ocurrencia; los casos dudosos los decide el usuario.
4. Clasificación: manual, reglas, caché, IA. Las correcciones crean reglas.
5. IA aislada, modelo `claude-haiku-5-5`, desactivada por defecto. Reserva del costo máximo en PostgreSQL antes de cada llamada; costo desconocido se carga completo. Al agotarse, plantillas y «sin categoría».
6. Predicción sin IA: recurrentes y promedio móvil; suavizado exponencial desde 12 meses solo si supera al promedio simple.
7. Sin inicio de sesión local: puerto solo en `127.0.0.1`, validación de `Host` y `Origin`, y base de datos sin puerto publicado.

## Alternativas

| Alternativa | Motivo de descarte |
|---|---|
| React + API separada | Segundo ecosistema y compilación, sin necesidad actual |
| Django | Válida; su administración y autenticación aportan poco a un MVP sin acceso remoto y con API JSON. Reconsiderar si se prioriza gestión de usuarios |
| Node/TypeScript completo | Válida; el manejo decimal y el cálculo son más simples en Python estándar |
| SQLite | Contradice la decisión confirmada y limita bloqueos concurrentes |
| Microservicios o cola | Operación desproporcionada |
| IA con importes y texto libre | Más exposición y cifras no garantizadas |
| Serverless desde ahora | El despliegue confirmado es local |

## Consecuencias

- A favor: un proceso, pruebas simples, funcionamiento completo sin IA, costo fijo nulo y base portable.
- En contra: JavaScript nativo exige disciplina al crecer; las llamadas de IA ocupan la petición hasta 60 s más espera si hay un reintento.
- Cualquier proceso de la sesión local puede usar la API. Publicarla exige autenticación antes.
- Los nombres en texto libre no se detectan con certeza; se mitiga con previa y exclusión.
- El tope depende de precios configurados; hay que revisarlos si cambia el modelo.
- El rango de predicción es empírico y débil con poca historia.

## Costos del MVP

Infraestructura: 0 USD, sin contar el portátil y la energía. IA: unos 0,03 USD al mes (estimación en la arquitectura), tope 10 USD. Precio consultado el 2026-12-02: 0,10 USD de entrada y 0,50 USD de salida por millón de tokens, hasta 100 000 por prompt ([fuente](https://platform.claude.com/docs/en/about-claude/pricing)). La capa gratuita de AWS no se usa en esta fase.

## Camino a AWS

1. Añadir Cognito y sustituir `obtener_usuario_actual`; pruebas de aislamiento obligatorias. Revisar `Host`, `Origin` y límites.
2. Imagen Docker en Lambda con Lambda Web Adapter, detrás de API Gateway HTTP API. Python no es compatible con Lambda Web Functions. Interfaz en S3 + CloudFront. El límite de HTTP API es inferior al tiempo máximo actual de IA: reducir tiempos o pasar las llamadas a SQS.
3. Migrar con `pg_dump`/`pg_restore` a Aurora PostgreSQL serverless con pausa automática: conserva PostgreSQL y reduce el costo en reposo. Cerrar conexiones (`NullPool`) para permitir la pausa. Alternativa: RDS PostgreSQL, si se prefiere latencia estable y costo fijo.
4. Evitar NAT Gateway. Evaluar Aurora Express (sin VPC, regiones limitadas) o Lambda en VPC con Bedrock por endpoint privado. Secretos en Secrets Manager; si se usa Bedrock, permisos IAM en vez de clave, y revalidar ID, precio y región.
5. Alarmas, presupuesto AWS, respaldos y restauración probada antes del cambio. CDK en un ADR posterior.

Todo lo siguiente es **estimación mensual por verificar** en la calculadora de AWS, para un usuario, poco tráfico, `us-east-1`, sin impuestos:

| Concepto | USD/mes |
|---|---|
| Lambda, HTTP API, S3, CloudFront, Cognito | 0–1 |
| Aurora serverless: ~30 h activas a 0,5 ACU, pocos GB | 2–4 |
| Secretos, logs y respaldos | 1–2 |
| **Total sin IA** | **3–7** |
| Variante RDS pequeña, en lugar de Aurora | desde ~15 solo la base |
| Aurora siempre activa a 0,5 ACU | ~45 solo cómputo |
| Extra si se añade NAT Gateway | ~33 o más |
| Extra si se usa endpoint de interfaz | ~7 por zona |

Capa gratuita: cuentas nuevas pueden obtener 100 USD en créditos y hasta 100 USD más, usables hasta 12 meses ([fuente](https://aws.amazon.com/rds/free/)). No se supone disponible para esta cuenta. Los precios unitarios de AWS no se comprobaron en esta revisión; los mínimos de RDS y Aurora provienen de la guía de bases de datos consultada.
