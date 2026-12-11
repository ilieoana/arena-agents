"""The game rules, written in Python. No chain, no LLM: just plain functions.

Same numbers as in Arena.sol.
"""

BASE_DAMAGE = 15
MIN_DAMAGE = 5
HEAL_AMOUNT = 15
MAX_HEALTH = 100


def damage(attacker, target, target_defends):
    """Damage of one attack, exactly like Arena._damage.

    Example: attacker atk=8, target def=4 -> 15 + 8 - 4 = 19 damage (9 if the target defends).
    Never less than MIN_DAMAGE (5), even against a very high defense.
    """
    dmg = max(BASE_DAMAGE + attacker["attack"] - target["defense"], MIN_DAMAGE)
    return dmg // 2 if target_defends else dmg


def enemies_of(me, state):
    """All heroes that are alive and are not me."""
    return [h for h in state["heroes"] if h["alive"] and h["id"] != me["id"]]


def why_illegal(move, state, me):
    """None if the move is allowed, otherwise a short explanation (shown to the LLM).

    move is a dict like {"action": "attack", "target": 2}. We check it here so we don't send a
    transaction the Arena contract would reject anyway.
    """
    action = move.get("action")
    if action == "attack":
        alive_ids = [e["id"] for e in enemies_of(me, state)]
        if move.get("target") not in alive_ids:
            return f"target must be one of the living enemies: {alive_ids}"
        return None
    if action == "heal":
        if me["heals"] <= 0:
            return "no heals left"
        if me["health"] >= MAX_HEALTH:
            return "already at full health"
        return None
    if action == "defend":
        return None
    return f"unknown action {action!r}"


def is_legal(move, state, me):
    return why_illegal(move, state, me) is None


def fallback(state, me):
    """Last resort when we ran out of time to act for ourselves: attack the weakest living enemy.

    Sent from our OWN Hero (hero=None). Returns None if there is no living enemy to hit.
    """
    enemies = enemies_of(me, state)
    if not enemies:
        return None
    weakest = min(enemies, key=lambda h: h["health"])
    return {"action": "attack", "target": weakest["id"], "hero": None,
            "reason": "fallback: out of time, hit weakest enemy"}
