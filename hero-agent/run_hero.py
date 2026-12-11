"""Run one hero in the Arena.  Usage:  python run_hero.py [env-file]

  1. join:    take our Hero contract (HERO_ADDRESS, deployed before) and register it in the Arena
  2. listen:  wait for the Arena event RoundStarted
  3. round:   check we can still act, then let the HeroAgent play (llm_agent.py): it watches the
              round, may wait to see what the others do, then sends ONE move

Files:
  config.py      settings from the env file
  chain.py       Wallet, Arena, Hero: everything that talks to the blockchain
  llm_agent.py   HeroAgent: decides and plays a round (ADK agent; sends nothing if it fails -> contract default)
  hero_tools.py  attack / defend / heal as ADK tools
  prompts.py     what the LLM reads
  rules.py       the game rules
"""
import sys
import time

from chain import ROUND_OPEN, Arena, Hero, Wallet
from config import load_config
from llm_agent import HeroAgent


class Player:
    """Our side of the game: our wallet, the arena, our hero, and the agent that plays it."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.wallet = Wallet(cfg.rpc_url, cfg.private_key)
        self.arena = Arena(self.wallet, cfg.arena_address)
        self.hero = None        # set by join()
        self.my_id = None       # our hero's id in the Arena, set by join()
        self.agent = None       # set by join()

    # ---------------------------------------------------------------- 1. join
    def join(self):
        """Register our Hero contract (HERO_ADDRESS) in the Arena, if it is not registered yet."""
        if not self.cfg.hero_address:
            raise SystemExit("Deploy your Hero contract first, then set HERO_ADDRESS in your env file.")
        self.hero = Hero(self.wallet, self.cfg.hero_address)

        self.my_id = self.arena.hero_id(self.hero.address)
        if self.my_id is None:                                            # only once, before the match starts
            self.my_id = self.hero.register(self.cfg.attack, self.cfg.defense)
            print(f"registered as hero #{self.my_id} (attack={self.cfg.attack}, defense={self.cfg.defense})")

        self.agent = HeroAgent(self.hero, self.cfg.strategy_file, self.cfg.use_llm, self.cfg.show_prompt,
                               self.cfg.block_time)

    # ---------------------------------------------------------------- 2. listen
    def run(self):
        next_block = self.wallet.block_number   # we will look for events starting from this block
        self.join()

        # Joined late? If a round is already open, play it now.
        state = self.arena.state()
        if state["phase"] == ROUND_OPEN and state["blocks_left"] > 0:
            round_start = state["end_block"] - self.arena.round_blocks()
            if not self.handle_round(state["round"], state["end_block"], round_start):
                return

        # Every 0.5 s: are there new blocks? If yes, read the Arena events in them.
        print("listening for Arena events... (Ctrl+C to stop)")
        while True:
            latest = self.wallet.block_number
            if latest >= next_block:                       # new block(s) since last time
                # A new round started -> play it.
                for ev in self.arena.round_started_events(next_block, latest):
                    print(f"event RoundStarted: round {ev.args.round}, endBlock {ev.args.endBlock}")
                    # ev.blockNumber = the block where the round started: we read the round's actions from there
                    if not self.handle_round(ev.args.round, ev.args.endBlock, ev.blockNumber):
                        return
                # The match is over -> print the winner and stop.
                for ev in self.arena.match_ended_events(next_block, latest):
                    if ev.args.draw:
                        print("MatchEnded: draw")
                    else:
                        me = "  (me!)" if ev.args.winnerId == self.my_id else ""
                        print(f"MatchEnded: winner is hero #{ev.args.winnerId}{me}")
                    return
                next_block = latest + 1                    # next time, only look at blocks we haven't seen
            time.sleep(0.5)

    # ---------------------------------------------------------------- 3. one round
    def handle_round(self, round_no, end_block, round_start):
        """Check we can still act, then let the agent play. Returns False if our hero is dead."""

        # Read the whole match from the chain (free, no transaction).
        state = self.arena.state()
        me = state["heroes"][self.my_id]       # our own hero: hp, attack, defense, heals left...

        # Should we play at all?
        if not me["alive"]:
            print("my hero is dead.")
            return False
        if state["phase"] != ROUND_OPEN or state["round"] != round_no or me["acted"]:
            return True                        # round already over, or we already acted this round

        # The round is open until end_block. Do we still have at least one block?
        if end_block - self.wallet.block_number < 1:
            print(f"[round {round_no}] too late, round is closed")
            return True

        def look():
            """What the chain says NOW: the arena, our hero, and who already acted this round.
            The agent calls this again and again during the round (reads are free)."""
            fresh = self.arena.state()
            return fresh, fresh["heroes"][self.my_id], self.arena.actions_in_round(round_no, round_start)

        started = time.time()
        try:
            move = self.agent.play_round(look)
        except Exception as e:
            print(f"[round {round_no}] transaction failed: {e}")
            return True

        if move is None:
            # We sent nothing (model only waited / errored / timed out): the Arena applies its default.
            print(f"[round {round_no}] no move sent, contract default applies | {time.time() - started:.1f}s")
            return True
        target = f" -> #{move['target']}" if move["action"] == "attack" else ""
        if move.get("hero") and move["hero"].lower() != self.hero.address.lower():
            target += f" (sent via Hero {move['hero']})"          # the model chose another Hero contract
        print(f"[round {round_no}] {move['action']}{target} | {move.get('reason', '')} | {time.time() - started:.1f}s")
        return True


def main(env_file=".env"):
    Player(load_config(env_file)).run()


if __name__ == "__main__":
    try:
        main(sys.argv[1] if len(sys.argv) > 1 else ".env")
    except KeyboardInterrupt:
        print("bye")
