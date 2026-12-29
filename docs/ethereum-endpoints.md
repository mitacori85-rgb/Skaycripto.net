# Skaycripto Beta 0.6.4 — Ethereum Sepolia

Todos los endpoints Web3 son de solo lectura y validan chain ID 11155111 antes de acceder al nodo. El portal, MetaMask/SIWE, ERC lectores y Quantum Shield experimental se mantienen.

## API pública

| GET | Función |
|---|---|
| /health | Disponibilidad y versión del servidor |
| /sepolia/status, /v1/network | Estado de Sepolia, bloque y hora real de observación, caché de 30 segundos |
| /beta/web3/blocks/{number}, /v1/blocks/latest | Metadatos públicos, hasta 10 hashes de transacciones, gas usado; /v1 usa fecha ISO y timestamp Unix |
| /beta/web3/gas, /v1/gas | Precio estimado de gas, wei y gwei como cadenas exactas; no es una orden ni se paga gas |
| /beta/web3/addresses/{address}, /v1/wallet/{address} | Saldo público exacto de ETH de Sepolia; no demuestra propiedad |
| /beta/web3/transactions/{tx_hash}, /v1/transactions/{tx_hash} | Recibo público, estado EVM y gas usado; 404 si no existe o sigue pendiente |
| /beta/web3/contracts/{address} | Presencia y tamaño del bytecode; no certifica seguridad |
| /beta/shield | ECDSA + ML-DSA-65 fuera de cadena, claves efímeras |
| /beta/collections | Colecciones Investing ficticias |

## API autenticada

- POST /auth/nonce, POST /auth/verify, GET /auth/me, POST /auth/logout: acceso SIWE limitado a Sepolia. El servidor no acepta semillas, claves privadas ni campos adicionales. Tres firmas incorrectas sobre el mismo desafío lo invalidan; solicitar otro es posible.
- GET /beta/web3/wallet: saldo y nonce de la cuenta autenticada.
- GET /beta/web3/tokens/{contract_address}: lectura balanceOf para ERC-20, ERC-721 y ERC-1155; requiere sesión SIWE; ERC-1155 requiere token_id. No certifica el estándar ni emite activos.

## Integración segura

La rama beta-sepolia-endpoints se originó antes de las mejoras 0.6.1/0.6.2. Se consolidaron sus cinco rutas /v1 sobre el mismo cliente RPC acotado de la rama beta-launch; no se volvió a desplegar su cliente independiente ni se duplicaron límites. Las rutas /v1 y /beta/web3 comparten el límite global de 30 consultas/minuto por proceso. No existe un endpoint de envío de transacciones ni un método RPC arbitrario. Conservar staging, un trabajador y el servicio existente.

Prueba: `python -m unittest -v test_beta test_auth test_web3_read test_status test_endpoints` y `node --check beta.js`.

Pendiente: titularidad DNS/HTTPS, prueba manual de MetaMask, auditoría profesional independiente y persistencia compartida. No se desplegó contrato ni token propio ni se adquirió infraestructura adicional.

## Ajuste 0.6.4
Se mantiene la consolidación 0.6.3 sin regresiones y se restaura GET /v1/public/status para enlaces y monitores antiguos. Reutiliza la misma caché Sepolia, validación de cadena y límite de consultas de /v1; no expone datos privados.
