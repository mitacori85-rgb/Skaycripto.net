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
npm ci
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

## 5. NFT Skaycripto Genesis #001 (ERC-721)
Símbolo SKAYNFT, token ID 1. Cada despliegue crea exactamente un NFT
asignado a la cuenta receptora; otros despliegues pueden crear versiones
independientes. No hay funciones públicas de mint, burn ni modificación
de metadatos. El SVG original y el JSON se devuelven mediante
`tokenURI(1)` como datos Base64, sin alojamiento externo. La ilustración
se puede consultar en `/public/genesis.svg`. Quantum Shield es una
inspiración visual, no una propiedad criptográfica del NFT.
Los dos contratos usan OpenZeppelin Contracts 5.4.0 y Solidity 0.8.30,
versiones fijadas en package-lock.json. Pruebas locales con Ganache.
En /tokens, selecciona MetaMask y Sepolia; elige SKY o Génesis.
No se firma ni se transmite nada automáticamente. La creación en la
red pública solo ocurre si tú confirmas la operación con ETH de prueba.
Nunca compartas semillas o claves privadas. No hay auditoría independiente.
