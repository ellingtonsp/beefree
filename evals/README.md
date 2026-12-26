# FreeBee ratings for your assistant

Receives the ratings you give in the FreeBee iPhone app, and lets an MCP client read them with only the access you choose. Python 3.11 or later, no other packages.

- **Ratings carry no words.** They're counts, your rating and the reasons. What was said is stored only for a conversation you shared as an example, and is erased when you stop sharing or delete it.
- **The iPhone can only send.** `/eval` accepts devices signed in to your own Tailscale account.
- **MCP clients can only read**, at `/mcp`, with a token.

## Run it

```bash
FREEBEE_EVALS_OWNER=you@example.com python3 server.py
tailscale serve --bg --https=8461 http://127.0.0.1:8462
```

Build FreeBee with `BEE_EVAL_HOST=<your-mac>.<your-tailnet>.ts.net:8461`. On a Mac, `start.py` starts the receiver for you and writes a login item that keeps it running.

## Tokens

Give each client its own token with only what it needs:

| Scope | Lets it see |
|---|---|
| `summary:read` | The scorecard: totals and percentages |
| `ratings:read` | Each rated conversation's time, rating, reasons and counts, without words |
| `examples:read` | The words of conversations you shared |

```bash
python3 tokens.py create my-assistant --scope summary:read --scope ratings:read --days 90
python3 tokens.py list
python3 tokens.py revoke my-assistant
```

A token is shown once and only its hash is kept. Add `--env-file PATH` to save it as `FREEBEE_EVALS_TOKEN` in a file instead of showing it. Clients send it as `Authorization: Bearer <token>`. Tools outside a token's scopes aren't listed and can't be called. To change a token's scopes, revoke it and make another.

**What tokens don't do:** they control the MCP server, not the disk. A program running under your own Mac user account can open the database (`~/.freebee-evals`, or `FREEBEE_EVALS_HOME`) directly.

## Test

```bash
python3 test_evals.py
```
