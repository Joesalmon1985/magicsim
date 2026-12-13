# Claude subscription for automated opponents (research, 13 Dec 2026)

Sources are official Anthropic pages, read on 13 Dec 2026. Flags were checked against `claude --help` for Claude Code 2.1.292 on this machine.

## Finding

Claude Code's non-interactive mode (`claude -p`) runs on a Pro/Max subscription login. It has every flag the opponents need:

| Flag | Use |
|---|---|
| `--model haiku` | model choice |
| `--session-id <uuid>` / `--resume <id>` | one independent, persistent session per seat |
| `--system-prompt` | replaces Claude Code's own large system prompt |
| `--tools ""` | disables every built-in tool |
| `--json-schema` | validated structured output, returned in `structured_output` |
| `--output-format json` | result, session id and usage metadata |
| `--no-session-persistence` | stateless calls |
| `--setting-sources` / `--strict-mcp-config` | keep the owner's own settings, hooks and MCP servers out |

Docs: https://code.claude.com/docs/en/headless.md, https://code.claude.com/docs/en/cli-reference.md and https://code.claude.com/docs/en/model-config.md. Haiku is the `haiku` alias, and no plan restriction on it was found.

**The Claude Agent SDK is not the right fit.** Its quickstart tells you to get an API key. Its overview says third-party developers may not offer claude.ai login or rate limits in their products without approval (https://code.claude.com/docs/en/agent-sdk/overview.md). It also falls under the Commercial Terms.

## Billing safety

- In `-p` mode an `ANTHROPIC_API_KEY` in the environment is always used when present, which moves calls to API billing. The auth precedence is documented at https://code.claude.com/docs/en/authentication.md.
- The provider therefore starts `claude` with `ANTHROPIC_API_KEY`, `ANTHROPIC_AUTH_TOKEN` and `ANTHROPIC_BASE_URL` removed from the child environment, unless the owner explicitly opts into billed inference.
- `--bare` skips subscription login, so the provider never uses it.
- The support article says subscription limits are a five-hour session window plus a weekly limit (https://support.claude.com/en/articles/11145838). Usage credits are opt-in on claude.ai and should stay off.
- Limit messages look like "You've hit your session limit" or "...weekly limit". Auth failures look like "Not logged in · Please run /login". The provider classifies these and **pauses the game**. It never retries on another billing route.

## Terms (the owner was shown these and decided on 13 Dec 2026)

- **Consumer Terms §3(7)** forbid access "through automated or non-human means, whether through a bot, script, or otherwise", except "via an Anthropic API Key or where we otherwise explicitly permit it" (https://www.anthropic.com/legal/consumer-terms). Claude Code headless is a documented Anthropic feature that runs on subscription login, but no page explicitly covers a game bot.
  - **Owner's decision:** run opponents with `claude -p` on their own subscription, for personal local use, Haiku by default, pausing on limits.
- **Consumer Terms §3(2)** and the **Usage Policy** forbid using outputs to develop or train AI or ML models without Anthropic's prior authorisation (https://www.anthropic.com/legal/aup).
  - **Owner's decision:** record Claude decisions but tag them `restricted`, and leave them out of training exports by default.
  - Training data comes from native AI, heuristic, human and open-licence-model decisions unless Anthropic authorises otherwise.

## Not verified from docs (to check empirically)

- The exact JSON fields and exit code of `claude -p` when a usage limit is hit.
- Whether usage credits are off by default.
