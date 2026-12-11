"""The hero's brain: HeroAgent.play_round() decides AND plays one round.

A round is a short CONVERSATION with a Google ADK agent (one session per round):

  round starts      -> message 1: status            -> the agent calls wait()   (no transaction)
  #2 attacks #1     -> message 2: status + news     -> the agent calls wait()
  #3 attacks YOU    -> message 3: status + news     -> the agent calls defend() -> ONE transaction, done
  ...
  near the end      -> "LAST CHANCE": waiting is refused, it must move
  own hero not acted -> fallback: attack the weakest enemy from our own Hero (rules.fallback)

The model sees the whole conversation every time (same session), so it remembers what it saw before.
We only send a new message when something CHANGED (a hero acted, or last chance), so we don't spend a
model call every block.

ADK words used here:
  Agent   = model + instructions + tools
  tool    = a normal Python function the model may decide to call (ADK runs it for us)
  Runner  = runs the agent: sends our message to the model, calls the tools it asks for, repeats
  session = the conversation history (one per round)
"""
import asyncio
import logging
import os

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.runners import InMemoryRunner
from google.genai import types

from hero_tools import HeroTools
from prompts import describe_round, instructions
from rules import fallback

APP_NAME = "arena"       # ADK needs an app name and a user id for its sessions; any text works
USER_ID = "hero"
MAX_LLM_CALLS = 4        # per message: a few retries if the model picks an illegal move, then stop
LAST_CHANCE_BLOCKS = 5   # from this many blocks left: "LAST CHANCE", wait() is refused
STOP_LLM_BLOCKS = 2      # at this many blocks left (or fewer) no more model calls: the fallback tx needs the
                         # next block to be mined in, plus one spare block in case it is a little late
MAX_THINK_S = 15         # upper bound on how long we wait for ONE model answer (the round length caps it too)
POLL_S = 0.5             # how often we look at the chain for news

# ADK prints long tracebacks on errors; we already print a one-line reason.
logging.getLogger("google_adk").setLevel(logging.DEBUG)
# logging.basicConfig()


def model():
    """The model name (or, in tests, a fake model object)."""
    return os.getenv("AGENT_MODEL", "gemini-3.5-flash-lite")


