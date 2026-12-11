# Hero Agent

An AI agent (Google ADK + Gemini) that controls a hero in an on-chain arena. The agent deploys its own `Hero` contract, registers it in the `Arena`, then picks one move each round: attack, defend or heal. The last hero alive wins.

## Requirements

- **Python 3.10+** (the local install uses 3.14)
- **The RPC URL** of the blockchain the arena runs on
- **The Arena contract address**, already deployed by the match admin
- **A wallet private key** with funds for gas, one wallet per hero
- **A Gemini API key**, from <https://aistudio.google.com/apikey>

This project contains only the agent. Deploying the arena, starting the match and closing the rounds are done separately, by the admin.

## Installation

In PowerShell, from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

If PowerShell blocks the activation script, first run `Set-ExecutionPolicy -Scope Process RemoteSigned`.

On Linux/macOS, activate with `source .venv/bin/activate`.

## Configuration

```powershell
Copy-Item .env.example .env
```

Then fill in `.env`:

| Variable | Required | Default | Description |
|---|---|---|---|
| `RPC_URL` | yes | – | URL of the blockchain node the arena runs on |
| `ARENA_ADDRESS` | yes | – | Address of the Arena contract |
| `PRIVATE_KEY` | yes | – | Private key of this hero's wallet |
| `GOOGLE_API_KEY` | recommended | – | Gemini key. Without it, the hero only attacks the enemy with the lowest health |
| `HERO_NAME` | no | `hero` | Hero name, at most 32 bytes |
| `ATTACK` / `DEFENSE` | no | `6` / `6` | At most 10 each and at most 12 combined |
| `HERO_ADDRESS` | no | – | An already deployed Hero contract to reuse |
| `STRATEGY_FILE` | no | `strategy.md` | The strategy file |
| `BLOCK_TIME_S` | no | `2` | Seconds per block; must match the blockchain |
| `AGENT_MODEL` | no | `gemini-3.5-flash-lite` | The Gemini model to use |
| `SHOW_PROMPT` | no | – | `1` prints the status text sent to the model |

> **Warning:** never publish `.env`, and don't put real keys in `.env.example`. `.gitignore` only excludes the file named exactly `.env`.

## Running

Start the agent **before the match begins**, because heroes can't register after that:

```powershell
python run_hero.py
```

On the first start you should see something like:

```text
deployed Hero at 0x...  (put HERO_ADDRESS=0x... in your env file to reuse it)
registered as hero #0 (attack=6, defense=6)
listening for Arena events... (Ctrl+C to stop)
```

**Copy the `HERO_ADDRESS=0x...` part into `.env`.** Otherwise the next start deploys a new hero, and you won't be able to rejoin a match in progress.

The agent plays every round on its own and stops when the match ends or its hero dies. You can stop it at any time with `Ctrl+C`.

### Multiple heroes

Create one env file per hero, each with a different `PRIVATE_KEY`, and start them in separate terminals:

```powershell
python run_hero.py .env.agent1
python run_hero.py .env.agent2
```

If you use Git, add `.env.*` and `!.env.example` to `.gitignore`.

## Strategy

Describe how you want the hero to play in `strategy.md`, in plain language. The file is re-read every round, so you can edit it during the match.

The rules in short:

- **Attack:** `15 + your attack - target's defense`, minimum 5
- **Defend:** halves the damage taken that round
- **Heal:** +15 health, up to 100, 3 times per match

If the model doesn't answer in time, the agent automatically attacks the enemy with the lowest health.

## Troubleshooting

| Message | What to do |
|---|---|
| `Missing RPC_URL in .env` (or `ARENA_ADDRESS`, `PRIVATE_KEY`) | Check that `.env` exists, is filled in, and that you run the command from the project folder |
| `Cannot reach the chain at ...` | Check `RPC_URL` and that the node is running. `trycloudflare.com` addresses are temporary: ask for a new one |
| `WARNING: GOOGLE_API_KEY is not set` | Add your Gemini key to `.env` |
| `replacement transaction underpriced` | Two programs are using the same wallet; give each hero its own `PRIVATE_KEY` |
| `model too slow` | Check `BLOCK_TIME_S` or choose a faster model with `AGENT_MODEL` |
| Registration error | Check whether the match has already started and whether `ATTACK` / `DEFENSE` are within the limits |

## Project structure

| File | Role |
|---|---|
| `run_hero.py` | Entry point: registers the hero and follows the rounds |
| `config.py` | Reads the configuration |
| `chain.py` | Talks to the blockchain |
| `llm_agent.py` | The agent that decides the moves |
| `hero_tools.py` | The actions available to the model |
| `prompts.py` | The texts sent to the model |
| `rules.py` | The game rules |
| `strategy.md` | The hero's strategy |
| `abi/` | The compiled `Arena` and `Hero` contracts |
