"""Rules checks for the engine. Run with: python test_engine.py"""

import random

from engine import (
    BETTING,
    DEALER_TURN,
    GAME_OVER,
    LOSS,
    NATURAL,
    PLAYER_TURN,
    PUSH,
    ROUND_OVER,
    WIN,
    Card,
    Game,
    Hand,
    money,
)


def stack(game, cards):
    """Force the next draws, in order. Filler underneath keeps the shoe from
    hitting its reshuffle threshold and discarding the stack."""
    filler = [Card("5", "clubs") for _ in range(150)]
    game.shoe._cards = filler + list(reversed(cards))


def C(rank, suit="spades"):
    return Card(rank, suit)


def check(label, condition):
    print(f"  {'PASS' if condition else 'FAIL'}  {label}")
    assert condition, label


def test_hand_totals():
    print("hand totals")
    soft = Hand(cards=[C("A"), C("6")])
    check("A+6 is soft 17", soft.total == 17 and soft.is_soft)
    soft.add(C("9"))
    check("A+6+9 hardens to 16", soft.total == 16 and not soft.is_soft)
    three_aces = Hand(cards=[C("A"), C("A"), C("A")])
    check("three aces total 13", three_aces.total == 13)
    check("A+K is blackjack", Hand(cards=[C("A"), C("K")]).is_blackjack)
    check(
        "21 after a split is not blackjack",
        not Hand(cards=[C("A"), C("K")], from_split=True).is_blackjack,
    )
    check("K+Q counts as a pair", Hand(cards=[C("K"), C("Q")]).is_pair)


def test_blackjack_pays_3_to_2():
    print("blackjack pays 3:2")
    game = Game(500)
    game.set_bet(100)
    stack(game, [C("A"), C("9"), C("K"), C("7")])
    game.deal()
    check("round settles immediately", game.state == ROUND_OVER)
    check("hand flagged as a natural", game.hands[0].outcome == NATURAL)
    check("bankroll 400 -> 650", game.bankroll == 650)
    check("net profit is 150", game.last_net == 150)

    odd = Game(100)
    odd.set_bet(5)
    stack(odd, [C("A"), C("9"), C("Q"), C("7")])
    odd.deal()
    check("a $5 natural pays $7.50", odd.last_net == 7.5)
    check("money() keeps the cents", money(7.5) == "$7.50")


def test_push_on_two_naturals():
    print("both blackjack")
    game = Game(500)
    game.set_bet(50)
    stack(game, [C("A"), C("A"), C("K"), C("Q")])
    game.deal()
    check("outcome is a push", game.hands[0].outcome == PUSH)
    check("bankroll unchanged", game.bankroll == 500)


def test_dealer_blackjack_beats_20():
    print("dealer blackjack")
    game = Game(500)
    game.set_bet(50)
    stack(game, [C("K"), C("A"), C("Q"), C("J")])
    game.deal()
    check("player loses", game.hands[0].outcome == LOSS)
    check("hole card is exposed", not game.hole_hidden)
    check("bankroll 500 -> 450", game.bankroll == 450)


def test_hit_and_bust():
    print("hit and bust")
    game = Game(500)
    game.set_bet(25)
    stack(game, [C("10"), C("9"), C("6"), C("7"), C("10")])
    game.deal()
    check("player acts first", game.state == PLAYER_TURN)
    game.hit()
    check("player busts at 26", game.hands[0].is_bust)
    check("busting ends the round with no dealer draw", game.state == ROUND_OVER)
    check("bankroll 475 stays lost", game.bankroll == 475)


def test_double_down():
    print("double down")
    game = Game(500)
    game.set_bet(50)
    stack(game, [C("6"), C("10"), C("5"), C("7"), C("10"), C("10")])
    game.deal()
    check("double is offered on two cards", game.can_double())
    game.double_down()
    check("stake doubled to 100", game.hands[0].bet == 100)
    check("exactly one extra card", len(game.hands[0].cards) == 3)
    check("turn passes to the dealer", game.state == DEALER_TURN)
    while game.dealer_step():
        pass
    check("player 21 beats dealer 17", game.hands[0].outcome == WIN)
    check("bankroll 400 -> 600", game.bankroll == 600)


def test_double_blocked_without_funds():
    print("double needs chips")
    game = Game(60)
    game.set_bet(50)
    stack(game, [C("6"), C("10"), C("5"), C("7"), C("10")])
    game.deal()
    check("cannot double on $10 left", not game.can_double())
    game.double_down()
    check("call is a no-op", game.hands[0].bet == 50)


def test_split():
    print("split")
    game = Game(500)
    game.set_bet(50)
    # player 8,8 vs dealer 9,7. Split draws 3 to hand 1, then 10 on the hit,
    # 10 to hand 2, and the dealer's ace takes 16 to 17.
    stack(game, [C("8"), C("9"), C("8"), C("7"), C("3"), C("10"), C("10"), C("A")])
    game.deal()
    check("split is offered on a pair", game.can_split())
    game.split()
    check("two hands in play", len(game.hands) == 2)
    check("second bet is posted", game.bankroll == 400)
    check("first hand drew a card", len(game.hands[0].cards) == 2)
    check("still hand 1's turn", game.active == 0)
    game.hit()  # 8 + 3 + 10 = 21
    check("21 auto-advances to hand 2", game.active == 1)
    check("hand 2 was dealt into", len(game.hands[1].cards) == 2)
    game.stand()  # 8 + 10 = 18
    check("dealer turn after both hands", game.state == DEALER_TURN)
    while game.dealer_step():
        pass
    check("dealer stands on 17", game.dealer.total == 17)
    check("hand 1 wins with 21", game.hands[0].outcome == WIN)
    check("hand 2 wins with 18", game.hands[1].outcome == WIN)
    check("bankroll 400 -> 600", game.bankroll == 600)


