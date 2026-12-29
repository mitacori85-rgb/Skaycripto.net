# API de pruebas Skaycripto
El backend reside en /api, sin cambiar la documentación original.
Railway: Dockerfile, raíz /api, PORT inyectado, healthcheck /health.
Variables privadas: SKAY_CONFIG_JSON, SKAY_RPC_URL, SKAY_STARTUP_TESTS=1;
SKAY_SIWE_ORIGIN debe ser el origen HTTPS del servicio (si se modifica).
Nunca subir configuración, API key, wallets privadas ni credenciales RPC.
El servicio consulta Sepolia (chain ID 11155111) solamente en modo lectura,
sin transacciones, retiros, pagos, depósitos ni operaciones con dinero real.
SIWE es una prueba de control de EOA; el Quantum Shield valida firmas
ECDSA y ML-DSA-65 fuera de cadena. No acredita protección poscuántica
de Ethereum, no despliega contratos ni concede autorización financiera.
El inicio ejecuta pruebas efímeras e informa éxito/rechazo en logs sin
imprimir firmas privadas, claves, tokens o endpoint RPC.
