# Skaycripto Beta 0.5
Rama beta-launch. Dockerfile.beta ejecuta beta:app. Integra app.py (SIWE y consultas Sepolia), api/shield.py (verificación híbrida) y una interfaz pública original. La API anterior /api se conserva, pero no es ejecutada por este contenedor.
 
Modo sin dinero real: no transmite transacciones ni contiene funciones de compra, venta, apuestas, depósito o retiro. Las colecciones Investing contienen datos ficticios y no están afiliadas a Investing.com ni son recomendaciones.
 
Instalación local: pip install -r requirements.txt cryptography==50.0.0; python -m unittest -v test_beta test_auth; uvicorn beta:app --port 8000. MetaMask requiere HTTPS fuera de localhost. Seleccionar Sepolia y firmar exclusivamente el mensaje SIWE.
 
Auditoría preliminar: las dos APIs anteriores tenían contratos distintos, sesiones volátiles y dependían de una instancia. Se reutiliza la API raíz desplegada; se añade límite de cuerpo, límite global por proceso, respuestas de validación genéricas, CSP y caché RPC. Las sesiones siguen volátiles y de 15 minutos. No hay rate limit distribuido, auditoría independiente, monitoreo robusto ni persistencia. Quantum Shield usa claves efímeras, saldo ficticio, validación de ambas firmas, alteración y repetición rechazadas; no es un mecanismo de seguridad de Ethereum ni está certificado. 
Antes de producción: probar MetaMask real, controlar abuso y gastos, revisar dependencias, privacidad y términos, configurar dominio bajo control del titular y evaluar continuidad del alojamiento. No habilitar fondos reales.