def test_split_aces_get_one_card():
    print("split aces")
    game = Game(500)
    game.set_bet(50)
    stack(game, [C("A"), C("9"), C("A"), C("8"), C("K"), C("5"), C("10")])
    game.deal()
    game.split()
    check("both ace hands are locked", all(h.locked for h in game.hands))
    check("one card each", all(len(h.cards) == 2 for h in game.hands))
    check("no more player action", game.state == DEALER_TURN)
    check("A+K after split scores 21, not blackjack", not game.hands[0].is_blackjack)


def test_split_cap():
    print("split cap")
    game = Game(1000)
    game.set_bet(50)
    stack(game, [C("8"), C("9"), C("8"), C("7")] + [C("8")] * 8 + [C("2")] * 8)
    game.deal()
    for _ in range(5):
        if game.can_split():
            game.split()
    check("no more than 4 hands", len(game.hands) <= Game.MAX_HANDS)


def test_dealer_stands_on_soft_17():
    print("dealer soft 17")
    game = Game(500)
    game.set_bet(25)
    stack(game, [C("10"), C("A"), C("9"), C("6")])
    game.deal()
    game.stand()
    while game.dealer_step():
        pass
    check("dealer stopped on soft 17", game.dealer.total == 17)
    check("player 19 wins", game.hands[0].outcome == WIN)


def test_dealer_busts():
    print("dealer bust")
    game = Game(500)
    game.set_bet(25)
    stack(game, [C("10"), C("10"), C("7"), C("6"), C("10")])
    game.deal()
    game.stand()
    while game.dealer_step():
        pass
    check("dealer over 21", game.dealer.is_bust)
    check("player wins on 17", game.hands[0].outcome == WIN)
    check("bankroll 475 -> 525", game.bankroll == 525)


def test_bet_limits():
    print("betting")
    game = Game(80)
    game.set_bet(500)
    check("bet clamped to bankroll", game.bet == 80)
    game.set_bet(1)
    check("bet floored at the table minimum", game.bet == Game.MIN_BET)
    game.adjust_bet(25)
    check("adjust works", game.bet == 30)
    game.deal()
    game.adjust_bet(25)
    check("bet locked once cards are out", game.bet == 30)

    short = Game(3)
    short.set_bet(1)
    check("under the minimum you bet what you have", short.bet == 3)


def test_game_over_at_zero():
    print("game over")
    game = Game(50)
    game.bet_all()
    stack(game, [C("10"), C("10"), C("6"), C("10")])
    game.deal()
    game.stand()
    while game.dealer_step():
        pass
    check("bankroll wiped out", game.bankroll == 0)
    check("state is game over", game.state == GAME_OVER)
    game.next_round()
    check("cannot deal another round", game.state == GAME_OVER)
    game.restart()
    check("restart rebuys", game.bankroll == Game.STARTING_BANKROLL and game.state == BETTING)


def test_random_soak():
    """Play many rounds with random legal actions; money must always balance."""
    print("soak test")
    rng = random.Random(7)
    for seed in range(60):
        game = Game(500, seed=seed)
        exposure = 0.0
        for _ in range(40):
            if game.state != BETTING:
                break
            game.set_bet(rng.choice([5, 25, 50]))
            staked = game.bet
            before = game.bankroll
            game.deal()
            while game.state == PLAYER_TURN:
                moves = ["hit", "stand"]
                if game.can_double():
                    moves.append("double")
                if game.can_split():
                    moves.append("split")
                move = rng.choice(moves)
                if move == "hit":
                    game.hit()
                elif move == "stand":
                    game.stand()
                elif move == "double":
                    staked += game.current_hand.bet
                    game.double_down()
                else:
                    staked += game.current_hand.bet
                    game.split()
            while game.state == DEALER_TURN:
                game.dealer_step()
            total_bets = sum(h.bet for h in game.hands)
            payout = sum(h.payout for h in game.hands)
            assert abs(game.bankroll - (before - total_bets + payout)) < 1e-6, "chips leaked"
            assert game.bankroll >= 0, "bankroll went negative"
            assert all(h.total <= 21 or h.is_bust for h in game.hands)
            assert game.state in (ROUND_OVER, GAME_OVER)
            exposure += total_bets
            game.next_round()
    check("chip counts balance over ~2000 random rounds", True)


if __name__ == "__main__":
    for test in [
        test_hand_totals,
        test_blackjack_pays_3_to_2,
        test_push_on_two_naturals,
        test_dealer_blackjack_beats_20,
        test_hit_and_bust,
        test_double_down,
        test_double_blocked_without_funds,
        test_split,
        test_split_aces_get_one_card,
        test_split_cap,
        test_dealer_stands_on_soft_17,
        test_dealer_busts,
        test_bet_limits,
        test_game_over_at_zero,
        test_random_soak,
    ]:
        test()
    print("\nAll engine tests passed.")
