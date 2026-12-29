# Skaycripto Beta 0.6.1 — laboratorio de Sepolia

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
python -m unittest -v test_beta test_auth test_web3_read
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
