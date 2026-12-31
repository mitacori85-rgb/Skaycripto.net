# Skaycripto portal integration — 2026-12-31

Source snapshot of the same-origin Sites Worker and its portal. Published Sites v2 source commit: dd022b9753384536a1571a4e3898f691022816b6. Existing Railway staging backend: a3bc78c67d724704bd0a4bde3afca312317b4ffc. No Railway deploy or token publication from this branch.

The worker permits only four fixed read-only GET operations to the existing staging service: health, Sepolia network, experimental shield and public latest block. No auth headers, cookies, arbitrary URLs, private SkayScan tokens, transactions or mainnet operations are forwarded. SIWE is linked to its existing Railway origin. SKY and Genesis have test artifacts but no canonical deployed address verified here. SkayScan private routes reject missing credentials; public block inspection is distinct.

To build locally, copy .openai/hosting.example.json to .openai/hosting.json and replace placeholder with your authorized existing Sites project ID; run node scripts/build.mjs, then node --check src/app.js and node --check dist/server/index.js. Do not put secrets in source.

Verified through browser: /health status ok version 0.6.10-beta; Sepolia chain 11155111 connected read_only; /beta/shield valid and tamper/replay rejected, no funds/broadcast. Verified published portal proxy: all four routes HTTP 200 on 2026-12-31. MetaMask live signing not performed. Custom domains pending DNS verification and SSL; don't route live traffic or enable mainnet. 
