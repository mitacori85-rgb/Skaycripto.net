# Skaycripto API 0.4
Ver docs/integracion-api.md y docs/despliegue-railway.md en la raíz del
paquete para instalar y desplegar el laboratorio. Solo modo de prueba.
La API carece de claves privadas de firma, funcionalidades de envío de ETH
y capacidades de depósito/retiro. La autentificación de la API no autoriza
transferencias ni verifica titularidad de MetaMask.

## Endpoints autenticados (X-API-Key)
- GET /v1/status
- GET /v1/shield/public-key (claves públicas del LABORATORIO)
- POST /v1/verify o /v1/shield/verify (ECDSA + ML-DSA-65)
- GET /v1/sepolia/status o /v1/network
- GET /v1/transactions/{tx_hash}
- GET /v1/wallet (solo dirección pública configurada y red de prueba)
- GET /v1/optimization (informe histórico)

GET /health es público y no consulta la red. /lab y /docs son opcionales y
se deshabilitan por defecto en Docker. El panel local usa un proveedor
MetaMask inyectado si está disponible, solicita permiso para leer su
dirección y no firma ni cambia la red. No conserva la API key en almacenamiento.

El servidor verifica dominios, cuenta de laboratorio, caducidad, mensajes
canónicos y dos firmas; no consume nonces. Aplica límites de cuerpo y
solicitudes por proceso, autenticación hash de API key, respuestas sin
caché y validación del chain ID. No sustituye una auditoría, un firewall,
un servicio de custodia o un sistema financiero seguro.

## Autenticación SIWE (v0.4, staging)
1. POST /v1/siwe/challenge con {"address":"0x..."}.
2. Firmar exactamente el campo message usando personal_sign en una EOA de
   pruebas de Sepolia, sin enviar una transacción.
3. POST /v1/siwe/verify con nonce y signature (firmas EIP-191).
4. GET /v1/siwe/me con Authorization: Bearer <access_token>.
El origen fijo SKAY_SIWE_ORIGIN debe corresponder al dominio HTTPS del
servicio. Por defecto es https://skaycripto-api-staging.up.railway.app.
Nonces de un solo uso de 5 minutos y sesiones en memoria de 15 minutos.
Solo una réplica/worker; un reinicio invalida las sesiones.
No admite EIP-1271 ni autoriza transferencias. El token SIWE no sustituye
la clave API de los endpoints de laboratorio. ML-DSA-65 sigue siendo
una verificación experimental fuera de cadena e independiente de SIWE.

Pruebas: cd api && python -m unittest test_api test_siwe -q.

## Panel público (v0.4.1)
GET / muestra el estado de la API y conexión de solo lectura a Sepolia.
GET /v1/public/status incluye exclusivamente datos públicos (bloque,
chain ID, disponibilidad y versión), con una caché de 30 segundos.
El botón MetaMask solicita la cuenta, exige Sepolia, solicita firma
SIWE mediante personal_sign y verifica una sesión Bearer.
El token se conserva exclusivamente en memoria del navegador.
POST /v1/siwe/logout revoca la sesión. Un cambio de cuenta o red cierra
el acceso. No se cambia automáticamente la red, no se firman transacciones.
