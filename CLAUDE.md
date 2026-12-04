# CLAUDE.md: bot-exception-triage

Instrucciones para Claude Code. Léelas completas antes de tocar cualquier archivo.

## Qué es este proyecto

Proyecto de portafolio de Alejandro Correa (Senior UiPath Developer, 8 años en RPA). Sistema de triage de excepciones de robots RPA:

1. Llega una excepción de un robot.
2. Un servicio en Python recupera casos y runbooks similares (RAG sobre PostgreSQL con pgvector).
3. Un LLM propone categoría, causa probable, acción y confianza, en JSON validado.
4. UiPath ejecuta la acción (crear incidente en ServiceNow, reintentar) o escala a un humano en Action Center cuando la confianza es baja. Maestro orquesta el flujo completo.

Objetivo del repo: que Alejandro pueda mostrarlo y defenderlo en entrevistas técnicas de AI Engineer y de automatización agéntica. Por eso, además de código que funcione, importan la evaluación medida, las decisiones documentadas y una guía de estudio.

## Entorno (Windows, restricciones reales)

1. Windows 11 con Smart App Control activo. Bloquea ejecutables sin firma (error os error 4551).
    1. Python es el instalador oficial de python.org, gestionado con uv. La variable UV_PYTHON_PREFERENCE=only-system ya está configurada. No instales un Python gestionado por uv.
    2. Ejecuta siempre con `uv run python -m <modulo>`. Nunca invoques ejecutables de `.venv\Scripts` directamente (uvicorn.exe, pytest.exe).
    3. Si una dependencia nueva falla al importar con os error 4551, detente y repórtalo. No intentes desactivar la protección ni buscar binarios alternativos sin consultar.
2. Shell: PowerShell. Proyecto en `C:\dev\bot-exception-triage`.
3. PostgreSQL 17 con pgvector corre en Docker (contenedor `triage-db`, puerto ligado a 127.0.0.1:5432). Usuario, clave y base vienen de `.env`.
4. Las migraciones están en `migrations/` y se aplican así:
   `Get-Content migrations\NNN_nombre.sql | docker exec -i triage-db psql -U triage -d triage`
5. Ollama corre en el host (no en Docker), en http://localhost:11434, con `llama3.2:3b` para chat y `nomic-embed-text` para embeddings (768 dimensiones). La máquina tiene 16 GB de RAM.
6. Gemini (free tier) es la alternativa si el modelo local no da la calidad o latencia. La clave iría en `.env` como GEMINI_API_KEY; si no existe, no la inventes: deja el proveedor configurable y pregunta.
7. `.env` nunca se sube a git. Toda variable nueva va también a `.env.example`, con valor vacío si es secreta.

## Estado conocido al 8 de octubre de 2026

Verifícalo antes de asumirlo; puede haber avanzado o tener errores.

1. FastAPI en `app/`: config con pydantic-settings, conexión psycopg, schemas Pydantic, repositorio con SQL parametrizado, `ExceptionNotFoundError`.
2. Endpoints: GET /health (503 si la base cae), POST /exceptions, GET /exceptions/{id}, GET /exceptions con filtro robot_name y limit (1 a 100).
3. `app/rules.py`: clasificador por palabras clave con límites de palabra. Es la línea base contra la que se mide el LLM. Aún no incluye la categoría robot_infrastructure.
4. `scripts/ollama_ping.py`: llamada a Ollama con httpx, manejo de errores y código de salida.
5. `scripts/generate_dataset.py`: 200 excepciones sintéticas reproducibles (semilla 42) en `data/historical_exceptions.jsonl`, seis categorías: selector, timeout, credentials, business_data, system_down, robot_infrastructure. Cada registro trae category y action.
6. Pruebas con pytest (16 al cierre de la semana 1). Las pruebas escriben en la base de desarrollo.
7. Fuera del repo, ya hecho por Alejandro: proceso de prueba en Maestro de punta a punta (robot serverless más tarea en Action Center), instancia personal de ServiceNow con usuario de servicio svc_triage2 y rol itil.

## Reglas de trabajo

