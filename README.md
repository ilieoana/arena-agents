# Arena Agents

A workshop where heroes fight in a shared, on-chain arena. Each player writes a
`Hero` smart contract, deploys it, registers it in the `Arena`, and then lets an
AI agent play the match. The last hero alive wins.

```
You / AI agent  --->  Hero (yours)  --->  Arena (shared, deployed by the host)
```

## Projects

| Folder | What it is |
|---|---|
| [`hero-contract/`](hero-contract/README.md) | Foundry project: write, deploy and register your `Hero` contract |
| [`hero-agent/`](hero-agent/README.md) | Python agent (Google ADK + Gemini) that plays one move per round for your hero |

## Getting started

1. Follow [`hero-contract/README.md`](hero-contract/README.md) to build and deploy your hero.
2. Put the hero address in `hero-agent/.env` and follow
   [`hero-agent/README.md`](hero-agent/README.md) to start the agent before the match begins.

## Rules in short

- 100 health, 3 heals; `attack` and `defense` at most 10 each, 12 combined
- **Attack:** `15 + attack - target defense`, minimum 5
- **Defend:** halves damage taken that round (the default if you do nothing)
- **Heal:** +15 health, up to 100

> Never commit `.env` files: they hold private keys.
