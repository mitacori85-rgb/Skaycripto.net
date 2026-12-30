# Skaycripto Beta 0.6.4 — laboratorio de Sepolia

Rama de despliegue: `beta-launch`. `Dockerfile.beta` ejecuta `beta:app` con un trabajador; el código anterior en `api/` se conserva como laboratorio separado. Todo el portal es de pruebas y no realiza operaciones financieras reales.

## Módulos

| Ruta | Función | Acceso |
|---|---|---|
| `/` | Portal Beta e integración MetaMask | Público |
| `/health` | Salud y versión | Público |
| `/sepolia/status` | Chain ID y bloque reciente | Público, caché |
| `/auth/nonce`, `/auth/verify`, `/auth/me`, `/auth/logout` | SIWE de cuenta EOA, 5 min desafío, 15 min sesión | Firma local de billetera |
| `/beta/web3/wallet` | Saldo ETH de Sepolia en wei y nonce público | SIWE |
| `/beta/web3/blocks/{number}` | Bloque por número decimal o latest | Público |
| `/beta/web3/transactions/{tx_hash}` | Recibo, estado EVM y gas usado | Público |
| `/beta/web3/contracts/{address}` | Presencia y tamaño del código | Público; no certifica contrato |
| `/beta/web3/tokens/{contract_address}?standard=erc20` | balanceOf en unidades base para la cuenta autenticada; también erc721 y erc1155 (requiere token_id) | SIWE; no certifica estándar |
| `/beta/collections` | Cuatro colecciones ficticias de inversión | Público |
| `/beta/shield` | Demostración ECDSA + ML-DSA-65, alteración y repetición rechazadas | Público, claves efímeras |
| `/docs` | Documentación interactiva de API | Público |

Las consultas solo se realizan contra Sepolia (11155111). El módulo de lecturas valida la cadena, limita métodos JSON-RPC a una lista de lectura, restringe el tamaño de respuesta, tiempos de espera, concurrencia y tasa global (30 consultas/minuto por proceso). Nunca acepta RPC arbitrario, semilla, clave privada, órdenes, fondos ni transacciones. Los saldos grandes se devuelven como cadenas para conservar la precisión. El código detectado puede pertenecer a distintas clases de cuentas y no implica que sea seguro.

El origen SIWE se comprueba con una lista fija del servidor, no con Host. El par de URL Railway y api.skaycripto.net se permite explícitamente cuando Railway configura cualquiera de las dos como URL principal; cualquier otro despliegue acepta exclusivamente su origen configurado. El CNAME y TXT del dominio personalizado deben completarse en el proveedor DNS antes de utilizarlo con HTTPS. La firma se mantiene separada de Quantum Shield.

## Pruebas locales reproducibles

```sh
pip install -r requirements.txt cryptography==50.0.0
python -m unittest -v test_beta test_auth test_web3_read test_status test_endpoints
node --check beta.js
uvicorn beta:app --port 8000
```

MetaMask requiere un entorno HTTPS o localhost y Sepolia seleccionada. No se incluye un token propio ni un contrato desplegado: emitir activos o automatizar operaciones on-chain exige una habilitación de cartera de pruebas y revisión separada. El módulo de token es exclusivamente un lector de contratos existentes. No hay recomendaciones financieras ni cotizaciones auténticas.

## Auditoría preliminar (29 dic 2026)

- GitHub: permisos de lectura y escritura; rama activa beta-launch, no main. Se preserva main.
- Railway: servicio de staging existente, un trabajador, Dockerfile.beta, healthcheck /health, sin servicios adicionales. Plan de prueba: no se aceptan cargos ni se sube de plan.
- Estado inicial comprobado: API, Sepolia real, SIWE con cuenta efímera (firma, repetición, sesión revocada), colecciones simuladas y prueba criptográfica. No se usó una cartera personal ni dinero real.
- Dominio api.skaycripto.net pendiente de DNS, titularidad y certificado; URL Railway operativa.
- Nuevas pruebas: acceso anónimo, saldo preciso, bloque faltante, recibo inválido, entradas malformadas, ERC-20/721/1155, red incorrecta, respuesta RPC inválida y origen SIWE no autorizado.
- Limitaciones: sesiones y rate limits volátiles y de un solo proceso; no EIP-1271 para carteras de contrato; no auditoría profesional independiente, SCA exhaustiva ni prueba manual con extensión MetaMask; no datos financieros reales. Quantum Shield es una demostración local y **no** protege una wallet Ethereum ni garantiza resistencia poscuántica en cadena. Mantener solo staging.

