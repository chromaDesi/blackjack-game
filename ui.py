"""Tkinter table for the blackjack game.

All rules live in engine.py; this module only draws the table and turns clicks
and key presses into engine calls.
"""

from __future__ import annotations

import sys
import time
import tkinter as tk

from engine import (
    BETTING,
    DEALER_TURN,
    GAME_OVER,
    NATURAL,
    PLAYER_TURN,
    PUSH,
    ROUND_OVER,
    WIN,
    Game,
    money,
)

W, H = 1040, 640

FELT = "#0e5c3b"
FELT_EDGE = "#083f28"
SHADOW = "#093b26"
RAIL = "#5a2f1c"
CREAM = "#f4ecdc"
GOLD = "#e9c45a"
DIM = "#9dc2ae"
GREEN_TEXT = "#8ef0a8"
RED_TEXT = "#ff8a7a"

CARD_FACE = "#fbf8f1"
CARD_EDGE = "#c9c2b2"
CARD_BACK = "#a4262c"
CARD_BACK_INK = "#7d1a20"
BLACK_INK = "#1d1d1f"
RED_INK = "#c0202a"

BTN_BG = "#1d4f38"
BTN_FG = CREAM
BTN_ACTIVE = "#2c6b4c"
BTN_OFF = "#123526"
BTN_OFF_FG = "#5f8874"
PRIMARY_BG = "#d8a838"
PRIMARY_FG = "#2a1d05"
PRIMARY_ACTIVE = "#eec052"

SHOE_X, SHOE_Y = 946, 26
DEALER_Y = 62
PLAYER_Y = 348
DEAL_STAGGER = 0.16
GLIDE = 0.28

# The table is drawn in the fixed W x H design space above and scaled to the
# display at the very end of each frame, so the layout code stays simple.
BASE_WINDOW = (W + 20, H + 78)


