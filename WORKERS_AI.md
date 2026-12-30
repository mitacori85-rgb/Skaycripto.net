# Cloudflare Workers AI — staging, experimental

This adapter is separate from Sepolia, SIWE, personal tokens and the off-chain
Quantum Shield demo. No wallet, session credential, blockchain transaction or
private key is passed to Cloudflare by the adapter. Do not put secrets,
personal data or real incident data in prompts.

## Railway staging variables (use sealed secrets where available)

- CLOUDFLARE_ACCOUNT_ID: account identifier from Cloudflare dashboard
- CLOUDFLARE_API_TOKEN: scoped API token, Workers AI Read and Edit, only the target account
- SKAY_AI_ADMIN_KEY: independent cryptographically random secret (at least 32 characters)
- SKAY_AI_FREE_PLAN_CONFIRMED: false initially; manual attestation only, not a provider billing guarantee.
- SKAY_AI_ENABLED: false initially; change only after verifying the Cloudflare
  plan, usage and obtaining approval for inference. No automatic inference,
  retries or background jobs. Never enable on an unrestricted paid account.

Use header X-Skay-AI-Key for the administrator key, never the Cloudflare token.
GET /ai/status is public and reports local configuration, not live connectivity.
GET /ai/permissions is protected, queries model metadata for the fixed model only, and tests metadata
read access; it does not establish inference permissions.
POST /ai/chat, /ai/security and /ai/blockchain accept a JSON object
with one prompt string (up to 1000 characters). Output is informational and
unverified; it does not certify security or query the blockchain.

The direct endpoint is `https://api.cloudflare.com/client/v4/accounts/{account_id}/ai/v1/chat/completions` with Bearer authorization and fixed `@cf/google/gemma-4-26b-a4b-it`. This is separate from the existing AI Gateway `skaycripto-ai-gateway-beta`; no gateway credits or fallback provider are used. The free allocation is 10,000 neurons/day across the account, not requests; verify current plan and quota in Cloudflare before enabling.

One worker, five inference attempts per process lifetime, fixed model, 128 output
tokens, no retries. The process counter resets on restart and is **not a billing
limit**; verify provider-side plan/limits before enabling. AI status and existing
healthchecks never run inference. No secrets in source control.

## Offline test

python -m unittest -v test_workers_ai

No external request is made by these mocked tests. The full application needs
the existing pinned dependencies and cryptography from Dockerfile.beta.

## Deployment

Review the Workers AI PR against the staging source branch. Once approved,
point staging to the reviewed commit, keep AI disabled, and verify /health,
/sepolia/status, /beta/shield, /ai/status and /ai/permissions (admin-only). Verify
SIWE with a test wallet. Do not make paid inference requests or accept plan upgrades.

See https://developers.cloudflare.com/workers-ai/get-started/rest-api/
and https://developers.cloudflare.com/workers-ai/platform/pricing/.
