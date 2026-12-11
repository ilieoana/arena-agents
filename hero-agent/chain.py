"""Everything that talks to the blockchain, as 3 small classes:

  Wallet  your connection to the chain + your private key: reads blocks, sends transactions
  Arena   the Arena contract: read the match state, register a hero, read events
  Hero    YOUR Hero contract (you deploy it yourself, e.g. with Foundry): attack / defend / heal

Web3 in 4 words:
  - the CHAIN (anvil on your PC) is a shared database that nobody can cheat on
  - a CONTRACT (Arena, Hero) is a program living on the chain, at an ADDRESS (0x5FbD...)
  - READING from a contract (.call()) is free and instant
  - WRITING (attack, register...) is a TRANSACTION: signed with your PRIVATE KEY, then put in a BLOCK
"""
import json
import pathlib

from web3 import Web3

ABI_DIR = pathlib.Path(__file__).parent / "abi"


def load_abi(name):
    """Read abi/Arena.json or abi/Hero.json.

    The ABI is the "menu" of a contract: the list of its functions and events, so Python knows how
    to call them. `forge build` generates it from your .sol files. It is NOT the contract itself (that is
    the bytecode): we can call contracts that are already on the chain, but not deploy new ones.
    """
    return json.loads((ABI_DIR / f"{name}.json").read_text())


# ---------------------------------------------------------------- Wallet
class Wallet:
    """A connection to the chain (w3) + one private key that signs our transactions."""

    def __init__(self, rpc_url, private_key):
        # rpc_url = address of the chain node (anvil: http://127.0.0.1:8545)
        self.w3 = Web3(Web3.HTTPProvider(rpc_url))
        if not self.w3.is_connected():
            raise SystemExit(f"Cannot reach the chain at {rpc_url}. Is anvil running?")
        self.account = self.w3.eth.account.from_key(private_key)   # private key -> public address

    @property
    def address(self):
        return self.account.address

    @property
    def block_number(self):
        """The newest block = the chain's clock."""
        return self.w3.eth.block_number

    def contract(self, abi_name, address):
        """A Python object for a contract that is already on the chain: its address + its ABI."""
        return self.w3.eth.contract(address=address, abi=load_abi(abi_name))

    def send(self, fn):
        """Sign and send ONE transaction and wait until it is mined (= put in a block).

        fn is a contract function ready to be called, e.g. hero.functions.attack(2).
        If the contract rejects it, this raises an error with the reason (e.g. 'Round is closed').
        Returns the "receipt": the proof the transaction is in a block.
        """
        tx = fn.build_transaction({
            "from": self.address,
            # nonce = how many transactions this wallet already sent (0, 1, 2...). Every transaction
            # needs the next number. Two programs using the SAME wallet at the same time pick the
            # same nonce -> "replacement transaction underpriced". So: one wallet per program.
            "nonce": self.w3.eth.get_transaction_count(self.address),
        })
        signed = self.account.sign_transaction(tx)              # the signature proves we sent it
        tx_hash = self.w3.eth.send_raw_transaction(signed.raw_transaction)
        receipt = self.w3.eth.wait_for_transaction_receipt(tx_hash)  # waits until a block includes it
        # A transaction can be in a block and still have FAILED (status 0 = "reverted"): e.g. the round was
        # open when we sent it, but already closed in the block that included it. Nothing changed on chain.
        if receipt["status"] == 0:
            raise RuntimeError("transaction reverted (the round probably closed before it was mined)")
        return receipt


# ---------------------------------------------------------------- Arena
# The order of the fields in each hero, exactly as Arena.getGameState() returns them
# (Solidity names: id, hero, name, health, attack, defense, healsLeft, alive, actedThisRound).
# If you change the Hero struct in Arena.sol, update this list too, or every field after the change shifts.
HERO_FIELDS = ["id", "address", "name", "health", "attack", "defense", "heals", "alive", "acted"]


def read_hero(values):
    """One hero from getGameState as a dict. The name comes as bytes32 ("agent1" + zero bytes): make it text."""
    hero = dict(zip(HERO_FIELDS, values, strict=True))       # strict: error if the number of fields changes
    hero["name"] = hero["name"].rstrip(b"\0").decode(errors="replace")
    return hero

REGISTRATION, ROUND_OPEN, ENDED = 0, 1, 2      # Arena phases