def _enable_dpi_awareness():
    """Render at real pixels on a scaled Windows display instead of being
    bitmap-stretched (and blurred) by the OS. Must run before Tk() exists."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


class BlackjackApp:
    def __init__(self, bankroll: float = Game.STARTING_BANKROLL):
        self.game = Game(bankroll)
        self.hand_slots: list[tuple] = []

        _enable_dpi_awareness()
        self.root = tk.Tk()
        self.root.title("Blackjack")
        self.root.configure(bg=RAIL)
        self.root.resizable(False, False)
        self.root.protocol("WM_DELETE_WINDOW", self._quit)

        self.k = self._display_scale()
        # Fonts are sized in points, so this keeps type in step with geometry.
        self.root.tk.call("tk", "scaling", 96.0 * self.k / 72.0)

        self.canvas = tk.Canvas(
            self.root,
            width=W * self.k,
            height=H * self.k,
            bg=FELT,
            highlightthickness=0,
        )
        self.canvas.pack(padx=10, pady=(10, 0))

        self._build_controls()
        self._bind_keys()

        # card -> animated position, so freshly dealt cards glide out of the shoe
        self._pos: dict[int, list[float]] = {}
        self._start_at: dict[int, float] = {}
        self._next_deal = 0.0
        self._dirty = True

        self._sync_buttons()
        self._tick()

    def _display_scale(self) -> float:
        """Match the monitor's DPI, but never grow past what the screen fits."""
        dpi = self.root.winfo_fpixels("1i") / 96.0
        fit_w = (self.root.winfo_screenwidth() - 40) / BASE_WINDOW[0]
        fit_h = (self.root.winfo_screenheight() - 120) / BASE_WINDOW[1]
        return max(0.6, min(dpi, fit_w, fit_h))

    def lw(self, width: float) -> int:
        """Outline widths are not touched by canvas scaling, so scale them here."""
        return max(1, round(width * self.k))

    # -------------------------------------------------------------- chrome

    def _button(self, parent, text, command, width=8, primary=False):
        btn = tk.Button(
            parent,
            text=text,
            command=command,
            width=width,
            font=("Segoe UI", 10, "bold"),
            bg=PRIMARY_BG if primary else BTN_BG,
            fg=PRIMARY_FG if primary else BTN_FG,
            activebackground=PRIMARY_ACTIVE if primary else BTN_ACTIVE,
            activeforeground=PRIMARY_FG if primary else BTN_FG,
            disabledforeground=BTN_OFF_FG,
            relief="flat",
            bd=0,
            padx=6,
            pady=8,
            cursor="hand2",
        )
        btn.pack(side="left", padx=3)
        btn.is_primary = primary
        return btn

    def _build_controls(self):
        bar = tk.Frame(self.root, bg=RAIL)
        bar.pack(fill="x", padx=10, pady=10)

        left = tk.Frame(bar, bg=RAIL)
        left.pack(side="left")
        tk.Label(
            left, text="BET", font=("Segoe UI", 10, "bold"), bg=RAIL, fg=GOLD
        ).pack(side="left", padx=(2, 8))
        self.bet_buttons = [
            self._button(left, "-$25", lambda: self._bet(-25), width=5),
            self._button(left, "-$5", lambda: self._bet(-5), width=5),
            self._button(left, "+$5", lambda: self._bet(5), width=5),
            self._button(left, "+$25", lambda: self._bet(25), width=5),
            self._button(left, "+$100", lambda: self._bet(100), width=5),
            self._button(left, "MAX", self._bet_max, width=5),
        ]

        right = tk.Frame(bar, bg=RAIL)
        right.pack(side="right")
        self.btn_hit = self._button(right, "HIT (H)", self._hit)
        self.btn_stand = self._button(right, "STAND (S)", self._stand)
        self.btn_double = self._button(right, "DOUBLE (D)", self._double)
        self.btn_split = self._button(right, "SPLIT (P)", self._split)
        self.btn_primary = self._button(
            right, "DEAL", self._primary_action, width=12, primary=True
        )

    def _bind_keys(self):
        self.root.bind("<KeyPress-h>", lambda e: self._hit())
        self.root.bind("<KeyPress-s>", lambda e: self._stand())
        self.root.bind("<KeyPress-d>", lambda e: self._double())
        self.root.bind("<KeyPress-p>", lambda e: self._split())
        self.root.bind("<space>", lambda e: self._primary_action())
        self.root.bind("<Return>", lambda e: self._primary_action())
        self.root.bind("<Up>", lambda e: self._bet(25))
        self.root.bind("<Down>", lambda e: self._bet(-25))
        self.root.bind("<Escape>", lambda e: self._quit())

    def _quit(self):
        self.root.destroy()

    def run(self):
        self.root.mainloop()

    # ------------------------------------------------------------- actions

    def _bet(self, delta):
        if self.game.state == BETTING:
            self.game.adjust_bet(delta)
            self._changed()

    def _bet_max(self):
        if self.game.state == BETTING:
            self.game.bet_all()
            self._changed()

    def _primary_action(self):
        state = self.game.state
        if state == BETTING:
            self.game.deal()
        elif state == ROUND_OVER:
            self.game.next_round()
        elif state == GAME_OVER:
            self.game.restart()
            self._pos.clear()
            self._start_at.clear()
        self._changed()

    def _hit(self):
        self.game.hit()
        self._changed()

    def _stand(self):
        self.game.stand()
        self._changed()

    def _double(self):
        self.game.double_down()
        self._changed()

    def _split(self):
        self.game.split()
        self._changed()

    def _changed(self):
        self._dirty = True
        self._sync_buttons()
        if self.game.state == DEALER_TURN:
            self.root.after(650, self._dealer_tick)

    def _dealer_tick(self):
        if self.game.state != DEALER_TURN:
            return
        drew = self.game.dealer_step()
        self._dirty = True
        self._sync_buttons()
        if drew:
            self.root.after(650, self._dealer_tick)

    def _sync_buttons(self):
        game = self.game
        for btn in self.bet_buttons:
            self._enable(btn, game.state == BETTING)
        self._enable(self.btn_hit, game.can_hit())
        self._enable(self.btn_stand, game.can_stand())
        self._enable(self.btn_double, game.can_double())
        self._enable(self.btn_split, game.can_split())

        labels = {BETTING: "DEAL", ROUND_OVER: "NEXT ROUND", GAME_OVER: "NEW GAME"}
        self.btn_primary.config(text=labels.get(game.state, "DEAL"))
        self._enable(self.btn_primary, game.state in labels)

    def _enable(self, btn, on):
        btn.config(
            state="normal" if on else "disabled",
            bg=(PRIMARY_BG if btn.is_primary else BTN_BG) if on else BTN_OFF,
            fg=(PRIMARY_FG if btn.is_primary else BTN_FG) if on else BTN_OFF_FG,
        )

    # -------------------------------------------------------------- layout

    def card_size(self):
        return (86, 124) if len(self.game.hands) <= 2 else (64, 92)

    def _fan(self, cards, center_x, top_y, cw, ch, max_width, hidden_index=None):
        """Place a row of cards centred on center_x, tightening up if it overflows."""
        if not cards:
            return []
        spacing = cw + 10
        if len(cards) > 1 and (len(cards) - 1) * spacing + cw > max_width:
            spacing = (max_width - cw) / (len(cards) - 1)
        total = (len(cards) - 1) * spacing + cw
        x = center_x - total / 2
        return [
            {
                "card": card,
                "x": x + i * spacing,
                "y": top_y,
                "w": cw,
                "h": ch,
                "face_up": i != hidden_index,
            }
            for i, card in enumerate(cards)
        ]

    def _layout(self):
        game = self.game
        cw, ch = self.card_size()

        hidden = 1 if game.hole_hidden and len(game.dealer.cards) > 1 else None
        specs = self._fan(
            game.dealer.cards, W / 2, DEALER_Y, cw, ch, 440, hidden_index=hidden
        )

        self.hand_slots = []
        if game.hands:
            slot_w = min(320, (W - 60) / len(game.hands))
            group_left = W / 2 - slot_w * len(game.hands) / 2
            for i, hand in enumerate(game.hands):
                cx = group_left + slot_w * (i + 0.5)
                self.hand_slots.append((hand, cx, slot_w))
                specs += self._fan(hand.cards, cx, PLAYER_Y, cw, ch, slot_w - 20)
        return specs

    # ------------------------------------------------------------ the loop

    def _tick(self):
        now = time.monotonic()
        specs = self._layout()
        live = set()
        moving = False

        for spec in specs:
            key = id(spec["card"])
            live.add(key)
            if key not in self._pos:
                start = max(now, self._next_deal)
                self._next_deal = start + DEAL_STAGGER
                self._pos[key] = [float(SHOE_X), float(SHOE_Y)]
                self._start_at[key] = start
            if now < self._start_at[key]:
                spec["visible"] = False
                moving = True
                continue
            pos = self._pos[key]
            dx, dy = spec["x"] - pos[0], spec["y"] - pos[1]
            if abs(dx) + abs(dy) > 1:
                pos[0] += dx * GLIDE
                pos[1] += dy * GLIDE
                moving = True
            else:
                pos[0], pos[1] = spec["x"], spec["y"]
            spec["x"], spec["y"] = pos[0], pos[1]
            spec["visible"] = True

        for key in list(self._pos):
            if key not in live:
                del self._pos[key]
                del self._start_at[key]

        if moving or self._dirty:
            self._render(specs)
            self._dirty = moving
        self.root.after(16, self._tick)

    # ------------------------------------------------------------ painting

    def _render(self, specs):
        self.canvas.delete("all")
        self._draw_table()
        if self.game.state == BETTING:
            self._draw_bet_spot()
        for spec in specs:
            if spec.get("visible"):
                self._draw_card(spec)
        self._draw_dealer_label()
        self._draw_hand_labels()
        self._draw_message()
        self._draw_status()
        if self.game.state == GAME_OVER:
            self._draw_game_over()
        if self.k != 1.0:
            self.canvas.scale("all", 0, 0, self.k, self.k)

    def _round_rect(self, x1, y1, x2, y2, r, **kw):
        pts = [
            x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r,
            x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2,
            x1, y2, x1, y2 - r, x1, y1 + r, x1, y1,
        ]
        return self.canvas.create_polygon(pts, smooth=True, **kw)

    def _draw_table(self):
        self.canvas.create_rectangle(0, 0, W, H, fill=FELT, outline="")
        self._round_rect(10, 10, W - 10, H - 10, 26, fill="", outline=FELT_EDGE, width=self.lw(3))
        self.canvas.create_text(
            W / 2, 236,
            text="BLACKJACK PAYS 3 TO 2       DEALER MUST STAND ON 17",
            fill="#4d9c74", font=("Segoe UI", 12, "bold"),
        )
        for i in range(3):
            self._round_rect(
                SHOE_X - i * 3, SHOE_Y - i * 3,
                SHOE_X + 62 - i * 3, SHOE_Y + 84 - i * 3,
                8, fill=CARD_BACK if i == 2 else CARD_BACK_INK, outline=FELT_EDGE,
            )

    def _draw_card(self, spec):
        x, y, w, h = spec["x"], spec["y"], spec["w"], spec["h"]
        card = spec["card"]
        self._round_rect(x + 3, y + 4, x + w + 3, y + h + 4, 9, fill=SHADOW, outline="")

        if spec["face_up"]:
            self._round_rect(x, y, x + w, y + h, 9, fill=CARD_FACE, outline=CARD_EDGE)
            ink = RED_INK if card.is_red else BLACK_INK
            corner = max(10, int(w * 0.17))
            pip = max(20, int(w * 0.40))
            label = f"{card.rank}\n{card.symbol}"
            self.canvas.create_text(
                x + w * 0.20, y + h * 0.19, text=label, fill=ink,
                font=("Segoe UI", corner, "bold"), justify="center",
            )
            self.canvas.create_text(
                x + w * 0.80, y + h * 0.81, text=label, fill=ink,
                font=("Segoe UI", corner, "bold"), justify="center",
            )
            self.canvas.create_text(
                x + w / 2, y + h / 2, text=card.symbol, fill=ink,
                font=("Segoe UI", pip, "bold"),
            )
        else:
            self._round_rect(x, y, x + w, y + h, 9, fill=CARD_BACK, outline=CARD_EDGE)
            self._round_rect(
                x + 7, y + 7, x + w - 7, y + h - 7, 6,
                fill="", outline=CARD_BACK_INK, width=self.lw(2),
            )
            # 45 degree lattice, clipped to the inner border
            left, right, top = x + 8, x + w - 8, y + 8
            span = h - 16
            step = 12
            for k in range(-int(span / step), int((right - left) / step) + 1):
                x0 = left + k * step
                t0 = max(0.0, left - x0)
                t1 = min(float(span), right - x0)
                if t1 > t0:
                    self.canvas.create_line(
                        x0 + t0, top + t0, x0 + t1, top + t1, fill=CARD_BACK_INK
                    )

    def _draw_bet_spot(self):
        """The empty circle and chip you see while choosing a stake."""
        cx, cy = W / 2, PLAYER_Y + 62
        self.canvas.create_oval(
            cx - 104, cy - 44, cx + 104, cy + 44,
            outline="#2f8a5f", width=self.lw(2), dash=(6, 6),
        )
        bet = self.game.bet
        face = "#8b2231"
        if bet >= 500:
            face = "#4a2a6b"
        elif bet >= 100:
            face = "#1f1f22"
        elif bet >= 25:
            face = "#1c6b3a"
        self.canvas.create_oval(
            cx - 46, cy - 46, cx + 46, cy + 46, fill=SHADOW, outline=""
        )
        self.canvas.create_oval(
            cx - 48, cy - 48, cx + 48, cy + 48, fill=face, outline=CREAM,
            width=self.lw(2),
        )
        self.canvas.create_oval(
            cx - 36, cy - 36, cx + 36, cy + 36, outline=CREAM,
            width=self.lw(1), dash=(4, 5),
        )
        self.canvas.create_text(
            cx, cy, text=money(bet), fill=CREAM, font=("Segoe UI", 14, "bold")
        )

    def _draw_dealer_label(self):
        dealer = self.game.dealer
        if not dealer.cards:
            return
        if self.game.hole_hidden:
            text = f"DEALER   {dealer.cards[0].value}"
        elif dealer.is_blackjack:
            text = "DEALER   BLACKJACK"
        elif dealer.is_bust:
            text = f"DEALER   {dealer.total}   BUST"
        else:
            text = f"DEALER   {dealer.total}"
        self.canvas.create_text(
            W / 2, 34, text=text, fill=CREAM, font=("Segoe UI", 15, "bold")
        )

    def _draw_hand_labels(self):
        game = self.game
        _, ch = self.card_size()
        for i, (hand, cx, slot_w) in enumerate(self.hand_slots):
            active = game.state == PLAYER_TURN and i == game.active
            if active:
                self._round_rect(
                    cx - slot_w / 2 + 6, PLAYER_Y - 36,
                    cx + slot_w / 2 - 6, PLAYER_Y + ch + 12,
                    14, fill="", outline=GOLD, width=self.lw(2),
                )

            bits = [f"HAND {i + 1}" if len(game.hands) > 1 else "YOU"]
            if hand.cards:
                bits.append(
                    f"soft {hand.total}" if hand.is_soft and not hand.is_bust
                    else f"{hand.total}"
                )
            bits.append(money(hand.bet) + (" (doubled)" if hand.doubled else ""))
            self.canvas.create_text(
                cx, PLAYER_Y - 19, text="   ".join(bits),
                fill=GOLD if active else CREAM, font=("Segoe UI", 13, "bold"),
            )

            note, color = self._hand_result(hand)
            if note:
                self.canvas.create_text(
                    cx, PLAYER_Y + ch + 30, text=note, fill=color,
                    font=("Segoe UI", 13, "bold"),
                )

    def _hand_result(self, hand):
        if hand.outcome is None:
            return ("BUST", RED_TEXT) if hand.is_bust else ("", CREAM)
        if hand.outcome == NATURAL:
            return f"BLACKJACK  +{money(hand.payout - hand.bet)}", GOLD
        if hand.outcome == WIN:
            return f"WIN  +{money(hand.payout - hand.bet)}", GREEN_TEXT
        if hand.outcome == PUSH:
            return "PUSH", CREAM
        return f"{'BUST' if hand.is_bust else 'LOSE'}  -{money(hand.bet)}", RED_TEXT

    def _draw_message(self):
        self.canvas.create_text(
            W / 2, 282, text=self.game.message, fill=CREAM,
            font=("Segoe UI", 17, "bold"),
        )

    def _draw_status(self):
        game = self.game
        self._round_rect(24, H - 92, W - 24, H - 30, 16, fill=FELT_EDGE, outline="")
        self.canvas.create_text(
            56, H - 61, anchor="w", text="BALANCE", fill=DIM,
            font=("Segoe UI", 11, "bold"),
        )
        self.canvas.create_text(
            152, H - 61, anchor="w", text=money(game.bankroll), fill=GOLD,
            font=("Segoe UI", 20, "bold"),
        )
        wagered = sum(hand.bet for hand in game.hands)
        self.canvas.create_text(
            W / 2, H - 61,
            text=f"BET   {money(game.bet)}" if game.state == BETTING
            else f"IN PLAY   {money(wagered)}",
            fill=CREAM, font=("Segoe UI", 16, "bold"),
        )
        if game.last_net and game.state in (ROUND_OVER, GAME_OVER):
            net = game.last_net
            self.canvas.create_text(
                W - 56, H - 61, anchor="e",
                text=("+" if net > 0 else "-") + money(abs(net)),
                fill=GREEN_TEXT if net > 0 else RED_TEXT,
                font=("Segoe UI", 20, "bold"),
            )
        else:
            self.canvas.create_text(
                W - 56, H - 61, anchor="e",
                text=f"ROUND {max(1, game.rounds_played)}    SHOE {game.shoe.cards_left}",
                fill=DIM, font=("Segoe UI", 11, "bold"),
            )

    def _draw_game_over(self):
        self.canvas.create_rectangle(
            0, 0, W, H, fill="#04180f", stipple="gray50", outline=""
        )
        self._round_rect(
            W / 2 - 270, H / 2 - 110, W / 2 + 270, H / 2 + 110, 20,
            fill=FELT_EDGE, outline=GOLD, width=self.lw(2),
        )
        self.canvas.create_text(
            W / 2, H / 2 - 55, text="OUT OF CHIPS", fill=GOLD,
            font=("Segoe UI", 30, "bold"),
        )
        self.canvas.create_text(
            W / 2, H / 2 + 2,
            text=f"You lasted {self.game.rounds_played} rounds and peaked at "
                 f"{money(self.game.peak_bankroll)}.",
            fill=CREAM, font=("Segoe UI", 13),
        )
        self.canvas.create_text(
            W / 2, H / 2 + 62,
            text="Press NEW GAME for another buy-in, or close the window to quit.",
            fill=DIM, font=("Segoe UI", 11),
        )
