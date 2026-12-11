"""Everything the LLM reads: the instructions (rules + your strategy) and the status text of each round.

(The tool descriptions are the docstrings in hero_tools.py.)
"""
from rules import BASE_DAMAGE, HEAL_AMOUNT, MAX_HEALTH, MIN_DAMAGE, damage, enemies_of


def instructions(strategy):
    """The system prompt: the game rules + your strategy.md. The model reads it before every decision."""
    return f"""You control one hero in an on-chain battle arena. Free-for-all: the last hero alive wins.

  YOUR STRATEGY (this is what matters most: follow it when you choose your moves):
  {strategy.strip()}

  GAME FACTS:
  A round lasts a few blocks (one block every few seconds). During the round you get a new status
  message whenever something changes, e.g. another hero submitted its move. Your tools:
  - attack(target_id, hero_address): sent by the Hero contract at hero_address (yours: address in the YOU line). Damage = max({BASE_DAMAGE} + your attack - target defense, {MIN_DAMAGE}), halved if the 
  target defends.
  - defend(hero_address): the Hero contract at hero_address defends (yours: address in the YOU line); its damage taken this round is halved.
  - heal(): +{HEAL_AMOUNT} hp (max {MAX_HEALTH}). Only 3 heals per match. You do NOT defend while healing.
  - wait(): no move yet; you get a new status when something changes.
  Moves are public: the status shows who already decided what (ALREADY DECIDED THIS ROUND).
  All attacks of a round hit at the same time, when the round ends.

  ONE ACTION PER ROUND:
  - You submit exactly ONE action per round: attack, defend or heal. wait() does not count as an action.
  - Your action is FINAL. Once a tool answers "ok", you cannot change, replace or repeat it,
    even if another hero attacks you afterwards. Think before you commit.
  - If you already acted this round and get another status (even LAST CHANCE), do NOT call any tool:
    answer only "DONE".
  - If a tool returns an error, your action was NOT submitted: read the error and try again.
  - Always use your own address (the YOU line) as hero_address.

  Give a short reason with each tool call, saying which part of your strategy you applied."""


def describe_round(state, me, actions=(), last_chance=False):
    """Short status text sent to the LLM (several times per round: whenever something changes).
    Damage numbers are precomputed for it (LLMs are bad at arithmetic, so we do the math and it
    only has to choose).

    actions      what the heroes already did this round (chain.Arena.actions_in_round)
    last_chance  True near the end of the round: the model must act now, waiting is refused

    Example:
        ROUND 3 | blocks_left 8
        YOU: id=0 hp=70 atk=6 def=6 heals_left=3 address=0x5FbD...
        ENEMIES:
        id=1 hp=45 atk=8 def=4 heals_left=3 | you deal 17 (8 if it defends) | it deals you 17 (8 if you defend)
        ALREADY DECIDED THIS ROUND:
          id=1 attacks YOU: 17 dmg (8 if you defend)
    """
    lines = [
        f"ROUND {state['round']} | blocks_left {state['blocks_left']}",
        f"YOU: id={me['id']} hp={me['health']} atk={me['attack']} def={me['defense']} heals_left={me['heals']}"
        f" address={me['address']}",
        "ENEMIES:",
    ]
    for e in enemies_of(me, state):
        lines.append(
            f"id={e['id']} hp={e['health']} atk={e['attack']} def={e['defense']} heals_left={e['heals']}"
            f" | you deal {damage(me, e, False)} ({damage(me, e, True)} if it defends)"
            f" | it deals you {damage(e, me, False)} ({damage(e, me, True)} if you defend)"
            f" | addr={e['address']}"          # this enemy's Hero contract address
        )
    dead = [str(h["id"]) for h in state["heroes"] if not h["alive"]]
    if dead:
        lines.append("DEAD: " + ",".join(dead))

    # What the others already did this round (public ActionSubmitted events).
    lines.append("ALREADY DECIDED THIS ROUND:")
    others = [a for a in actions if a["hero"] != me["id"]]
    for a in others:
        if a["action"] == "attack" and a["target"] == me["id"]:
            attacker = state["heroes"][a["hero"]]
            lines.append(f"  id={a['hero']} attacks YOU: {damage(attacker, me, False)} dmg "
                         f"({damage(attacker, me, True)} if you defend) | addr={attacker['address']}")
        elif a["action"] == "attack":
            lines.append(f"  id={a['hero']} attacks id={a['target']}")
        else:
            lines.append(f"  id={a['hero']} {a['action']}s")          # "defends" / "heals"
    if not others:
        lines.append("  nobody yet")

    if last_chance:
        lines.append("LAST CHANCE: the round is about to close. Attack, defend or heal NOW (wait is not allowed).")
    return "\n".join(lines)
