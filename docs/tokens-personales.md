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

## 2. Token API personal
Inicia sesión por SIWE desde el panel raíz. Solo la cartera configurada
de lectura en Railway puede copiar su token personal con privilegios API
limitados. La sesión usa 256 bits de aleatoriedad, expira en 15 minutos,
se revoca al cerrar sesión y al reiniciar el proceso. No sustituye la
API key original ni permite firmar, transmitir, administrar o verificar
operaciones de Quantum Shield. Las rutas autorizadas son GET /v1/status,
/v1/network, /v1/sepolia/status y /v1/wallet.
Usa el encabezado Authorization: Bearer con la credencial copiada. Nunca
pegues credenciales en chats, commits, URLs o capturas.

## 3. PAT GitHub
GitHub debe emitirlo mediante tu sesión autenticada y aprobación.
Selecciona solo mitacori85-rgb/Skaycripto.net, expiración 30 días,
Contents: read and write si necesitas subir código, o solo read si
únicamente vas a consultar. No concedas permisos de organización,
administración, workflows ni repositorios adicionales salvo necesidad
confirmada. GitHub muestra el valor una vez; guárdalo en un gestor seguro.
https://github.com/settings/personal-access-tokens/new

## 4. Credencial poscuántica
Utiliza la herramienta offline en token-tools/pq. Genera tu clave
ML-DSA-65 localmente; no se emite una clave privada a través del servidor.
La utilidad produce clave pública y clave privada PKCS#8 cifrada por
contraseña, firma desafíos y verifica contra una clave pública confiable.
No registra identidades automáticamente ni modifica MetaMask o Ethereum.
Para asociarla a tu identidad SIWE se requiere inscripción independiente
y revisión de seguridad.

Referencias: https://eips.ethereum.org/EIPS/eip-20 y
https://docs.github.com/en/authentication/keeping-your-account-and-data-secure/managing-your-personal-access-tokens

## Integración con Skaycripto Beta 0.6.7
En el portal Beta, la ruta /tokens ofrece el panel de creación manual
y la página inicial ofrece el botón de copia del token de sesión SIWE
solo para la cartera de lectura configurada. Se conserva la API Beta
existente y se añaden GET /v1/personal/status y /v1/personal/wallet.
El token SIWE de Beta también autoriza las consultas de lectura
preexistentes de su sesión; no es un PAT de administración ni una
clave de firma. El token ERC-20 sigue sin desplegar hasta que el
usuario confirme voluntariamente la creación en MetaMask Sepolia.

Se preservan además el contrato SKY basado en OpenZeppelin y el panel
Genesis NFT de Beta 0.6.6. No se realiza ninguna creación de activos
como parte del despliegue del servidor.
