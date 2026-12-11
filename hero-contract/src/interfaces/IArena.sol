// SPDX-License-Identifier: MIT
pragma solidity ^0.8.24;

/// @title IArena - everything your Hero needs to know about the Arena
/// @notice The Arena is already deployed by the host. You only need its address.
/// @dev An interface only lists functions, without their code. It tells Solidity
///      how to call a contract that is already deployed: IArena(arenaAddress).
interface IArena {
    /*//////////////////////////////////////////////////////////////
                                 Types
    //////////////////////////////////////////////////////////////*/
    /// @notice The state of the match
    enum Phase {
        Registration, // heroes can join and change their stats
        Collect, // a match is running, heroes can submit actions
        Ended // the match is over
    }

    /// @notice What a hero can do in a round
    enum ActionType {
        None, // not a valid action, submitting it reverts
        Attack, // damage another hero
        Defend, // halve the damage you take this round
        Heal // get up to 15 health back
    }

    /*//////////////////////////////////////////////////////////////
                    Actions (called by your Hero)
    //////////////////////////////////////////////////////////////*/
    /// @notice Enter the arena with your hero and choose its stats.
    /// @dev The arena reads I_ARENA, I_OWNER and I_NAME from your hero, so they
    ///      must be public and have exactly these names.
    ///      Your hero starts with 100 health and 3 heals.
    ///      Reverts if:
    ///       - the arena is not in the Registration phase
    ///       - your hero was deployed with a different arena address
    ///       - the caller is not the hero or its owner
    ///       - the hero is already registered
    ///       - the arena is full (30 heroes)
    ///       - the stats break the limits below
    /// @param hero - the address of the hero. From inside your Hero: address(this)
    /// @param attack - attack stat, at most 10
    /// @param defense - defense stat, at most 10 (attack + defense at most 12)
    /// @return id - the id of your hero in the arena, the first hero gets 0
    function register(address hero, uint8 attack, uint8 defense) external returns (uint256 id);

    /// @notice Replace your hero's attack and defense with new values.
    /// @dev Must be called by the Hero contract, because the arena uses msg.sender
    ///      to know which hero to change.
    ///      Reverts if:
    ///       - the arena is not in the Registration phase
    ///       - the hero is not registered
    ///       - the stats break the same limits as in register
    /// @param attack - the new attack stat
    /// @param defense - the new defense stat
    function updateStats(uint8 attack, uint8 defense) external;

    /// @notice Choose what your hero does this round.
    /// @dev Must be called by the Hero contract, because the arena uses msg.sender
    ///      to know which hero is acting.
    ///      The action is only saved here. Its effect happens when the host
    ///      resolves the round: heals first, then all the damage at once.
    ///      If you call it again in the same round, the new action replaces the old one.
    ///      If you don't call it at all, your hero defends.
    ///      Reverts if:
    ///       - no match is running, or the round is already closed
    ///       - your hero is not registered, or is dead
    ///       - the action is None
    ///       - Attack: the target is not registered, is dead, or is your own hero
    ///       - Heal: you have no heals left, or you are already at 100 health
    /// @param action - for example IArena.ActionType.Attack
    /// @param target - the id of the hero to attack (ignored for Defend and Heal, use 0)
    function submitAction(ActionType action, uint256 target) external;

    /*//////////////////////////////////////////////////////////////
        Views: they only read data. Calling them from outside the
        chain (for example with `cast call`) is free.
    //////////////////////////////////////////////////////////////*/
    /// @notice Where the match is right now.
    /// @dev Actions are accepted while phase is Collect and block.number <= endBlock.
    ///      After endBlock the round is closed, until the host resolves it.
    /// @return phase - the current phase of the match
    /// @return round - the current round number. It is 0 before the first match and
    ///         keeps counting in the next matches, it does not go back to 1
    /// @return endBlock - the last block that accepts actions for this round
    function getRoundInfo() external view returns (Phase phase, uint256 round, uint256 endBlock);

    /// @notice How many heroes are registered, including the dead ones.
    /// @dev Ids go from 0 to getHeroCount() - 1, so you can loop over all heroes.
    function getHeroCount() external view returns (uint256);

    /// @notice Find the id of a hero from its contract address.
    /// @dev Reverts if the hero is not registered.
    /// @param hero - the address of the Hero contract (not the owner's wallet)
    function getHeroId(address hero) external view returns (uint256);

    /// @notice True if the hero has more than 0 health.
    /// @dev Does not revert for an id that doesn't exist, it returns false.
    /// @param heroId - the id of the hero to check
    function isAlive(uint256 heroId) external view returns (bool);

    /// @notice The current health of a hero, from 0 (dead) to 100.
    /// @dev It only changes when a round is resolved, or when the host resets the
    ///      match. Returns 0 for an id that doesn't exist.
    /// @param heroId - the id of the hero to check
    function getHeroHealth(uint256 heroId) external view returns (uint16);

    /// @notice How many heals a hero can still use in this match, from 0 to 3.
    /// @dev A heal is used up when the round is resolved, not when it is submitted.
    /// @param heroId - the id of the hero to check
    function getHeroHealsLeft(uint256 heroId) external view returns (uint8);

    /// @notice The attack stat of a hero, from 0 to 10.
    /// @dev Damage = 15 + attacker's attack - target's defense, at least 5.
    ///      Halved (rounded down) if the target defends.
    /// @param heroId - the id of the hero to check
    function getHeroAttackStat(uint256 heroId) external view returns (uint8);

    /// @notice The defense stat of a hero, from 0 to 10. Each point blocks 1 damage.
    /// @dev Always active. The Defend action halves the damage on top of it.
    /// @param heroId - the id of the hero to check
    function getHeroDefenseStat(uint256 heroId) external view returns (uint8);
}