1. Antes de cada commit: `uv run python -m pytest -v` en verde. Nunca hagas commit con pruebas fallando.
2. Commits pequeños, un cambio lógico por commit, mensajes en inglés en imperativo.
3. Código, comentarios de código, README y mensajes de commit en inglés. La guía de estudio (`docs/guia-de-estudio.md`) en español.
4. SQL siempre parametrizado. Nada de f-strings con datos de entrada.
5. No inventes resultados. Toda cifra en README o en docs sale de un script que se puede volver a ejecutar, y se indica cuál.
6. Cada decisión técnica relevante se registra en `docs/decisions.md` con: decisión, alternativas consideradas, razón y costo.
7. Al terminar cada fase, detente y entrégale a Alejandro un resumen corto: qué se hizo, qué cifras salieron, qué quedó pendiente y qué necesitas de él. No sigas a la siguiente fase sin su confirmación.
8. Si algo del plan no se puede hacer en este entorno, dilo y propone el recorte. No lo simules.

## Lo que NO haces tú

1. No etiquetas el set de evaluación como verdad final. Preparas un borrador con redacciones distintas a las plantillas del generador, marcado `"reviewed": false`, y Alejandro lo revisa y corrige. Las métricas finales solo se calculan sobre casos con `"reviewed": true`. Si un LLM etiqueta lo que un LLM evalúa, la evaluación no vale.
2. No construyes ni modificas procesos de UiPath, Maestro, Action Center ni configuración de ServiceNow. Esos los hace Alejandro en sus herramientas. Tú entregas el contrato de la API y una guía paso a paso (`docs/uipath-integration.md`).
3. No grabas video ni publicas en LinkedIn.
4. No presentas el proyecto como escrito a mano. El README incluye una nota breve y honesta: construido con asistencia de IA; diseño, dataset de evaluación e integración UiPath a cargo del autor.

## Fase 0: diagnóstico (antes de escribir código)

1. Lee todo el repo, `git log --oneline`, y corre las pruebas.
2. Levanta la base con `docker compose up -d` y verifica que las migraciones aplicadas coinciden con `migrations/`.
3. Corre `uv run python -m scripts.ollama_ping` para confirmar Ollama.
4. Entrega a Alejandro: qué existe, qué falla, qué difiere del estado conocido, y el orden en que propones atacar las fases siguientes. Espera su confirmación.

## Fase 1: datos y RAG

1. Agregar robot_infrastructure a `app/rules.py` (tipo Category, palabras clave, pruebas).
2. Runbooks: 12 a 18 archivos markdown cortos en `data/runbooks/`, al menos dos por categoría, con síntoma, causa probable, pasos y acción recomendada (fix_selector, retry, reset_credentials, escalate_to_business, check_system_status, restart_session). Marca en la guía cuáles debe revisar Alejandro contra su experiencia.
3. Borrador del set de evaluación: `data/eval_cases.jsonl`, 50 casos con redacciones desordenadas y realistas, distintas a las plantillas, cubriendo todas las categorías y algunos ambiguos. Campos: id, message, robot_name, process_name, expected_category, expected_action, reviewed (false), notes.
4. Migración 002: tabla de documentos para RAG (fuente, tipo histórico o runbook, contenido, metadatos, embedding vector(768)) con índice HNSW por coseno.
5. `scripts/ingest.py`: carga runbooks (con chunking) e históricos, genera embeddings con Ollama /api/embed, inserta en lote. Idempotente: correrlo dos veces no duplica.
6. `app/retrieval.py`: búsqueda top k por similitud de coseno, con prueba.
7. `scripts/eval_retrieval.py`: recall@3 y recall@5 sobre al menos 30 consultas con documento correcto conocido. Probar dos tamaños de chunk y registrar el resultado en `docs/results.md` y la decisión en `docs/decisions.md`.
8. Opcional si hay tiempo: búsqueda híbrida (texto completo más vector) comparada contra solo vector.

## Fase 2: servicio de triage y evaluación

