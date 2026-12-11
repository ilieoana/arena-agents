"""The hero's settings, read from an env file (e.g. .env.agent1)."""
import os
from dataclasses import dataclass

from dotenv import load_dotenv


@dataclass
class Config:
    rpc_url: str              # where the chain (anvil) is
    arena_address: str        # where the Arena contract is
    private_key: str          # OUR wallet: signs our transactions (one wallet per hero!)
    hero_address: str | None  # our Hero contract (required: deploy it first, with the same PRIVATE_KEY)
    attack: int               # attack <= 10, defense <= 10, attack + defense <= 12
    defense: int
    strategy_file: str        # your strategy for the LLM, re-read every round
    block_time: float         # seconds per block: MUST match `anvil --block-time`
    show_prompt: bool         # print the status text the LLM sees
    use_llm: bool             # False when there is no GOOGLE_API_KEY -> the hero sends nothing (contract default)


def load_config(env_file):
    load_dotenv(env_file)
    for name in ("ARENA_ADDRESS", "PRIVATE_KEY"):
        if not os.getenv(name):
            raise SystemExit(f"Missing {name} in {env_file}")

    use_llm = bool(os.getenv("GOOGLE_API_KEY"))     # the ADK/Gemini client reads the key itself
    if not use_llm:
        print("WARNING: GOOGLE_API_KEY is not set -> the hero sends no move; the Arena contract defaults it")

    return Config(
        rpc_url=os.getenv("RPC_URL", "http://127.0.0.1:8545"),
        arena_address=os.getenv("ARENA_ADDRESS"),
        private_key=os.getenv("PRIVATE_KEY"),
        hero_address=os.getenv("HERO_ADDRESS") or None,
        attack=int(os.getenv("ATTACK", "6")),
        defense=int(os.getenv("DEFENSE", "6")),
        strategy_file=os.getenv("STRATEGY_FILE", "strategy.md"),
        block_time=float(os.getenv("BLOCK_TIME_S", "2")),
        show_prompt=os.getenv("SHOW_PROMPT") == "1",
        use_llm=use_llm,
    )
