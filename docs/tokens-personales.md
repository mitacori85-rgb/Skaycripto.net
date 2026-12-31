# Cuatro tokens personales de Skaycripto (staging)

## 1. SKY ERC-20
Nombre: Skaycripto SKY Test, símbolo SKY, 18 decimales, suministro fijo de
1,000,000 SKY asignados a la cuenta receptora. No hay función adicional de
emisión ni propietario privilegiado. El constructor solo acepta chain ID
11155111 (Sepolia). Código experimental sin auditoría independiente.
No tiene valor monetario ni protección poscuántica on-chain.
Abre el panel /tokens con MetaMask, selecciona Sepolia y confirma que tu
cuenta receptora es la correcta. Revisa la creación del contrato con valor
0 y gas de prueba, después confirma en MetaMask. Solo tras el recibo
exitoso podrás importar la dirección del contrato en tu cartera.
No envíes ETH reales. Las pruebas locales no crean un contrato público.
Código: token-tools/contracts/SKYTest.sol. Para reproducir pruebas:
```sh
cd token-tools
npm install
npm run compile
npm test
```

## 2. Acceso personal a la API de staging

La sesión SIWE y el Bearer de servicio son independientes. Los dos usan el
encabezado `Authorization: Bearer` en FastAPI, pero cada ruta valida su propia
credencial. Un PAT de GitHub no sirve para ninguna de estas rutas.

| Credencial | Uso en staging | Vigencia |
| --- | --- | --- |
| Sesión SIWE de la cartera configurada | `GET /v1/personal/status` y `GET /v1/personal/wallet` | 15 minutos como máximo. Cerrar sesión o reiniciar el proceso la invalida. |
| Bearer de servicio | Consultas GET en `/v1/service/*` y `/v1/skayscan/*` | Fecha UTC propia en `SKAYCRIPTO_API_TOKEN_EXPIRES_AT`. |

El panel de inicio permite copiar la sesión SIWE solo a la cartera de lectura
configurada. El Bearer de servicio no demuestra control de una cartera.
Conserva `SKAYCRIPTO_API_TOKEN` separado del navegador y del PAT. Los 30 días
recomendados para GitHub no cambian la vigencia de ninguna credencial de la API.

## 3. PAT de GitHub de solo lectura

El enlace del panel `/tokens` abre un [formulario de GitHub](https://github.com/settings/personal-access-tokens/new?name=Skaycripto%20Personal&target_name=mitacori85-rgb&expires_in=30&contents=read)
para un PAT de permisos específicos (*fine-grained*). Abrirlo no emite ninguna
credencial ni modifica las existentes. Para verificar esta corrección no hace
falta conectar MetaMask, firmar, copiar secretos ni generar un token.

### Verificación sin credenciales nuevas

1. En la copia local de `api/public/tokens.html`, revisa el enlace del panel
   **Token GitHub (PAT)**. Su destino debe ser exactamente
   `https://github.com/settings/personal-access-tokens/new` y sus únicos
   parámetros deben ser `name=Skaycripto%20Personal`, `target_name=mitacori85-rgb`,
   `expires_in=30` y `contents=read`. En el código HTML, `&amp;` separa los parámetros.
2. Si ya tienes una sesión de GitHub, puedes comprobar la vista previa del formulario.
   Verifica **Resource owner** = `mitacori85-rgb` y **Expiration** de **30 días**
   como recomendación. Respeta cualquier límite inferior del propietario.
3. En **Repository access**, elige **Only select repositories** y marca únicamente
   `mitacori85-rgb/Skaycripto.net`. El enlace preselecciona el propietario,
   pero la selección del repositorio es manual. GitHub conserva el acceso
   de lectura a los repositorios públicos.
4. Revisa **Contents: Read-only** y **Metadata: Read-only** (automático).
   Deja el resto sin acceso, incluidos administración, Actions, Workflows,
   cuenta y organización. Si el propietario no aparece o los permisos no
   coinciden, detente. No amplíes el acceso para resolver el problema.
5. Cierra la pestaña sin pulsar **Generate token**. No guardes cambios en
   ninguna credencial existente.

### Comprobación opcional de un PAT que ya existe

En [Fine-grained tokens](https://github.com/settings/personal-access-tokens),
revisa en modo consulta el propietario, los repositorios, los permisos, la
fecha de vencimiento y el último uso. Un enlace corregido no restringe los
permisos de un token emitido con anterioridad.

Si necesitas comprobar una lectura, usa exclusivamente un cliente local de
confianza que ya tenga ese PAT en su gestor seguro. Si no lo tienes configurado,
omite la prueba. Envía solo esta solicitud a `api.github.com` y revisa el
código HTTP sin registrar cabeceras ni cuerpo.

```http
GET /repos/mitacori85-rgb/Skaycripto.net/contents/api/public/tokens.html?ref=feature%2Fclaude-gateway-staging HTTP/1.1
Host: api.github.com
```

- **200** indica que el archivo se pudo leer. Si es público, también podría
  leerse de forma anónima. Un GET exitoso no demuestra que falte permiso
  de escritura. Comprueba el alcance en GitHub sin intentar escribir.
- **401** indica que GitHub rechazó la autenticación. Revisa la vigencia.
- **403 o 404** pueden indicar restricciones de acceso. Comprueba también
  los límites de solicitudes, la rama y la ruta antes de repetir la consulta.

Mantén el PAT en un gestor de secretos. Nunca lo incluyas en URLs, argumentos
de consola, chats, capturas, commits, registros, Railway ni formularios de
Skaycripto. No envíes a GitHub el Bearer de servicio ni una sesión SIWE.

Consulta la [guía de PAT de GitHub](https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens),
los [permisos para leer contenido](https://docs.github.com/en/rest/repos/contents#get-repository-content)
y los [errores de autenticación](https://docs.github.com/en/rest/authentication/authenticating-to-the-rest-api).

## 4. Credencial poscuántica
Utiliza la herramienta offline en token-tools/pq. Genera tu clave
ML-DSA-65 localmente; no se emite una clave privada a través del servidor.
La utilidad produce clave pública y clave privada PKCS#8 cifrada por
contraseña, firma desafíos y verifica contra una clave pública confiable.
No registra identidades automáticamente ni modifica MetaMask o Ethereum.
Para asociarla a tu identidad SIWE se requiere inscripción independiente
y revisión de seguridad.

Referencia del estándar [ERC-20](https://eips.ethereum.org/EIPS/eip-20).

## Integración con Skaycripto Beta 0.6.10 (staging)

En la rama `feature/claude-gateway-staging`, FastAPI sirve
`api/public/tokens.html` en `/tokens`. El enlace PAT solo abre GitHub.
El panel SKY y Génesis conserva su flujo manual de Sepolia. Revisar el PAT
no requiere crear activos ni aprobar transacciones.
