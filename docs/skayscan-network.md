# SkayScan — perfil de red y administración

SkayScan es la capa de consulta privada de Skaycripto Lab. Identidad: SkayScan; entorno: staging; red subyacente: Ethereum Sepolia (11155111, 0xaa36a7). No es una blockchain independiente, no emite monedas reales ni modifica el consenso de Ethereum.

## Interfaces y separación de credenciales

| Servicio | Interfaz | Control |
| --- | --- | --- |
| FastAPI | GET /health | Público |
| Sepolia | GET /sepolia/status | RPC permitido, consulta de cadena |
| SkayScan | GET /v1/skayscan/status, /network, /block/latest, /shield | Bearer de servicio con caducidad |
| Etherscan MCP | GET /beta/web3/etherscan/status | Modo keyless y cuota; otros datos requieren SIWE |
| Etherscan REST V2 | consulta fija eth_blockNumber, chainid=11155111 | ETHERSCAN_API_KEY privada, deshabilitada hasta confirmación de plan gratuito |
| MetaMask | SIWE | Identidad de usuario separada del Bearer; nunca solicitar semilla |
| Quantum Shield | GET /beta/shield | Demostración ECDSA + ML-DSA-65 fuera de cadena, sin custodia |
| SoChain | BTCTEST para las pruebas | Consultas de solo lectura |
| Workers AI / Claude Gateway | status de configuración | Mantener inferencia desactivada sin autorización de costo |

Cada proveedor tiene credenciales independientes. No guardarlas en GitHub, no exponerlas en consultas, logs, MCP, capturas o prompts. No confundir configuración con conectividad comprobada.

## Administración

- GitHub: preparar rama y PR contra feature/claude-gateway-staging. Ejecutar la suite con Python 3.12 y Node 22 sin secretos.
- Railway: proyecto Skaycripto Lab, servicio skaycripto-api, staging, Dockerfile.beta, healthcheck /health. Mantener un trabajador y el modo de descanso actual. Verificar facturación y no cambiar plan.
- Dominio: usar https://skaycripto-api-staging.up.railway.app como alternativa cuando el DNS personalizado no se haya validado. El objetivo es https://api.skaycripto.net; obtener los registros CNAME y TXT de Railway y configurar exclusivamente la zona autorizada en Cloudflare. Confirmar propiedad y certificado antes de usar el dominio. No comprar dominio o certificados.
- Claude Code: desde el checkout de staging, revisar CLAUDE.md y .claude/settings.json. Aprobar solo el MCP local skaycripto-audit, ejecutar inspect_components y las comprobaciones offline. El inventario es presencia de archivos, no prueba de red. No iniciar inferencia ni conectar MCP remotos sin autorización y revisión de sus permisos.

## Pruebas y límites

Las pruebas usan claves efímeras, proveedores simulados y semántica de solo lectura. El estado en vivo se verifica por separado con respuestas reales; un DNS fallido o una cuota agotada se reportan explícitamente. No aceptar cargos, realizar transacciones ni convertir esta red de prueba a producción.