# The action codes in the ActionSubmitted event (the enum in Arena.sol: 0 = no action yet).
# Read from the Hero bytecode: attack() sends 1, defend() sends 2, heal() sends 3.
ACTION_NAMES = {1: "attack", 2: "defend", 3: "heal"}


class Arena:
    """The Arena contract (deployed by the admin). We read it, and register our hero in it."""

    def __init__(self, wallet, address):
        self.wallet = wallet
        self.contract = wallet.contract("Arena", address)

    @property
    def address(self):
        return self.contract.address

    def state(self):
        """The whole match in ONE read call (Arena.getGameState). Returns a plain dict. Free: no transaction."""
        phase, round_no, end_block, blocks_left, heroes = self.contract.functions.getGameState().call()
        return {
            "phase": phase,              # REGISTRATION, ROUND_OPEN or ENDED
            "round": round_no,           # 1, 2, 3...
            "end_block": end_block,      # last block in which actions are accepted for this round
            "blocks_left": blocks_left,  # end_block - current block (0 = round is closed)
            "heroes": [read_hero(h) for h in heroes],   # list of dicts, index = hero id
        }

    def hero_id(self, hero_address):
        """Our hero's id in the Arena, or None if it is not registered."""
        registered = self.contract.functions.sRegistered(hero_address).call()   # 0 = no, else id + 1
        return registered - 1 if registered else None

    def register(self, hero_address, attack, defense):
        """Register a Hero with its stats (only before the match starts). Returns its id."""
        self.wallet.send(self.contract.functions.register(hero_address, attack, defense))
        return self.hero_id(hero_address)

    def round_blocks(self):
        """How many blocks one round lasts (set by the admin)."""
        return self.contract.functions.sRoundBlocks().call()

    # EVENTS are messages the contract writes into a block, e.g. "RoundStarted(round 3, endBlock 55)".
    # They are public: every program can read what every hero did.
    def actions_in_round(self, round_no, from_block):
        """Who already acted in this round, from the ActionSubmitted events.

        Returns a list like [{"hero": 2, "action": "attack", "target": 0}, {"hero": 3, "action": "heal", ...}].
        from_block = the block where the round started (we don't need to search older blocks).
        """
        logs = self.contract.events.ActionSubmitted().get_logs(from_block=from_block, to_block="latest")
        # One action per hero: the Arena lets an action be overwritten within a round (a hero can
        # submit again), so the LATEST event for a hero is its current move. Keyed by hero id, the
        # last event wins. (Normal heroes submit once, so this changes nothing for them.)
        latest = {}
        for ev in logs:
            if ev.args.round == round_no:
                latest[ev.args.heroId] = {"hero": ev.args.heroId,
                                          "action": ACTION_NAMES.get(ev.args.kind, "?"),
                                          "target": ev.args.target}
        return list(latest.values())

    def round_started_events(self, from_block, to_block):
        return self.contract.events.RoundStarted().get_logs(from_block=from_block, to_block=to_block)

    def match_ended_events(self, from_block, to_block):
        return self.contract.events.MatchEnded().get_logs(from_block=from_block, to_block=to_block)


# ---------------------------------------------------------------- Hero
class Hero:
    """YOUR Hero contract. Your wallet owns it; it sends your actions to the Arena.

    Each action is ONE transaction. The contract rejects it if the round is closed or you already acted.
    """

    def __init__(self, wallet, address):
        self.wallet = wallet
        self.contract = wallet.contract("Hero", address)

    @property
    def address(self):
        return self.contract.address

    def at(self, address):
        """The Hero contract at ANOTHER address, used with the SAME wallet (our key signs the transactions).
        The Hero contract decides if our wallet may use it (normally only its owner may)."""
        return Hero(self.wallet, Web3.to_checksum_address(address))   # web3 only accepts checksum addresses

    def attack(self, target_id):
        self.wallet.send(self.contract.functions.attack(target_id))

    def defend(self):
        self.wallet.send(self.contract.functions.defend())

    def heal(self):
        self.wallet.send(self.contract.functions.heal())

    def register(self, attack, defense):
        self.wallet.send(self.contract.functions.register(attack, defense))
        return self.contract.functions.getId().call()

    def play(self, move):
        """Play a move dict like {"action": "attack", "target": 2} = ONE transaction."""
        if move["action"] == "attack":
            self.attack(move["target"])
        elif move["action"] == "heal":
            self.heal()
        else:
            self.defend()