1. Migración 003: tabla triage_decisions (excepción, contexto recuperado, versión de prompt, modelo, respuesta cruda, decisión validada, confianza, latencia, idempotency_key única, decisión humana y fecha).
2. `app/llm.py`: cliente con proveedor configurable (Ollama por defecto, Gemini opcional), timeout explícito, salida estructurada con esquema JSON (parámetro format de Ollama), un reintento si el JSON no valida y luego error controlado.
3. POST /triage: recibe la excepción, enmascara datos sensibles (correos, IDs con forma de cuenta, rutas de usuario) antes de enviarlos al LLM, recupera contexto, llama al LLM, valida con Pydantic (category, probable_cause, action, confidence de 0 a 1, sources) y guarda la decisión. Header Idempotency-Key: la misma clave devuelve la misma decisión sin volver a llamar al LLM.
4. POST /triage/{id}/feedback: registra la decisión humana tomada en Action Center.
5. Reglas de seguridad en código, no en el prompt: acciones permitidas como lista cerrada; confianza por debajo del umbral configurable fuerza requires_human_approval true.
6. Prueba de prompt injection: una excepción cuyo mensaje intenta cambiar las instrucciones. Documenta en `docs/decisions.md` qué pasó y cómo se mitiga.
7. Agente: primero un loop de tool calling escrito a mano (herramientas: buscar runbook, consultar historial del robot), con límite de pasos y de tiempo. Luego la misma lógica en LangGraph en un módulo aparte. Registra en `docs/decisions.md` qué se gana y qué se pierde con cada uno. El endpoint usa el que dé mejores resultados medidos.
8. `scripts/eval_triage.py`: sobre los casos con reviewed true, compara reglas contra LLM: exactitud global y por categoría, matriz de confusión, tasa de unknown, latencia media y p95, costo estimado por llamada si se usa Gemini. Compara dos versiones de prompt. Resultados a `docs/results.md`.
9. Las pruebas que necesitan Ollama se marcan con un marcador de pytest y se pueden saltar; las demás usan dobles de prueba del cliente LLM.

## Fase 3: preparación de la integración con UiPath (lado Python)

1. Autenticación por API key en header para los endpoints que consume UiPath. La clave en `.env`.
2. `docs/uipath-integration.md`, guía para que Alejandro construya, en este orden:
    1. Cómo exponer la API local a UiPath Automation Cloud (túnel o despliegue gratuito), con advertencia de que Smart App Control puede bloquear el binario del túnel y cómo verificarlo.
    2. Contrato exacto de POST /triage y POST /triage/{id}/feedback con ejemplos de request y response.
    3. Robot serverless (proyecto Cross-platform): HTTP Request a /triage, credenciales y URL desde Orchestrator Assets, reintentos con espera, creación de incidente en ServiceNow vía Table API con svc_triage2, deduplicación usando la idempotency key.
    4. Proceso en Maestro: entrada, robot de triage, compuerta por confianza, tarea en Action Center, robot de acción, feedback a la API.
    5. Manejo de fallos: API caída, JSON inválido, ServiceNow caído, excepción duplicada.
3. Script de demo `scripts/demo_seed.py` que envía 5 excepciones representativas para la grabación.

## Fase 4: cierre

1. Dockerfile de la API y `docker-compose.yml` con api y db. Ollama sigue en el host y la API lo alcanza por host.docker.internal. `docker compose up` debe levantar todo en una máquina limpia.
2. Base de datos separada para pruebas, para que pytest no escriba en la de desarrollo.
3. Runner de migraciones simple (registro de cuáles se aplicaron) o Alembic; decide, justifica y registra.
4. GitHub Actions: pytest en cada push con un servicio pgvector/pgvector:pg17; las pruebas que requieren Ollama se saltan en CI.
5. README en inglés: problema, arquitectura (diagrama mermaid), cómo correrlo, resultados medidos con enlace al script que los produce, limitaciones conocidas y la nota de asistencia de IA.
6. `docs/decisions.md` completo.
7. `docs/guia-de-estudio.md` en español: por cada módulo, qué hace, por qué está hecho así, qué preguntaría un entrevistador y una respuesta modelo corta. Al final, 40 preguntas técnicas repartidas en: LLMs y prompting, RAG, agentes, evaluación y operación, seguridad, integración y diseño de sistemas (cómo escalar a 10 000 excepciones diarias). Cada respuesta debe apuntar a un archivo concreto del repo.

## Definición de terminado

1. `docker compose up` levanta API y base; pytest en verde local y en CI.
2. `docs/results.md` con recall@k, exactitud reglas contra LLM por categoría, latencia y costo, todo reproducible con scripts.
3. Demo de punta a punta posible siguiendo `docs/uipath-integration.md`.
4. README, decisiones y guía de estudio completos.
5. Ningún secreto en el historial de git.
