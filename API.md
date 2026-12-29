# API experimental de Skaycripto Lab

Solo pruebas, sin dinero real. No hay custodia, depósitos, retiros, contratos ni métodos de envío de transacciones.
 
## Ejecución
Python 3.12: pip install -r requirements.txt; uvicorn app:app --port 8000.
Pruebas: python -m unittest -v test_auth.

Railway construye el Dockerfile y usa PORT. PUBLIC_ORIGIN puede fijarse a la URL HTTPS oficial (sin slash final); si no se define, se utiliza RAILWAY_PUBLIC_DOMAIN. En local, http://localhost:8000.

## Rutas
- GET /health: estado del servidor.
- GET /sepolia/status: consulta real, de solo lectura, eth_chainId y eth_blockNumber por RPC HTTPS. Rechaza cualquier red distinta de 11155111. SEPOLIA_RPC_URL puede configurarse como variable privada; predeterminado: endpoint público de PublicNode.
- POST /auth/nonce: JSON address; devuelve nonce y mensaje ERC-4361 completo, generado por el servidor.
- POST /auth/verify: JSON nonce, message, signature; firma EIP-191 del mensaje exacto con MetaMask personal_sign. El mensaje contiene dominio, URI, red, fecha, nonce y caducidad. Solo billeteras EOA, no contratos ERC-1271.
- GET /auth/me: Authorization: Bearer <access_token>.
- POST /auth/logout: invalida el token, responde 204.

Ejemplo de uso desde una interfaz alojada en el mismo origen: solicitar eth_requestAccounts, comprobar eth_chainId (0xaa36a7), obtener el desafío del servidor, convertir su mensaje UTF-8 a hexadecimal y pedir personal_sign con [mensajeHex, address]. Enviar los tres campos a /auth/verify. Nunca pedir claves privadas ni frases semilla. No usar eth_sendTransaction.

## Seguridad y límites
Nonce aleatorio de un solo uso (5 min); sesión opaca aleatoria (15 min), solo su hash SHA-256 se almacena en memoria. Sin JWT ni refresh; volver a firmar al expirar. Sin claves de billetera en el servidor. El reinicio elimina desafíos y sesiones. Usar una instancia y un solo worker. No persistir tokens en localStorage; no registrar firmas, tokens ni URL RPC privada. El cliente debe verificar el origen y la red antes de firmar. La autenticación demuestra control de dirección, no identidad legal. SIWE: https://eips.ethereum.org/EIPS/eip-4361.

No apto para producción: requiere almacenamiento compartido y rate limiting robusto, auditoría, monitoreo y pruebas adicionales. No se implementa Quantum Shield ni token SKY real.

