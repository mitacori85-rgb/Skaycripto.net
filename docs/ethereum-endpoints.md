# Ethereum Sepolia — API Beta 0.5.1
Todas las consultas son de solo lectura y comprueban chain ID 11155111 antes de solicitar el dato.
- GET /health — disponibilidad del servidor.
- GET /sepolia/status — estado de Sepolia, con caché de 30 segundos.
- GET /v1/network — bloque actual de Sepolia.
- GET /v1/blocks/latest — metadatos del último bloque.
- GET /v1/gas — estimación del precio del gas (wei/gwei).
- GET /v1/wallet/{address} — saldo público exacto en wei y ETH de prueba.
- GET /v1/transactions/{tx_hash} — recibo de una transacción pública existente; 404 si no está disponible.
- GET /beta/shield — demostración criptográfica fuera de cadena con claves efímeras.
- POST /auth/nonce; POST /auth/verify; GET /auth/me; POST /auth/logout — SIWE de pruebas.
- Las colecciones Investing son datos ficticios.
No hay rutas de envío de transacciones ni custodia. No introducir semillas ni claves privadas.
Las consultas /v1 se limitan a 30/min por proceso; los errores RPC no contienen credenciales.