Referencias: [JSON-RPC Ethereum](https://ethereum.org/es/developers/docs/apis/json-rpc/), [EIP-4361](https://eips.ethereum.org/EIPS/eip-4361).

## Cambios 0.6.2 (propuesta de endurecimiento)

- `/sepolia/status` comparte el cliente RPC de solo lectura con el explorador: tamaño y tiempo limitados, lista permitida de métodos y comprobación estricta de la cadena y del bloque. `checked_at` indica el momento de la consulta real, incluyendo respuestas desde caché.
- El navegador valida origen, dirección y nonce del desafío SIWE antes de solicitar la firma. Las peticiones HTTP tienen límite de 25 segundos y las respuestas antiguas no pisan las consultas nuevas. El tiempo mostrado proviene del servidor; si falla una consulta, se oculta el dato anterior.
- Los rechazos por límite de solicitudes indican `Retry-After` y no son almacenables en caché; las solicitudes demasiado grandes tampoco se almacenan.
- `test_status.py` comprueba éxito, caché, fallo y recuperación, respuestas inválidas y ausencia de métodos de envío. No requiere red, fondos o secretos.

El servidor activo debe seguir en staging. Antes de integrar al servicio, ejecutar la suite y revisar la propuesta; después del despliegue comprobar `/health`, `/sepolia/status`, `/beta/shield` y el acceso real con MetaMask. No cambiar DNS o aceptar cargos sin autorización.



## Cambios 0.6.3 — endpoints consolidados y seguridad

- Se fusionó la funcionalidad de beta-sepolia-endpoints con beta-launch sin regresar a la versión 0.5.1: /v1/network, /v1/blocks/latest, /v1/gas, /v1/wallet/{address} y /v1/transactions/{tx_hash}.
- El gas y el saldo público también se pueden consultar desde el explorador. Los valores wei, gwei y ETH se representan como cadenas exactas y las lecturas públicas no acreditan propiedad.
- El mismo cliente RPC limitado verifica Sepolia en todas las consultas. Los endpoints /v1 y /beta/web3 comparten cuota de 30/min por proceso; se conserva el caché de estado.
- SIWE rechaza campos de entrada no definidos, omite detalles de validación, invalida desafíos después de tres firmas incorrectas y mantiene sesión revocable. Se añaden cabeceras anti-frame y política no-referrer.
- Suite ampliada a 44 pruebas locales (sin RPC real para los casos deterministas) y comprobación de sintaxis JS. GitHub Actions usa únicamente runner estándar del repositorio público, sin secretos ni despliegue automático desde el workflow.
- Railway tenía un cambio de fuente staged dirigido a la rama divergente antigua; **no aceptar ese cambio sin reconciliarlo**. No aplicar ni descartar modificaciones pendientes ajenas a esta integración. El dominio personalizado sigue pendiente de verificación.
- Documentación de las rutas: [Ethereum endpoints](docs/ethereum-endpoints.md). Quantum Shield sigue siendo una demostración experimental y no protege MetaMask ni autoriza operaciones reales.

## Ajuste 0.6.4
Se mantiene la consolidación 0.6.3 sin regresiones y se restaura GET /v1/public/status para enlaces y monitores antiguos. Reutiliza la misma caché Sepolia, validación de cadena y límite de consultas de /v1; no expone datos privados.

## 0.6.5-beta — Etherscan MCP (solo investigación en Sepolia)

El servicio utiliza el transporte HTTP de MCP, no necesita Node ni mcp-remote.
Modo predeterminado: `ETHERSCAN_MCP_MODE=keyless`. Usa el endpoint oficial
`https://mcp-keyless.etherscan.io/mcp`. Para deshabilitar: `disabled`.
Para usar el endpoint autenticado, define explícitamente
`ETHERSCAN_MCP_MODE=authenticated` y `ETHERSCAN_API_KEY` como variable privada
de Railway. No incluyas la clave en GitHub, frontend ni URL. El uso autenticado
depende del plan y no se activa automáticamente. Verifica términos y cuotas antes
de cualquier uso comercial; esta beta es exclusivamente para investigación.

- `GET /beta/web3/etherscan/status`: verificación pública del catálogo y saldo de prueba.
- `GET /beta/web3/etherscan/balance/{address}`: saldo (wei).
- `GET /beta/web3/etherscan/transactions/{address}`: historial, page y limit.
- `GET /beta/web3/etherscan/transfers/{address}`: ERC-20/721/1155, page y limit.
- `GET /beta/web3/etherscan/contracts/{address}/source` y `/abi`: datos de contrato.
- `GET /beta/web3/etherscan/transactions/status/{tx_hash}`: estado.
- `GET /beta/web3/etherscan/logs/{address}?start=...&end=...`: eventos, máximo 5000 bloques.

Salvo status, las consultas necesitan sesión SIWE. El servidor fuerza chainid
11155111, usa una lista cerrada de herramientas, una operación simultánea,
seis operaciones por minuto por proceso, respuestas de tamaño limitado y
timeout. No se reenvían credenciales de usuario. Los resultados son datos no
confiables para interpretación, no certificaciones ni asesoría financiera.
Etherscan complementa el RPC y permanece independiente del Quantum Shield
experimental; no firma, no emite transacciones y no custodia fondos.

## Beta 0.6.10 — SoChain REST y MCP (staging)

La rama activa de Railway es `feature/claude-gateway-staging`. Se conserva Sepolia, SIWE, Etherscan, Quantum Shield experimental y los módulos previos. SoChain consulta redes UTXO distintas de Ethereum, no reemplaza el RPC de Sepolia.

- `GET /beta/sochain/networks`: redes, herramientas y modo.
- `GET /beta/sochain/{transport}/network/{network}`: conectividad real, altura y hash de bloque; público, caché de 60 segundos.
- `GET /beta/sochain/{transport}/balance/{network}/{address}`: saldo de dirección pública.
- `GET /beta/sochain/{transport}/block/{network}/{block}`: altura o hash de bloque.
- `GET /beta/sochain/{transport}/transaction/{network}/{tx_hash}`: estado de transacción.

Los últimos tres requieren sesión SIWE; la sesión no se reenvía a SoChain. Selecciona `rest` o `mcp`; redes BTC, LTC, DOGE, ZEC y BTCTEST, LTCTEST, DOGETEST, ZECTEST (Zcash transparente). La UI inicia en BTCTEST. Acceso exclusivamente keyless, sin cuenta, clave API, compras o modo autenticado; no se aceptan URLs ni herramientas arbitrarias, envíos o firmas. Las redes principales son consultas públicas, no transacciones. Se contabilizan hasta 16 solicitudes upstream/minuto y 240/día por proceso (incluyendo hasta cuatro por operación MCP); una instancia, reinicio reinicia el contador. Sin reintentos automáticos. Respuestas limitadas a 512 KB. Si se agota la cuota o el proveedor falla, se devuelve 429 o 503, sin migrar a pago.

Pruebas: `python -m unittest -v test_sochain`. Documentación del proveedor: https://sochain.com/agents y https://sochain.com/api.


### Etherscan: manejo de cuota del proveedor

Un error MCP con `details.httpStatus=429` o un HTTP 429 real activa una pausa preventiva por modo (una hora para cuota horaria, 24 horas para cuota diaria y un minuto para cuota desconocida, respetando un Retry-After numérico válido). No se repiten consultas durante esa pausa. El endpoint de estado responde HTTP 200 con `state=rate_limited`, `connected=false`, `live_balance_probe=false` y `retry_after_seconds`; los endpoints de datos responden 429 con Retry-After. Una respuesta inválida o fallo real mantiene HTTP 503. No se confunde el RPC de Sepolia con Etherscan; el explorador existente sigue disponible mediante `/sepolia/status` y las rutas de lectura de Sepolia. El contador se mantiene por proceso y se reinicia al reiniciar la instancia. No se cambian claves ni planes de pago.

### Corrección REST Etherscan API V2 para Sepolia

MCP y REST V2 son conectores distintos. MCP ya fuerza `chainid="11155111"` en las herramientas que consultan la cadena. La nueva consulta REST de solo lectura usa exclusivamente `GET https://api.etherscan.io/v2/api` con `chainid=11155111`, `module=proxy`, `action=eth_blockNumber` y la clave privada de entorno `ETHERSCAN_API_KEY`. No recibe parámetros arbitrarios ni escribe en cadena.

Ruta `GET /beta/web3/etherscan/v2/status`: sesión SIWE requerida, deshabilitada por defecto (`ETHERSCAN_V2_ENABLED=false`), sin llamadas al proveedor mientras esté deshabilitada. Solo habilitar con una clave que tenga acceso gratuito confirmado a Sepolia y al endpoint, sin comprar créditos. Las consultas están limitadas por el mismo presupuesto local de MCP, no hay reintentos automáticos, los HTTP 429 respetan la pausa y las respuestas no contienen la clave ni el texto upstream. No hay fallback a un plan pagado. El RPC de Sepolia y Quantum Shield experimental siguen independientes.

Pruebas sin red ni fondos: `python -m unittest -v test_etherscan_mcp` y `python -m unittest -v test_web3_read`. Ambas son obligatorias en Dockerfile.beta junto con las suites existentes. Las pruebas REST usan httpx.MockTransport; la firma híbrida es local y no representa protección de MetaMask en cadena.

### SkayScan API personalizada (staging)

Prefijo privado `/v1/skayscan`, exclusivamente GET con el Bearer de servicio existente (`SKAYCRIPTO_API_TOKEN`, expiración `SKAYCRIPTO_API_TOKEN_EXPIRES_AT`). No se rota la credencial existente ni se reenvía a terceros. Los límites globales y el presupuesto/cooldown de Etherscan V2 continúan aplicándose.

- `/status`: configuración y marca sin llamadas externas ni secretos.
- `/network`: estado del RPC Sepolia, con verificación de cadena.
- `/block/latest`: consulta Etherscan V2, fija exclusivamente Sepolia; devuelve estado deshabilitado sin llamar al proveedor hasta configurar la clave y habilitar el modo.
- `/shield`: demostración criptográfica experimental fuera de cadena, sin fondos ni emisión de transacciones.

La clave Etherscan debe ser creada por el titular en su portal oficial, agregada a Railway de forma privada como `ETHERSCAN_API_KEY`, y su plan gratuito confirmado antes de establecer `ETHERSCAN_V2_ENABLED=true`. No representa una nueva clave oficial de Etherscan ni una red independiente. La prueba local del router utiliza una credencial efímera y proveedores simulados; la suite existente de Docker incluye estas regresiones.
