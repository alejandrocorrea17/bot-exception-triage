# Guía de estudio

> Documento en construcción. Las secciones por módulo y las 40 preguntas se completan en la Fase 4.

## Pendiente de revisión por el autor: runbooks

Los runbooks de [data/runbooks/](../data/runbooks/) los redactó un asistente de IA a partir de conocimiento general de UiPath. Antes de usarlos en evaluación o en entrevistas, revísalos contra tu experiencia real: pasos que tú no harías, acciones que en tu equipo se resolvían distinto o detalles de Orchestrator que no cuadran con la versión que usas.

Prioridad **alta**: contienen juicios de criterio que un entrevistador puede cuestionar.

| Runbook | Por qué revisarlo |
|---|---|
| [selector-element-not-ready.md](../data/runbooks/selector-element-not-ready.md) | Categoría selector con acción `retry`. ¿Es así como lo resolverías, o lo tratarías como timeout? |
| [timeout-persistent-system-slowness.md](../data/runbooks/timeout-persistent-system-slowness.md) | Categoría timeout con acción `check_system_status`. El umbral de "más de un robot en 30 minutos" es inventado. |
| [timeout-api-call.md](../data/runbooks/timeout-api-call.md) | La regla de idempotencia antes de reintentar. ¿Cómo lo manejan en la práctica? |
| [credentials-account-locked.md](../data/runbooks/credentials-account-locked.md) | "Pausar la cola primero". ¿Tu equipo tenía permiso para hacerlo, o lo hacía otra área? |
| [business-duplicate-or-invalid-value.md](../data/runbooks/business-duplicate-or-invalid-value.md) | La distinción entre dato de negocio y error de transformación del propio robot. |
| [system-down-connection-refused.md](../data/runbooks/system-down-connection-refused.md) | La frontera entre `system_down` y `robot_infrastructure` cuando solo falla la máquina del robot. |

Prioridad **normal**: procedimientos estándar, revisar que no haya errores.

- [selector-dynamic-attributes.md](../data/runbooks/selector-dynamic-attributes.md)
- [selector-app-ui-update.md](../data/runbooks/selector-app-ui-update.md)
- [timeout-slow-page-load.md](../data/runbooks/timeout-slow-page-load.md)
- [credentials-password-expired.md](../data/runbooks/credentials-password-expired.md)
- [credentials-orchestrator-asset.md](../data/runbooks/credentials-orchestrator-asset.md)
- [business-missing-mandatory-field.md](../data/runbooks/business-missing-mandatory-field.md)
- [system-down-http-5xx.md](../data/runbooks/system-down-http-5xx.md)
- [infra-logon-session-executor.md](../data/runbooks/infra-logon-session-executor.md)
- [infra-disconnected-orchestrator.md](../data/runbooks/infra-disconnected-orchestrator.md)
- [infra-disk-memory.md](../data/runbooks/infra-disk-memory.md)

Si cambias la acción recomendada de algún runbook, cambia también la línea `**Recommended action:**`: la ingesta la guarda como metadato.
