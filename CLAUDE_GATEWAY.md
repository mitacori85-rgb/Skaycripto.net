# Claude Sonnet 4.5 through Cloudflare AI Gateway (staging)

Optional separate FastAPI router. Workers AI, SIWE, Ethereum Sepolia,
personal-token and off-chain Quantum Shield routes remain unchanged.
No wallets, session credentials or private keys are automatically sent upstream.
Never put secrets, personal data or real security incident details into prompts.

## Configuration (Railway staging only)

- CLOUDFLARE_ACCOUNT_ID: your account identifier
- CLOUDFLARE_AI_GATEWAY_ID: skaycripto-ai-gateway-beta
- CLOUDFLARE_AI_GATEWAY_TOKEN: private scoped AI Gateway token
- ANTHROPIC_API_KEY: private provider key (explicit BYOK)
- SKAY_AI_ADMIN_KEY: independent random admin secret, minimum 32 characters
- AI_GATEWAY_ID: alias opcional; debe coincidir con CLOUDFLARE_AI_GATEWAY_ID.
- AI_MOCK_MODE: true por defecto; bloquea todo acceso externo y devuelve fixture local en chat autenticado.
- SKAY_CLAUDE_ENABLED: false (default); do not enable without separate cost approval
- SKAY_AI_ENABLED: false independently controls Workers AI

Set secrets in Railway as sealed variables, never commit them. This adapter
uses explicit provider credentials, not automatic fallbacks or Unified Billing.
Review Cloudflare gateway billing, logging and provider-key requirements first.
The request asks the gateway not to collect logs; verify the actual gateway
configuration and provider data handling rather than assuming zero retention.

GET /ai/claude/status reports local configuration only, with no outbound
request. POST /ai/claude/chat is admin-only (X-Skay-AI-Key), accepts JSON
with a single prompt string of up to 1000 characters, is disabled by default,
and uses the fixed model claude-sonnet-4-5. It sends at most 128 output
tokens per requested generation and permits three attempts per process
lifetime; restarts reset this limit, which is **not a billing cap**. No retries.
No execution of commands, transactions, or calls to other tools.

The supplied base URL is extended with /v1/messages as documented at:
https://developers.cloudflare.com/ai-gateway/usage/providers/anthropic/.

## Offline tests

python -m unittest -v test_claude_gateway test_workers_ai

These tests use mock HTTP transport or mock provider calls; they do not
verify real credentials, deployed application behavior or paid inference.
Full regression and live health checks remain necessary before release.

## Staging deployment

Review the PR and pin Railway staging to the reviewed commit. Do not change the active Railway source or run inference without authorization. Keep both inference flags false. Verify /health,
/sepolia/status, /beta/shield, /ai/status, and /ai/claude/status after deployment.
