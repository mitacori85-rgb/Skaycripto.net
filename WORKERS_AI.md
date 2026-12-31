# Cloudflare Workers AI — Skaycripto, staging experimental

Auditado el 31/12/2026. Base: `feature/claude-gateway-staging`
(`a3bc78c67d724704bd0a4bde3afca312317b4ffc`), fuente configurada de Railway staging.
La versión declarada en beta.py es 0.6.10-beta, no 0.6.5. Se conserva esa base
para no perder cambios posteriores. Se incorporan selectivamente el contrato
Chat Completions y la barrera de cuota de feature/workers-ai-chat-completions,
sin fusionar ramas.

## Política sin inferencia ni cargos

```dotenv
# Plantilla local: no sobrescribir secretos existentes con valores vacíos.
CLOUDFLARE_ACCOUNT_ID=
CLOUDFLARE_API_TOKEN=
AI_GATEWAY_ID=skaycripto-ai-gateway-beta
CLOUDFLARE_AI_GATEWAY_ID=skaycripto-ai-gateway-beta
WORKERS_AI_ENABLED=false
SKAY_AI_ENABLED=false
SKAY_AI_FREE_PLAN_CONFIRMED=false
SKAY_CLAUDE_ENABLED=false
AI_MOCK_MODE=true
QUANTUM_SHIELD_EXPERIMENTAL=true
CHAIN_ID=11155111
```

- AI_MOCK_MODE es true por defecto; cualquier valor distinto de false bloquea
  llamadas externas de ambos adaptadores. Las rutas protegidas devuelven
  fixtures locales identificadas con simulated=true, sin enviar prompts.
- WORKERS_AI_ENABLED=false bloquea inferencia real aunque SKAY_AI_ENABLED=true.
  La variable existente SKAY_AI_ENABLED debe ser true de forma explícita y
  SKAY_AI_FREE_PLAN_CONFIRMED=true también; esto último es solo una declaración
  manual, no una garantía de coste. No cambiar estos flags sin autorización.
- AI_GATEWAY_ID y CLOUDFLARE_AI_GATEWAY_ID, si se configuran, deben coincidir con
  skaycripto-ai-gateway-beta. El adaptador de Claude exige además sus credenciales
  propias y SKAY_CLAUDE_ENABLED=true para inferencia real.
- SKAY_AI_ADMIN_KEY es una credencial administrativa independiente de mínimo 32
  caracteres; se usa mediante X-Skay-AI-Key aun en modo simulado. No reutilizar
  tokens de servicio de solo lectura, sesiones SIWE ni tokens Cloudflare.
- CHAIN_ID y QUANTUM_SHIELD_EXPERIMENTAL expresan la política de despliegue;
  la implementación existente fija Sepolia 11155111 y el escudo experimental
  off-chain en código, no depende de estas variables. No se modifica.
- No guardar secretos reales en Git. Usar variables selladas de Railway cuando
  proceda. Nunca enviar claves privadas, cuentas, tokens ni datos personales.
- No habilitar servicios de pago ni desplegar automáticamente esta rama.

## Rutas FastAPI

| Ruta | Comportamiento en modo mock |
|---|---|
| GET /ai/status | Estado local; connected=null, inference_enabled=false |
| GET /ai/permissions | Admin; no consulta de metadatos; simulated=true |
| POST /ai/chat, /ai/security, /ai/blockchain | Admin; fixture local sin inferencia |
| GET /ai/claude/status | Estado local, no conexión |
| POST /ai/claude/chat | Admin; fixture local sin inferencia |

Cuando exista aprobación separada para llamadas externas, Workers AI usa el
endpoint fijo /client/v4/accounts/{account_id}/ai/v1/chat/completions, Bearer,
modelo @cf/google/gemma-4-26b-a4b-it. Claude usa el gateway Anthropic explícito
con BYOK. No hay fallback automático ni reintentos. Los límites por proceso
(5 Workers, 3 Claude; 128 tokens por respuesta solicitada) se reinician y
no son límites de facturación. No se verifica aquí disponibilidad de modelos,
permisos reales, cuota o plan de Cloudflare.

## Pruebas offline

```sh
python -m unittest -v test_workers_ai test_claude_gateway
```

26 pruebas pasaron localmente (FastAPI 0.141.1, httpx 0.28.1, Pydantic 2.13.4).
El Dockerfile.beta incorpora las pruebas con las dependencias del proyecto.
La imagen completa y la regresión de la aplicación no se ejecutaron localmente
por falta de las dependencias Ethereum; queda pendiente verificar con las
versiones fijadas antes de cualquier despliegue. No se llamó a proveedores.

## Railway — observación de solo lectura

Proyecto Skaycripto Lab / staging: API online, despliegue SUCCESS, fuente
feature/claude-gateway-staging. Sin cambios pendientes observados.
El servicio EVM independiente 784650 está online, con un despliegue reciente
FAILED y una advertencia; no se modifica. Se verificaron nombres de variables,
no sus valores: CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN,
CLOUDFLARE_AI_GATEWAY_ID, SKAY_AI_ADMIN_KEY, SKAY_AI_ENABLED,
SKAY_AI_FREE_PLAN_CONFIRMED y SKAY_CLAUDE_ENABLED están presentes.
No se observaron AI_MOCK_MODE, WORKERS_AI_ENABLED ni AI_GATEWAY_ID.
Las credenciales CLOUDFLARE_AI_GATEWAY_TOKEN y ANTHROPIC_API_KEY no aparecen.
No se generaron claves, modificaron variables, desplegó ni ejecutó inferencia.

Antes de despliegue autorizado: revisar flags y secretos sin copiarlos,
ejecutar regresión local completa, comprobar /health, /sepolia/status, /beta/shield,
SIWE y ambos status IA sin inferencia. El estado SUCCESS no certifica los
flags actuales ni la conectividad real a Cloudflare.

Referencias:
- https://developers.cloudflare.com/workers-ai/configuration/open-ai-compatibility/
- https://developers.cloudflare.com/ai-gateway/usage/providers/anthropic/
- https://developers.cloudflare.com/workers-ai/platform/pricing/
