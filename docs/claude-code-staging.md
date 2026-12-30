# Claude Code — preparación de staging sin consumo de proveedores

## Arranque controlado

1. Instalar Claude Code de acuerdo con https://code.claude.com/docs/en/setup y verificar `claude --version`. No instalarlo dentro del contenedor FastAPI ni iniciar una sesión de inferencia si no se ha aprobado el consumo.
2. Desde una copia de esta rama, con Python 3.12 y Node 22, instalar las dependencias de desarrollo: `python -m pip install -r api/requirements.txt`. Para ejecutar pruebas: `python scripts/run_offline_checks.py`.
3. `CLAUDE.md` define alcance, arquitectura y validaciones; `.claude/settings.json` inicia en plan y no aprueba en bloque MCP. Son defensas de apoyo, no un aislamiento de secretos frente a ejecución de shell. Usar un checkout sin credenciales reales, no desactivar permisos.
4. `.mcp.json` declara un único MCP local de solo lectura. Aprobar exclusivamente `skaycripto-audit` cuando el cliente lo solicite y ejecutar `inspect_components`. El resultado es un inventario local, no conectividad. El servidor no puede leer archivos arbitrarios, ejecutar comandos, llamar a internet ni emitir transacciones.
5. GitHub y Railway se administran mediante sus conexiones autorizadas independientes. Si se necesita Claude Code con esos MCP remotos, revisar permisos de cada servidor y configurarlos manualmente, sin autorizar acciones de escritura ni despliegues de forma automática. Railway documenta `railway mcp install --agent claude-code --remote`; no ejecutar sin una cuenta autenticada y revisión de permisos. Etherscan y SoChain ya se integran a través de adaptadores FastAPI restringidos; no dar a Claude acceso directo que evada esas listas permitidas.

## Cloudflare AI Gateway

Claude Code es un cliente de desarrollo distinto del router FastAPI `/ai/claude/chat`.
- Documentación oficial: https://developers.cloudflare.com/ai-gateway/integrations/coding-agents/claude-code/ .
- El endpoint base Anthropic es `https://gateway.ai.cloudflare.com/v1/<ACCOUNT_ID>/<GATEWAY_ID>/anthropic`; el cliente añade la ruta de la API. Mantener las credenciales fuera de GitHub, usar un gestor de secretos y revisar BYOK, registro y facturación. Nunca configurar Unified Billing automáticamente. La configuración de Claude Code puede requerir credenciales distintas del adaptador FastAPI: seguir las instrucciones oficiales para la modalidad contratada.
- No activar inferencia ni abrir una sesión mediante el gateway hasta confirmar monetización y autorización separada; no hay garantía de inferencia gratuita. `GET /ai/claude/status` es configuración local, `connected:null` no es una conexión verificada.
- Railway debe mantener `SKAY_CLAUDE_ENABLED=false` y `SKAY_AI_ENABLED=false`. Los secretos del gateway/proveedor se configuran por el dueño en un canal seguro cuando se apruebe; nunca por PR. Revisar `CLAUDE_GATEWAY.md`.

## Matriz de verificación (offline antes de desplegar)

| Área | Prueba mínima |
| --- | --- |
| FastAPI | health/rutas, límites, entradas inválidas |
| Sepolia | 11155111, bloqueo de otra cadena, RPC simulado |
| MetaMask | SIWE firma efímera, nonce, replay, logout |
| Service Bearer | token caducado, acceso denegado, GET limitado |
| Quantum Shield | firma válida, alteración, replay, ML-DSA-65 experimental |
| Etherscan | transporte simulado, cuota y errores, no reintento automático |
| SoChain | REST/MCP simulados, validación de red, sin broadcast |
| Workers AI / Claude | desactivados sin credenciales, autenticación, transporte simulado, límites |
| Skay Bounty | acceso por dueño/revisor; demo sintética; cifrado y fallo cerrado |
| Cliente MCP | handshake stdio, inventario, rechazo de nombres y argumentos desconocidos |

La suite corre en GitHub Actions con runner estándar de repositorio público, sin secretos y sin tareas contra Railway. Instalación de dependencias usa la red; las pruebas Python bloquean conexiones y resolución DNS. Los tests JS existentes son locales. No se garantiza seguridad absoluta de ejecución por el guard de Python; revisar cambios en la suite.

## Gate de Railway y DNS

- Proyecto Skaycripto Lab: entorno staging, servicio skaycripto-api. Rama desplegada: `feature/claude-gateway-staging`.
- No fusionar automáticamente el PR ni cambiar la rama; revisar CI y consumo del proyecto antes de cualquier build/redeploy. Un estado SLEEPING no equivale a SUCCESS ni confirma respuesta HTTP. Las consultas HTTPS pueden despertar el servicio y consumir recursos.
- Tras aprobación de consumo, comprobar `/health`, `/sepolia/status`, `/beta/shield`, `/ai/status`, `/ai/claude/status`, `/beta/bounty/status` y `/beta/sochain/networks`; Etherscan únicamente si hay cuota. No realizar POST de IA ni transferencias.
- Para el dominio `api.skaycripto.net`, copiar CNAME y TXT exactos del panel Railway a Cloudflare DNS (DNS only inicialmente). Verificar que Railway indique propiedad validada y certificado emitido; luego, si se usa proxy, Full (strict). No comprar dominio, certificados o planes. No confundir una entrada Railway con un dominio operativo.
- No activar Bounty privado sin almacenamiento cifrado y revisión de operación; seguir SKAY_BOUNTY.md. No enviar reportes reales a IA.

Rollback: mantener la rama actual y revertir únicamente el PR de integración si se aprueba su merge; no eliminar datos ni alterar claves.
