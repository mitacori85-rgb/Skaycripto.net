# Skaycripto Beta Testnet — experimental

Chain ID 784650 (0xbf90a), CAIP-2 eip155:784650; native test symbol SKY, 18 decimals.
Independent ephemeral Anvil EVM node. It is not a decentralized production network,
has no bridge to Sepolia, and its state resets after restarts. No real funds, no
private keys, no public unlocked accounts. Existing FastAPI, Sepolia (11155111)
and Quantum Shield experimental are separate and unchanged. Quantum Shield is
not part of EVM consensus and does not make the chain post-quantum secure.

## Railway
Use a new service, root /evm-testnet, Dockerfile, /health healthcheck,
one replica, and no persistent volume. Use only the existing free/trial allowance.
Bind only the gateway's PORT; never expose Anvil port 8545. RPC is POST / or /rpc.
MetaMask: enter the actual verified Railway HTTPS URL, ID 784650, symbol SKY.
Use an isolated test-only account; for funds, set TEST_FUNDED_ADDRESS to its public
0x address on the new service (100 fictitious units each restart). Never input a
seed or private key. The RPC permits signed transactions but blocks administrative
methods and server-side signing. There is no public faucet or explorer.
Do not publish as a real-value network.

## Local
docker build -t skaycripto-evm .
docker run --rm -p 127.0.0.1:8080:8080 skaycripto-evm
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/rpc -H 'Content-Type: application/json' \
  -d '{"jsonrpc":"2.0","id":1,"method":"eth_chainId","params":[]}'
Expected result: 0xbf90a. Unit tests: python -m unittest -v test_gateway.
The startup check validates the real chain ID and absence of unlocked accounts.
