# Skay Bounty — piloto de divulgación responsable

Compatible con Beta 0.6.5 y extensiones posteriores del servidor staging (0.6.10-beta). No sustituye ni modifica los módulos Sepolia, SoChain, Etherscan, IA ni Quantum Shield. No se emiten tokens, recompensas monetarias ni transacciones. Quantum Shield sigue siendo un laboratorio experimental fuera de cadena, no protege el almacenamiento de reportes ni las billeteras reales.

## Alcance autorizado
FastAPI, autenticación SIWE, contratos de prueba SKY, Sepolia, Quantum Shield experimental y configuración propia de SoChain/Cloudflare. Solo pruebas no destructivas en staging y en recursos propios autorizados. No pruebes terceros, producción, datos ajenos, denegación de servicio ni ataques de ingeniería social. No incluyas claves, semillas, tokens, datos personales ni pruebas con datos reales. No publiques hallazgos en Issues o PR públicos.

## Arranque
La sección Skay Bounty del portal utiliza la sesión MetaMask existente (Sepolia 11155111, firma SIWE, sin transacciones). Por defecto el modo demo admite exclusivamente texto sintético fijo; se pierde al reiniciar. El servidor conserva reportes cifrados en memoria, visibles solo al titular de la dirección y revisores expresamente autorizados. La severidad indicada es una propuesta del investigador, no una aprobación.

- GET /beta/bounty/status: estado público sin reportes.
- POST /beta/bounty/reports: crear un reporte (SIWE).
- GET /beta/bounty/reports: consultar reportes propios (SIWE).
- GET /beta/bounty/reports/{id}: detalle propio o revisor autorizado (SIWE).
- POST /beta/bounty/reports/{id}/review: revisión restringida; received → triaged → resolved, o duplicate.

No se registran reportes en logs ni se remiten a GitHub, IA o blockchain. Los tokens de servicio no sustituyen una sesión SIWE. El servidor limita las solicitudes y la capacidad. La evaluación del piloto no promete confidencialidad frente al operador del servidor; necesita revisión y operación segura antes de aceptar hallazgos reales.

## Habilitación privada persistente (pendiente, sin aprovisionar recursos)
Se requiere volumen duradero dedicado en Railway, montado y escribible por appuser, secreto Fernet aleatorio (32 bytes codificados en base64 URL-safe) en SKAY_BOUNTY_ENCRYPTION_KEY, direcciones de revisores autorizadas y verificadas en SKAY_BOUNTY_REVIEWERS (separadas por comas), y SKAY_BOUNTY_MODE=private. El modo privado rechaza solicitudes si no existe montaje o clave válidos. No guardar la clave en GitHub ni mostrarla en logs. El cifrado Fernet autentica y cifra datos; los índices de propietario son HMAC. Asegurar backups cifrados, retención, administración de clave y permisos, capacidad y política de eliminación antes de uso real. No rotar la clave sin migración verificada. La base local asume una única instancia y un operador confiable. La demo no migra automáticamente a modo privado.

## Cloudflare (propuesta)
Usar inicialmente el dominio existente de staging y la ruta /#bounty, sin crear recursos ni contratar servicios. Si se autoriza un host separado bounty.skaycripto.net, añadirlo primero como custom domain en Railway, copiar exactamente CNAME y TXT de verificación asignados por Railway en DNS Cloudflare, iniciar DNS only y comprobar certificado y HTTPS. Añadir el nuevo origen exacto a la lista permitida de SIWE antes de publicar; no usar comodines. Tras validar origen y certificado, considerar proxy y SSL/TLS Full (strict), reglas para evitar caché en /beta/bounty/* y /auth/*, limitación de frecuencia compatible con plan gratuito, sin registrar cuerpos ni Authorization. La configuración no ha sido aplicada.

## Pruebas
python -m unittest -v test_service_auth test_sochain test_x402_sim test_bounty
La prueba local genera cuentas efímeras, no llama redes ni usa fondos reales.
