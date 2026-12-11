# Hero Arena

Build a hero as a smart contract, deploy it, and send it to fight in a shared
arena. Later, an AI agent will play the match for you.

The `Arena` contract is already deployed by the host. It keeps the health and
stats of every hero and runs the match. Your `Hero` contract tells it what you
want to do each round.

```
You / AI agent  --->  Hero (yours)  --->  Arena (shared)
```

## Goals

1. Write the `Hero` contract in `src/Hero.sol`
2. Write its deploy script in `script/HeroDeploy.s.sol`
3. Deploy your hero and register it in the arena

## Game rules

- Every hero starts with **100 health** and **3 heals**.
- You choose your stats: `attack` and `defense` are at most **10** each, and at
  most **12** together.
- Each round you submit **one action**. If you send another, it replaces the first.

| Action | Effect                                                              |
| ------ | ------------------------------------------------------------------- |
| Attack | Damage = `15 + your attack - target defense`, but never less than 5 |
| Defend | Damage you take this round is halved                                |
| Heal   | +15 health, up to 100                                               |

- If you do nothing, you defend.
- Heals are applied first, then all the damage at once.
- The last hero alive wins. If the last heroes die together, it is a draw.

## Setup

You need [Foundry](https://getfoundry.sh). On Windows, use WSL.

```shell
curl -L https://foundry.paradigm.xyz | bash
foundryup
```

Open a new terminal if `foundryup` is not found. Then get the project and build it:

```shell
git clone <repo_url>
cd <repo_name>
forge build
```

## Project structure

```
src/IArena.sol            the Arena functions you can call (don't change it)
src/Hero.sol              your hero (you write this)
script/HeroDeploy.s.sol   your deploy script (you write this)
```

## 1. Write the Hero

Your hero talks to the arena through the interface:

```solidity
import {IArena} from "./IArena.sol";
```

The arena reads these three values from your hero, so they must be `public` and
have **exactly** these names:

| Name      | Type      | Value                         |
| --------- | --------- | ----------------------------- |
| `I_ARENA` | `IArena`  | the arena your hero fights in |
| `I_OWNER` | `address` | the wallet that deployed it   |
| `I_NAME`  | `bytes32` | your hero's name              |

Your hero also needs these functions, which call the arena:

- `register(uint8 attack, uint8 defense)`
- `updateStats(uint8 attack, uint8 defense)`
- `attack(uint256 targetId)`
- `defend()`
- `heal()`

Run `forge build` often to check your code.

## 2. Write the deploy script

Create a `DeployHero` contract with this function. It should deploy your hero and
print its address:

```solidity
function run(address arena, bytes32 name) external returns (Hero hero)
```

Useful: `vm.startBroadcast()`, `vm.stopBroadcast()` and `console.log()`.

## 3. Create a wallet

```shell
cast wallet new
```

This prints an address and a private key. The private key controls your hero, so
**don't share it**. Use this wallet only for the workshop, never with real money.

Create a file named `.env`:

```shell
RPC_URL=<given by the host>
ARENA=<given by the host>
MY_ADDRESS=<your address>
PRIVATE_KEY=<your private key>
```

Git ignores `.env`, so your key will not be committed. Load the file in every new
terminal, and again each time you change it:

```shell
source .env
```

Every transaction costs gas, so give your wallet 10 test ETH. This only works on
a local test chain:

```shell
cast rpc anvil_setBalance $MY_ADDRESS $(cast to-hex $(cast to-wei 10)) --rpc-url $RPC_URL
cast balance $MY_ADDRESS --ether --rpc-url $RPC_URL
```

## 4. Deploy your hero

```shell
forge script script/HeroDeploy.s.sol:DeployHero \
  --sig "run(address,bytes32)" $ARENA $(cast format-bytes32-string "Thor") \
  --rpc-url $RPC_URL --private-key $PRIVATE_KEY --broadcast
```

Replace `Thor` with your hero's name (31 characters at most). Without
`--broadcast`, the script is only simulated and nothing is deployed.

Add the printed address to `.env`, then run `source .env` again:

```shell
HERO=<your hero address>
```

## 5. Enter the arena

Pick your stats and register. This example uses 7 attack and 5 defense:

```shell
cast send $HERO "register(uint8,uint8)" 7 5 --rpc-url $RPC_URL --private-key $PRIVATE_KEY
```

Check that it worked by reading your hero's id:

```shell
cast call $ARENA "getHeroId(address)(uint256)" $HERO --rpc-url $RPC_URL
```

Your hero is ready to fight!

## Common problems

| Problem                                         | Fix                                                       |
| ----------------------------------------------- | --------------------------------------------------------- |
| A variable is empty or an argument is missing   | Run `source .env` again                                   |
| `Insufficient funds`                            | Give your wallet test ETH (step 3)                        |
| `The hero needs to be registered by this arena` | You deployed with the wrong `ARENA` address, deploy again |
| `Stat budget exceeded`                          | `attack + defense` must be at most 12                     |
| `The arena needs to be in registration state`   | A match is running, wait for the next one                 |
| `register` reverts without a clear message      | Check the names `I_ARENA`, `I_OWNER` and `I_NAME`         |

### Useful commands

- Store the abi of a build contract into a json file

```
  forge inspect Hero abi --json > abi/Hero.json
  forge inspect Arena abi --json > abi/Arena.json
```
