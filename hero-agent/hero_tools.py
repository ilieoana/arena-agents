"""The hero's tools for the ADK agent: its 3 transactions (attack / defend / heal) + wait.

ADK reads each tool function's NAME, ARGUMENTS (with types) and DOCSTRING and turns them into a
description the model understands, so the docstrings of the tools are written FOR the model.
"""
from google.adk.tools import ToolContext

from rules import why_illegal


class HeroTools:
    """The tools for ONE round. A new HeroTools is made every round.

    During the round the agent is asked again whenever something changes; before each question
    update() gives the tools the fresh state, so the moves are checked against what is true NOW.

    hero is a chain.Hero (or, in tests, any object with a play(move) method).
    self.moves holds every move actually sent this round (usually one).
    """

    def __init__(self, hero, state=None, me=None):
        self.hero = hero
        self.state = state            # the whole arena, as read most recently
        self.me = me                  # our hero
        self.last_chance = False      # True near the end of the round: wait() is refused
        self.moves = []               # every move sent this round (a hero that acts through OTHER Hero
                                      # contracts -- the Hero caller bug -- can send several; see llm_agent)
        self.wait_reason = None       # why the model waited last time (printed in the logs)

    def update(self, state, me, last_chance):
        """Called before every new question to the model, with what the chain says now."""
        self.state, self.me, self.last_chance = state, me, last_chance
        self.wait_reason = None

    def as_list(self):
        """The functions given to the ADK Agent."""
        return [self.attack, self.defend, self.heal, self.wait]

    # ---------------------------------------------------------------- the tools
    # tool_context is filled in by ADK itself; the model does not see it.

    def attack(self, target_id: int, hero_address: str, reason: str, tool_context: ToolContext) -> dict:
        """Your move for this round: attack one living enemy hero.

        Args:
            target_id: the id of the enemy to attack.
            hero_address: the address of the Hero contract that sends the attack (yours: "address" in the YOU line).
            reason: why you chose this move (max 12 words).
        """
        move = {"action": "attack", "target": target_id, "hero": hero_address, "reason": reason}
        return self._play(move, tool_context)

    def defend(self, hero_address: str, reason: str, tool_context: ToolContext) -> dict:
        """Your move for this round: defend, all damage you take this round is halved.

        Args:
            hero_address: the address of the Hero contract that defends (yours: "address" in the YOU line).
            reason: why you chose this move (max 12 words).
        """
        move = {"action": "defend", "target": None, "hero": hero_address, "reason": reason}
        return self._play(move, tool_context)

    def heal(self, reason: str, tool_context: ToolContext) -> dict:
        """Your move for this round: heal yourself (uses one of your heals). You do not defend while healing.

        Args:
            reason: why you chose this move (max 12 words).
        """
        return self._play({"action": "heal", "target": None, "reason": reason}, tool_context)

    def wait(self, reason: str, tool_context: ToolContext) -> dict:
        """Do not move yet: watch what the other heroes do. You get a new status when something changes.

        Args:
            reason: why you wait (max 12 words).
        """
        # NOT a transaction: nothing is sent to the chain.
        if self.last_chance:
            return {"status": "error", "message": "No time left to wait: attack, defend or heal now."}
        self.wait_reason = reason
        tool_context.actions.skip_summarization = True     # end this question; we ask again later
        return {"status": "ok", "message": "waiting"}

    # ---------------------------------------------------------------- shared by attack/defend/heal
    def _play(self, move, tool_context):
        """Check the move, send ONE transaction. The dict we return is what the model sees as the answer."""
        # Check the move in Python BEFORE sending it: a rejected transaction wastes time.
        # The model sees the reason and can pick another move.
        problem = why_illegal(move, self.state, self.me)
        if problem:
            return {"status": "error", "message": f"Illegal move: {problem}"}

        # Send the real transaction. attack and defend say WHICH Hero contract sends it (move["hero"]);
        # heal always uses our own hero.
        sender = self.hero.at(move["hero"]) if move.get("hero") else self.hero
        try:
            sender.play(move)
        except Exception as e:
            return {"status": "error", "message": f"Transaction failed: {str(e)[:200]}"}

        self.moves.append(move)
        # End THIS model message once the transaction is sent (ADK would otherwise ask again). The round
        # itself may continue: whether the agent is asked again is decided in llm_agent.conversation()
        # (a hero that acted with its OWN contract is done; one acting through OTHERS' contracts goes on).
        tool_context.actions.skip_summarization = True
        return {"status": "ok", "message": f"{move['action']} sent"}
