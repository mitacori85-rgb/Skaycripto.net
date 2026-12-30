# Simulación x402 para Skaycripto Beta

**Solo laboratorio.** Inspirado por HTTP 402 y EIP-712. No es compatible con el formato de mensajes de x402 ni con un facilitador Binance B402. Binance documenta BNB Smart Chain (56) y BSC Testnet (97), no Ethereum Sepolia (11155111). El servicio no llama a Binance, a un RPC de pagos ni a ningún contrato. No hay token, dirección receptora, dinero, custodia, aprobación, gas, liquidación ni cargo.

## Probar

1. Abrir el portal Beta con MetaMask y seleccionar Ethereum Sepolia.
2. Conectar y firmar el desafío SIWE de inicio de sesión.
3. En «Simulación x402», pulsar «Firmar simulación». Verificar que el tipo sea SkaycriptoSimulation y el dominio Skaycripto simulation - NO PAYMENT. No aprobar ninguna transacción.
4. La firma EIP-712 solo autoriza la prueba local, no un pago. El resultado debe indicar que no se cobraron ni movieron fondos.

| Método | Ruta | Resultado |
|---|---|---|
| GET | /beta/x402/status | Estado de simulación, sin sesión. |
| POST | /beta/x402/challenge | HTTP 402, cuerpo {}, token Bearer SIWE; datos tipados, nonce y caducidad. |
| POST | /beta/x402/verify | HTTP 200 si es válida; cuerpo nonce y signature, mismo token SIWE y origen. Rechaza la reiteración. |

El tipo de datos y el dominio son propios del laboratorio, no TransferWithAuthorization ni Permit. Las 1,000,000 unidades son ficticias. El servidor fija red, origen, recurso, dirección SIWE, cantidad, nonce aleatorio y tiempo de validez (120 s). Consume la prueba bajo bloqueo y limita intentos. Las solicitudes se limitan por la puerta global existente. El almacén es temporal y está diseñado para un único worker: al reiniciar se invalidan las solicitudes pendientes. No hay emisión, registro contable o garantía poscuántica. Quantum Shield permanece como demostración separada.

## Pruebas offline

```sh
python -m unittest -v test_x402_sim
node --check beta.js
```

## Referencias

- https://www.binance.com/en/binancex402
- https://developers.binance.me/en/docs/products/onchainpay-x402/basics/9.supported-payment-methods
- https://docs.cdp.coinbase.com/x402/how-it-works
