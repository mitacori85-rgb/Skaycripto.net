# SKY y Skaycripto Génesis (Beta 0.6.6)
El servicio existente de staging publica /tokens, con dos artefactos
compilados accesibles por GET. El servidor sigue siendo de solo
lectura para Ethereum: no recibe claves privadas, no firma ni transmite.
Los contratos usan Solidity 0.8.30 y OpenZeppelin Contracts 5.4.0;
su constructor exige chain ID 11155111. SKY genera 1,000,000
unidades con 18 decimales a la cuenta receptora. Génesis genera
un NFT ERC-721 con ID 1 por contrato; el SVG y los metadatos están
en cadena. No existe una edición única entre diferentes despliegues.
No hay emisión posterior, función de actualización o administración
privilegiada. No tienen valor monetario ni seguridad poscuántica nativa.
No se han auditado de forma independiente.

Para crear activos públicos, abre /tokens en MetaMask, elige Sepolia,
selecciona tu dirección de prueba y confirma cada creación por separado.
Verifica que el valor es 0 y el gas es ETH de prueba. No autorices
mainnet ni compres ETH. Solo un recibo de Sepolia exitoso confirma
la creación; la interfaz muestra la dirección y el explorador.
No repitas una operación pendiente. SIWE autentica la sesión del panel
principal; no sustituye la autorización independiente en MetaMask.

Pruebas reproducibles (sin transacciones públicas):
- python -m unittest test_beta test_auth test_web3_read test_status test_endpoints test_etherscan_mcp test_tokens_page
- node test_tokens_wallet.cjs
- cd token-tools && npm ci && npm run compile && npm test

La página no registra una dirección canónica global: cada usuario
crea sus propios contratos en Sepolia cuando lo autoriza.
