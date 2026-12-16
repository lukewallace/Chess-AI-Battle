#!/usr/bin/env python3
"""PGN viewer: open a game saved by main.py and watch it move by move.

    python Game_Viewer_2.py                 # opens a file dialog
    python Game_Viewer_2.py games/x.pgn     # opens that file directly

Controls: Open PGN button, |< < Play > >| buttons, speed slider, Flip.
Keyboard: Left/Right = step, Space = play/pause, Home/End = start/end, F = flip, O = open.
Click any move in the list to jump to it.

Needs only: pip install python-chess   (tkinter ships with Python)
"""
from __future__ import annotations

import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox

import chess
import chess.pgn

SQ = 72          # square size in pixels
MARGIN = 24      # space for coordinates
LIGHT, DARK = "#f0d9b5", "#b58863"
HL_LIGHT, HL_DARK = "#f7ec74", "#dac331"
GLYPH = {
    chess.PAWN: "\u265f", chess.KNIGHT: "\u265e", chess.BISHOP: "\u265d",
    chess.ROOK: "\u265c", chess.QUEEN: "\u265b", chess.KING: "\u265a",
}
PIECE_FONT = ("Segoe UI Symbol", int(SQ * 0.68))


class Viewer:
    def __init__(self, root: tk.Tk):
        self.root = root
        root.title("Chess Clash of AI - Game Viewer")

        self.positions = [chess.Board()]
        self.moves: list[chess.Move] = []
        self.sans: list[str] = []
        self.headers: dict[str, str] = {}
        self.idx = 0
        self.playing = False
        self.flipped = False
        self._after = None

        # ---------- layout ----------
        left = tk.Frame(root)
        left.grid(row=0, column=0, padx=10, pady=10)
        right = tk.Frame(root)
        right.grid(row=0, column=1, sticky="ns", padx=(0, 10), pady=10)

        self.canvas = tk.Canvas(left, width=8 * SQ + MARGIN, height=8 * SQ + MARGIN,
                                highlightthickness=0)
        self.canvas.pack()
        self.status = tk.Label(left, text="", font=("Segoe UI", 11))
        self.status.pack(pady=(6, 0))

        self.title = tk.Label(right, text="No game loaded", font=("Segoe UI", 11, "bold"),
                              justify="left", anchor="w")
        self.title.pack(fill="x")
        self.info = tk.Label(right, text="", justify="left", anchor="w", fg="#444")
        self.info.pack(fill="x", pady=(0, 6))

        box = tk.Frame(right)
        box.pack(fill="both", expand=True)
        self.text = tk.Text(box, width=26, height=22, state="disabled", font=("Consolas", 11),
                            cursor="arrow")
        sb = tk.Scrollbar(box, command=self.text.yview)
        self.text.config(yscrollcommand=sb.set)
        self.text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.text.tag_config("cur", background=HL_LIGHT)

        controls = tk.Frame(root)
        controls.grid(row=1, column=0, columnspan=2, pady=(0, 10))
        tk.Button(controls, text="Open PGN...", command=self.open_file).pack(side="left", padx=(0, 14))
        for label, cmd in (("|<", self.first), ("<", self.prev)):
            tk.Button(controls, text=label, width=4, command=cmd).pack(side="left", padx=2)
        self.play_btn = tk.Button(controls, text="Play", width=8, command=self.toggle_play)
        self.play_btn.pack(side="left", padx=2)
        for label, cmd in ((">", self.next), (">|", self.last)):
            tk.Button(controls, text=label, width=4, command=cmd).pack(side="left", padx=2)
        tk.Button(controls, text="Flip", command=self.flip).pack(side="left", padx=(14, 0))
        tk.Label(controls, text="  Speed:").pack(side="left")
        self.delay = tk.Scale(controls, from_=0.2, to=3.0, resolution=0.1, orient="horizontal",
                              length=110, showvalue=False)
        self.delay.set(1.0)
        self.delay.pack(side="left")
        tk.Label(controls, text="fast <-> slow", fg="#666").pack(side="left")

        for key, fn in (("<Left>", self.prev), ("<Right>", self.next), ("<Home>", self.first),
                        ("<End>", self.last), ("<space>", self.toggle_play),
                        ("f", self.flip), ("o", self.open_file)):
            root.bind(key, lambda _e, f=fn: f())

        self.draw()

    # ---------- loading ----------
    def open_file(self):
        folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games")
        path = filedialog.askopenfilename(
            title="Open game", initialdir=folder if os.path.isdir(folder) else None,
            filetypes=[("PGN files", "*.pgn"), ("All files", "*.*")])
        if path:
            self.load(path)

    def load(self, path: str):
        try:
            with open(path, encoding="utf-8") as f:
                game = chess.pgn.read_game(f)
        except Exception as exc:
            messagebox.showerror("Could not read file", str(exc))
            return
        if game is None:
            messagebox.showerror("Empty file", "No game found in this file.")
            return

        self.pause()
        board = game.board()
        self.positions, self.moves, self.sans = [board.copy()], [], []
        for move in game.mainline_moves():
            self.sans.append(board.san(move))
            board.push(move)
            self.moves.append(move)
            self.positions.append(board.copy())
        self.headers = dict(game.headers)
        self.idx = 0
        self.root.title(f"Game Viewer - {os.path.basename(path)}")

        h = self.headers
        self.title.config(text=f"WHITE pieces (light):\n  {h.get('White', '?')}\n\n"
                               f"BLACK pieces (dark):\n  {h.get('Black', '?')}")
        self.info.config(text=f"Result: {h.get('Result', '*')}\n{h.get('Termination', '')}\n"
                              f"{h.get('Date', '')}")
        self.build_move_list()
        self.draw()

    def build_move_list(self):
        t = self.text
        t.config(state="normal")
        t.delete("1.0", "end")
        for i, san in enumerate(self.sans):
            if i % 2 == 0:
                t.insert("end", f"{i // 2 + 1:>3}. ")
            tag = f"p{i + 1}"
            t.insert("end", f"{san:<8}", tag)
            t.tag_bind(tag, "<Button-1>", lambda _e, k=i + 1: self.goto(k))
            t.tag_bind(tag, "<Enter>", lambda _e: t.config(cursor="hand2"))
            t.tag_bind(tag, "<Leave>", lambda _e: t.config(cursor="arrow"))
            if i % 2 == 1:
                t.insert("end", "\n")
        t.config(state="disabled")

    # ---------- navigation ----------
    def goto(self, k: int):
        self.idx = max(0, min(k, len(self.moves)))
        self.draw()

    def first(self):
        self.pause()
        self.goto(0)

    def last(self):
        self.pause()
        self.goto(len(self.moves))

    def prev(self):
        self.pause()
        self.goto(self.idx - 1)

    def next(self):
        self.pause()
        self.goto(self.idx + 1)

    def flip(self):
        self.flipped = not self.flipped
        self.draw()

    def toggle_play(self):
        if self.playing:
            self.pause()
        elif self.moves:
            if self.idx >= len(self.moves):
                self.idx = 0
            self.playing = True
            self.play_btn.config(text="Pause")
            self._tick()

    def pause(self):
        self.playing = False
        self.play_btn.config(text="Play")
        if self._after:
            self.root.after_cancel(self._after)
            self._after = None

    def _tick(self):
        if not self.playing:
            return
        if self.idx >= len(self.moves):
            self.pause()
            return
        self.goto(self.idx + 1)
        self._after = self.root.after(int(self.delay.get() * 1000), self._tick)

    # ---------- drawing ----------
    def draw(self):
        c = self.canvas
        c.delete("all")
        board = self.positions[self.idx]
        last = self.moves[self.idx - 1] if self.idx > 0 else None
        flipped = self.flipped

        for sq in chess.SQUARES:
            f, r = chess.square_file(sq), chess.square_rank(sq)
            col = 7 - f if flipped else f
            row = r if flipped else 7 - r
            x, y = MARGIN + col * SQ, row * SQ
            light = (f + r) % 2 == 1
            hl = last is not None and sq in (last.from_square, last.to_square)
            colour = (HL_LIGHT if light else HL_DARK) if hl else (LIGHT if light else DARK)
            c.create_rectangle(x, y, x + SQ, y + SQ, fill=colour, outline="")

            piece = board.piece_at(sq)
            if piece:
                cx, cy, g = x + SQ / 2, y + SQ / 2, GLYPH[piece.piece_type]
                if piece.color == chess.WHITE:
                    for dx, dy in ((-2, 0), (2, 0), (0, -2), (0, 2), (-1, -1), (1, 1), (-1, 1), (1, -1)):
                        c.create_text(cx + dx, cy + dy, text=g, font=PIECE_FONT, fill="#222")
                    c.create_text(cx, cy, text=g, font=PIECE_FONT, fill="#ffffff")
                else:
                    c.create_text(cx, cy, text=g, font=PIECE_FONT, fill="#1a1a1a")

        if board.is_check():  # red frame on the king in check
            k = board.king(board.turn)
            f, r = chess.square_file(k), chess.square_rank(k)
            col = 7 - f if flipped else f
            row = r if flipped else 7 - r
            x, y = MARGIN + col * SQ, row * SQ
            c.create_rectangle(x + 2, y + 2, x + SQ - 2, y + SQ - 2, outline="#d62828", width=4)

        for i in range(8):  # coordinates
            f = 7 - i if flipped else i
            r = i if flipped else 7 - i
            c.create_text(MARGIN + i * SQ + SQ / 2, 8 * SQ + MARGIN / 2, text=chr(97 + f), fill="#444")
            c.create_text(MARGIN / 2, i * SQ + SQ / 2, text=str(r + 1), fill="#444")

        self.update_status(board)

    def update_status(self, board: chess.Board):
        n = len(self.moves)
        if n == 0:
            self.status.config(text="Open a PGN file to start")
        elif self.idx == 0:
            self.status.config(text=f"Start position  (0/{n})")
        else:
            side = "White" if (self.idx % 2 == 1) else "Black"
            num = (self.idx + 1) // 2
            txt = f"Move {num}: {side} played {self.sans[self.idx - 1]}   ({self.idx}/{n})"
            if self.idx == n:
                txt += f"   -   Result {self.headers.get('Result', '*')}"
            self.status.config(text=txt)

        t = self.text
        t.tag_remove("cur", "1.0", "end")
        if self.idx > 0:
            rng = t.tag_ranges(f"p{self.idx}")
            if rng:
                t.tag_add("cur", rng[0], rng[1])
                t.see(rng[0])


def main():
    root = tk.Tk()
    viewer = Viewer(root)
    if len(sys.argv) > 1:
        viewer.load(sys.argv[1])
    else:
        root.after(300, viewer.open_file)
    root.mainloop()


if __name__ == "__main__":
    main()