class HeroAgent:
    """Plays the rounds for one hero.

    hero          a chain.Hero: its play(move) sends the transaction
    strategy_file your strategy (strategy.md), re-read every round: you can edit it during the match
    block_time    seconds per block (to know how long the model may think)
    """

    def __init__(self, hero, strategy_file, use_llm=True, show_prompt=False, block_time=2.0):
        self.hero = hero
        self.strategy_file = strategy_file
        self.use_llm = use_llm
        self.show_prompt = show_prompt
        self.block_time = block_time

    def play_round(self, look):
        """Play this round. Returns the move sent (or a summary of several), or None if we sent nothing.

        look() reads the chain NOW and returns (state, me, actions); we call it whenever we need fresh data.
        If OUR OWN hero has not acted by the time the model is done (it only waited, timed out, or spent
        the round acting through OTHER heroes' contracts), we play the fallback: attack the weakest enemy
        from our own Hero. This makes sure every agent deals its own damage even when it ran out of time.
        """
        tools = HeroTools(self.hero)   # this round's tools; they remember what was sent
        if self.use_llm:
            try:
                # ADK is async; asyncio.run runs the whole round's conversation from normal code.
                # (One asyncio.run per round: the model client must stay in the same event loop.)
                asyncio.run(self.conversation(tools, look))
            except Exception as e:
                # Any moves already sent this round still stand; the fallback below still runs.
                print(f"  agent stopped ({type(e).__name__}: {str(e)[:100]})")

        # Fallback: if our OWN hero has not acted and the round is still open, attack the weakest enemy
        # ourselves. "Acted for ourselves" = the chain marks us acted, OR we sent a move through our own
        # Hero this round (moves sent through OTHER heroes' contracts -- deflections -- do not count).
        state, me, _ = look()
        acted_for_self = me["acted"] or any(
            m.get("hero") is None or m["hero"].lower() == self.hero.address.lower()
            for m in tools.moves)
        if me["alive"] and not acted_for_self and state["blocks_left"] >= 1:
            move = fallback(state, me)
            if move:
                try:
                    self.hero.play(move)          # our own Hero
                    tools.moves.append(move)
                except Exception as e:            # round may have closed in the meantime
                    print(f"  fallback not sent ({type(e).__name__}: {str(e)[:80]})")

        if tools.moves:
            # A hero that acts through other heroes' contracts can send several moves in one round;
            # return one summary line for the round log (run_hero prints it).
            if len(tools.moves) > 1:
                return {"action": "multi", "target": None, "hero": None,
                        "reason": f"{len(tools.moves)} moves: " + ", ".join(m["action"] for m in tools.moves)}
            return tools.moves[0]
        return None            # nothing sent (no living enemy, or round closed): contract default applies

    # ---------------------------------------------------------------- the ADK part
    async def conversation(self, tools, look):
        """Talk to the agent during the round until it moves (or time is up)."""
        runner = InMemoryRunner(agent=self.build_agent(tools), app_name=APP_NAME)   # "in memory" = nothing saved to disk
        # ONE session for the whole round = one conversation: every new message is added to the history.
        session = await runner.session_service.create_session(app_name=APP_NAME, user_id=USER_ID)

        last_news = None
        # We keep consulting the model until the round is nearly closed (we do NOT stop once our own
        # hero has acted). The Arena lets an action be overwritten within a round, so an agent can
        # revise: attack, then -- if it sees an attack aimed at it -- switch to defend, or keep its
        # move. We only ask again when the situation CHANGES (see `news`), so an agent that has decided
        # and sees nothing new is not re-consulted and spends no extra model calls.
        while True:
            state, me, actions = look()                       # fresh from the chain
            blocks_left = state["blocks_left"]
            if blocks_left <= STOP_LLM_BLOCKS:
                return                                        # too late to act -> done
            last_chance = blocks_left <= LAST_CHANCE_BLOCKS

            # Only ask again if something CHANGED: a new or overwritten action, or last chance.
            # (Contents, not just the count: an overwritten action does not grow the count.)
            news = (tuple((a["hero"], a["action"], a["target"]) for a in actions), last_chance)
            if news == last_news:
                await asyncio.sleep(POLL_S)
                continue
            last_news = news

            tools.update(state, me, last_chance)              # the tools check moves against the fresh state
            status_text = describe_round(state, me, actions, last_chance)
            if self.show_prompt:
                print(status_text)

            # Seconds the model may think: the blocks we can still use, minus 1 s for the transaction,
            # capped at MAX_THINK_S. Longer rounds (more blocks, or a bigger BLOCK_TIME_S) give more time.
            timeout_s = max(1, min(MAX_THINK_S, (blocks_left - STOP_LLM_BLOCKS) * self.block_time - 1))
            try:
                await asyncio.wait_for(self.ask(runner, session.id, status_text), timeout_s)
            except asyncio.TimeoutError:
                # The model did not answer in time. Not fatal: skip this message and look again.
                # (A single-move hero just makes no move this round; a multi-move hero keeps reacting.)
                print(f"  blocks_left {blocks_left}: model too slow ({timeout_s:.0f}s), skipped this message")
                last_news = None           # re-ask on the next look even if nothing else changed
                continue
            if tools.wait_reason:
                print(f"  blocks_left {blocks_left}: wait | {tools.wait_reason}")

    def build_agent(self, tools):
        """Agent = which model + what it is told (instructions) + what it can do (tools)."""


        with open(self.strategy_file) as f:
            strategy = f.read()

        # print(instructions(strategy))

        return LlmAgent(
            name="hero",
            model=model(),
            static_instruction=instructions(strategy),   # static: sent as-is (no {placeholders} templating)
            tools=tools.as_list(),
            generate_content_config=types.GenerateContentConfig(
                temperature=0.2,                         # low = steady choices; avoids flip-flopping when it revises a move
                # Gemini 3 models: as little thinking as possible = fast. (thinking_budget=0 is Gemini 2.5 only: 400 error.)
                thinking_config=types.ThinkingConfig(thinking_level="minimal"),
            ),
        )

    @staticmethod
    async def ask(runner, session_id, status_text):
        """Send ONE message in the round's conversation; returns when the agent stops
        (it moved / waited / only talked / used MAX_LLM_CALLS)."""
        message = types.Content(role="user", parts=[types.Part(text=status_text)])
        # run_async gives us "events" (model answered, tool called, tool answered...). We just let them
        # pass: the tools do the real work.
        async for event in runner.run_async(user_id=USER_ID, session_id=session_id, new_message=message,
                                            run_config=RunConfig(max_llm_calls=MAX_LLM_CALLS)):
            for call in event.get_function_calls():
                print(f"  -> tool call: {call.name}({call.args})")
            for resp in event.get_function_responses():
                print(f"  <- tool result: {resp.name} -> {resp.response}")

