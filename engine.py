"""Blackjack rules engine.

Pure game logic — no UI imports live in here, so the rules can be unit tested
or driven from any front end.

House rules implemented:
  * 6 deck shoe, reshuffled when it drops below 25% penetration
  * Blackjack pays 3:2
  * Dealer stands on all 17s (soft 17 included)
  * Double allowed on any first two cards, including after a split
  * Split up to 4 hands on any equal value pair; split aces get one card each
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

RANKS = ("A", "2", "3", "4", "5", "6", "7", "8", "9", "10", "J", "Q", "K")
SUITS = ("spades", "hearts", "diamonds", "clubs")
SUIT_SYMBOL = {"spades": "♠", "hearts": "♥", "diamonds": "♦", "clubs": "♣"}
RED_SUITS = {"hearts", "diamonds"}

# Game states
BETTING = "betting"
PLAYER_TURN = "player_turn"
DEALER_TURN = "dealer_turn"
ROUND_OVER = "round_over"
GAME_OVER = "game_over"

# Hand outcomes
WIN = "win"
LOSS = "loss"
PUSH = "push"
NATURAL = "natural"


@dataclass(eq=False)
class Card:
    """A single playing card. eq=False keeps every dealt card a distinct object."""

    rank: str
    suit: str

    @property
    def value(self) -> int:
        if self.rank == "A":
            return 11
        if self.rank in ("10", "J", "Q", "K"):
            return 10
        return int(self.rank)

    @property
    def is_ace(self) -> bool:
        return self.rank == "A"

    @property
    def is_red(self) -> bool:
        return self.suit in RED_SUITS

    @property
    def symbol(self) -> str:
        return SUIT_SYMBOL[self.suit]

    def __str__(self) -> str:
        return f"{self.rank}{self.symbol}"


class Shoe:
    """A multi-deck shoe that reshuffles itself when it runs low."""

    def __init__(self, num_decks: int = 6, rng: random.Random | None = None):
        self.num_decks = num_decks
        self.rng = rng or random.Random()
        self._cards: list[Card] = []
        self.shuffle()

    def shuffle(self) -> None:
        self._cards = [
            Card(rank, suit)
            for _ in range(self.num_decks)
            for suit in SUITS
            for rank in RANKS
        ]
        self.rng.shuffle(self._cards)

    @property
    def cards_left(self) -> int:
        return len(self._cards)

    @property
    def needs_shuffle(self) -> bool:
        return self.cards_left < self.num_decks * 52 * 0.25

    def draw(self) -> Card:
        if not self._cards:
            self.shuffle()
        return self._cards.pop()


@dataclass
class Hand:
    """One betting spot. A split turns one hand into two."""

    bet: float = 0.0
    from_split: bool = False
    cards: list[Card] = field(default_factory=list)
    doubled: bool = False
    stood: bool = False
    locked: bool = False  # split aces: one card only, no further action
    outcome: str | None = None
    payout: float = 0.0

    def add(self, card: Card) -> None:
        self.cards.append(card)

    @property
    def total(self) -> int:
        """Best total <= 21, counting aces as 11 where it helps."""
        total = sum(card.value for card in self.cards)
        aces = sum(1 for card in self.cards if card.is_ace)
        while total > 21 and aces:
            total -= 10
            aces -= 1
        return total

    @property
    def is_soft(self) -> bool:
        """True when an ace is still being counted as 11."""
        hard = sum(1 if card.is_ace else card.value for card in self.cards)
        return any(card.is_ace for card in self.cards) and hard + 10 <= 21

    @property
    def is_bust(self) -> bool:
        return self.total > 21

    @property
    def is_blackjack(self) -> bool:
        """A natural only — 21 on two cards that were not split into place."""
        return len(self.cards) == 2 and self.total == 21 and not self.from_split

    @property
    def is_pair(self) -> bool:
        return len(self.cards) == 2 and self.cards[0].value == self.cards[1].value

    @property
    def is_done(self) -> bool:
        return self.stood or self.is_bust or self.total >= 21


class Game:
    """Drives a heads-up game against the dealer."""

    MIN_BET = 5
    MAX_HANDS = 4
    STARTING_BANKROLL = 500

    def __init__(self, bankroll: float = STARTING_BANKROLL, num_decks: int = 6, seed=None):
        self.shoe = Shoe(num_decks, random.Random(seed))
        self.bankroll = float(bankroll)
        self.bet = float(min(25, bankroll))
        self.state = BETTING
        self.hands: list[Hand] = []
        self.dealer = Hand()
        self.active = 0
        self.hole_hidden = True
        self.message = "Place your bet."
        self.last_net = 0.0
        self.rounds_played = 0
        self.peak_bankroll = float(bankroll)

    # ------------------------------------------------------------------ bets

    @property
    def min_bet(self) -> float:
        """Below the table minimum you may still shove in whatever is left."""
        return min(self.MIN_BET, self.bankroll)

    def adjust_bet(self, delta: float) -> None:
        self.set_bet(self.bet + delta)

    def set_bet(self, amount: float) -> None:
        if self.state != BETTING:
            return
        self.bet = max(self.min_bet, min(float(amount), self.bankroll))

    def bet_all(self) -> None:
        self.set_bet(self.bankroll)

    # ----------------------------------------------------------------- round

    def deal(self) -> None:
        if self.state != BETTING or self.bankroll <= 0:
            return
        self.bet = max(self.min_bet, min(self.bet, self.bankroll))
        if self.shoe.needs_shuffle:
            self.shoe.shuffle()

        self.bankroll -= self.bet
        self.hands = [Hand(bet=self.bet)]
        self.dealer = Hand()
        self.active = 0
        self.hole_hidden = True
        self.last_net = 0.0
        self.rounds_played += 1

        for _ in range(2):
            self.hands[0].add(self.shoe.draw())
            self.dealer.add(self.shoe.draw())

        self.state = PLAYER_TURN
        if self.hands[0].is_blackjack or self.dealer.is_blackjack:
            self._settle()
        else:
            self.message = "Hit, stand, double or split."

    def next_round(self) -> None:
        if self.state != ROUND_OVER:
            return
        if self.bankroll <= 0:
            self.state = GAME_OVER
            self.message = "You are out of chips."
            return
        self.hands = []
        self.dealer = Hand()
        self.active = 0
        self.hole_hidden = True
        self.state = BETTING
        self.bet = max(self.min_bet, min(self.bet, self.bankroll))
        self.message = "Place your bet."

    # --------------------------------------------------------------- actions

    @property
    def current_hand(self) -> Hand | None:
        if self.state == PLAYER_TURN and self.active < len(self.hands):
            return self.hands[self.active]
        return None

    def can_hit(self) -> bool:
        hand = self.current_hand
        return hand is not None and not hand.locked

    def can_stand(self) -> bool:
        return self.current_hand is not None

    def can_double(self) -> bool:
        hand = self.current_hand
        return (
            hand is not None
            and not hand.locked
            and len(hand.cards) == 2
            and self.bankroll >= hand.bet
        )

    def can_split(self) -> bool:
        hand = self.current_hand
        return (
            hand is not None
            and not hand.locked
            and hand.is_pair
            and len(self.hands) < self.MAX_HANDS
            and self.bankroll >= hand.bet
        )

    def hit(self) -> None:
        if not self.can_hit():
            return
        self.current_hand.add(self.shoe.draw())
        self._advance()

    def stand(self) -> None:
        if not self.can_stand():
            return
        self.current_hand.stood = True
        self.active += 1
        self._advance()

    def double_down(self) -> None:
        if not self.can_double():
            return
        hand = self.current_hand
        self.bankroll -= hand.bet
        hand.bet *= 2
        hand.doubled = True
        hand.add(self.shoe.draw())
        hand.stood = True
        self.active += 1
        self._advance()

    def split(self) -> None:
        if not self.can_split():
            return
        hand = self.current_hand
        splitting_aces = hand.cards[0].is_ace

        new_hand = Hand(bet=hand.bet, from_split=True)
        new_hand.add(hand.cards.pop())
        hand.from_split = True
        self.bankroll -= hand.bet
        self.hands.insert(self.active + 1, new_hand)

        hand.add(self.shoe.draw())
        if splitting_aces:
            hand.locked = True
            new_hand.locked = True
        self._advance()

    def _advance(self) -> None:
        """Settle finished hands, deal into fresh split hands, find who acts next."""
        while self.active < len(self.hands):
            hand = self.hands[self.active]
            if len(hand.cards) == 1:  # a hand created by a split
                hand.add(self.shoe.draw())
            if hand.locked or hand.is_done:
                hand.stood = True
                self.active += 1
                continue
            self.message = (
                f"Hand {self.active + 1}: hit, stand, double or split."
                if len(self.hands) > 1
                else "Hit, stand, double or split."
            )
            return

        if all(hand.is_bust for hand in self.hands):
            self._settle()
        else:
            self.state = DEALER_TURN
            self.hole_hidden = False
            self.message = "Dealer plays."

    # ---------------------------------------------------------------- dealer

    @property
    def dealer_should_hit(self) -> bool:
        return self.dealer.total < 17

    def dealer_step(self) -> bool:
        """Play one dealer card. Returns True if the dealer drew, False when done."""
        if self.state != DEALER_TURN:
            return False
        if self.dealer_should_hit:
            self.dealer.add(self.shoe.draw())
            return True
        self._settle()
        return False

    # ------------------------------------------------------------ settlement

    def _settle(self) -> None:
        self.hole_hidden = False
        dealer_bj = self.dealer.is_blackjack
        dealer_bust = self.dealer.is_bust
        dealer_total = self.dealer.total
        net = 0.0

        for hand in self.hands:
            if hand.is_bust:
                hand.outcome, hand.payout = LOSS, 0.0
            elif hand.is_blackjack and not dealer_bj:
                hand.outcome, hand.payout = NATURAL, hand.bet + hand.bet * 1.5
            elif hand.is_blackjack and dealer_bj:
                hand.outcome, hand.payout = PUSH, hand.bet
            elif dealer_bj:
                hand.outcome, hand.payout = LOSS, 0.0
            elif dealer_bust or hand.total > dealer_total:
                hand.outcome, hand.payout = WIN, hand.bet * 2
            elif hand.total < dealer_total:
                hand.outcome, hand.payout = LOSS, 0.0
            else:
                hand.outcome, hand.payout = PUSH, hand.bet
            self.bankroll += hand.payout
            net += hand.payout - hand.bet

        self.last_net = net
        self.peak_bankroll = max(self.peak_bankroll, self.bankroll)
        self.message = self._result_message(net, dealer_bj, dealer_bust)
        self.state = GAME_OVER if self.bankroll <= 0 else ROUND_OVER

    def _result_message(self, net: float, dealer_bj: bool, dealer_bust: bool) -> str:
        if self.bankroll <= 0:
            return "You are out of chips."
        if len(self.hands) == 1:
            hand = self.hands[0]
            if hand.outcome == NATURAL:
                return f"Blackjack! Paid 3:2 — you win {money(net)}."
            if hand.is_bust:
                return f"Bust with {hand.total}. You lose {money(-net)}."
            if dealer_bj:
                return "Dealer has blackjack. You lose."
            if hand.outcome == PUSH:
                return f"Push on {hand.total}. Bet returned."
            if dealer_bust:
                return f"Dealer busts with {self.dealer.total}. You win {money(net)}."
            if hand.outcome == WIN:
                return f"You win {money(net)} with {hand.total} against {self.dealer.total}."
            return f"Dealer wins {self.dealer.total} to {hand.total}. You lose {money(-net)}."
        if net > 0:
            return f"Split hands settled — you are up {money(net)}."
        if net < 0:
            return f"Split hands settled — you are down {money(-net)}."
        return "Split hands settled — you break even."

    # ----------------------------------------------------------------- misc

    def restart(self) -> None:
        self.__init__(self.STARTING_BANKROLL, self.shoe.num_decks)


def money(amount: float) -> str:
    """$25 rather than $25.00, but keep the cents on a 3:2 payout."""
    if abs(amount - round(amount)) < 0.005:
        return f"${round(amount):,}"
    return f"${amount:,.2f}"
