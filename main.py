
from __future__ import annotations

import argparse
import datetime as dt
import os
import random
import re
import sys

import chess
import chess.pgn

# The provider SDKs read OPENAI_API_KEY and ANTHROPIC_API_KEY from the environment.
SYSTEM_PROMPT = (
    "You are a strong chess player playing a game against another AI. "
    "Keep your reasoning brief (under 150 words), then finish your reply with a final line in exactly "
    "this format:\nMOVE: <your move in SAN, e.g. Nf3, exd5, O-O, e8=Q>\n"
    "You must choose one of the legal moves provided."
)


# ----------------------------------------------------------------------------
# Players
# ----------------------------------------------------------------------------
class Player:
    def __init__(self, label: str):
        self.label = label

    def ask(self, system: str, user: str) -> str:
        raise NotImplementedError


class OpenAIPlayer(Player):
    def __init__(self, model: str):
        super().__init__(f"openai:{model}")
        from openai import OpenAI  # imported lazily so random mode works without it

        self.client = OpenAI()
        self.model = model

    def ask(self, system: str, user: str) -> str:
        resp = self.client.chat.completions.create(
            model=self.model,
            messages=[
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            # max_completion_tokens works for both reasoning and non-reasoning models.
            max_completion_tokens=8000,
        )
        return resp.choices[0].message.content or ""


class AnthropicPlayer(Player):
    def __init__(self, model: str):
        super().__init__(f"anthropic:{model}")
        import anthropic

        self.client = anthropic.Anthropic()
        self.model = model

    def ask(self, system: str, user: str) -> str:
        resp = self.client.messages.create(
            model=self.model,
            max_tokens=12000,
            system=system,
            messages=[{"role": "user", "content": user}],
        )
        return "".join(b.text for b in resp.content if b.type == "text")


class RandomPlayer(Player):
    """Plays a random legal move. Handy for testing without spending tokens."""

    def __init__(self):
        super().__init__("random")

    def ask(self, system: str, user: str) -> str:
        moves = re.search(r"Legal moves: (.*)", user).group(1).split(", ")
        return f"MOVE: {random.choice(moves)}"


def make_player(spec: str) -> Player:
    provider, _, model = spec.partition(":")
    if provider == "openai":
        return OpenAIPlayer(model or "gpt-6.3-astra")
    if provider == "anthropic":
        return AnthropicPlayer(model or "claude-fable-5-2")
    if provider == "random":
        return RandomPlayer()
    sys.exit(f"Unknown player '{spec}'. Use openai:<model>, anthropic:<model> or random.")


# ----------------------------------------------------------------------------
# Move handling
# ----------------------------------------------------------------------------
def _norm(san: str) -> str:
    """Normalise a move string so formatting differences don't matter."""
    san = san.strip().strip("`*_.,;:\"'()[]")
    san = san.replace("0-0-0", "O-O-O").replace("0-0", "O-O")
    return re.sub(r"[+#!?]", "", san)


def parse_move(board: chess.Board, text: str) -> chess.Move | None:
    """Extract the move from a model reply; accepts SAN or UCI."""
    legal = {_norm(board.san(m)): m for m in board.legal_moves}
    legal_uci = {m.uci(): m for m in board.legal_moves}

    def lookup(tok: str):
        tok = _norm(tok)
        return legal.get(tok) or legal_uci.get(tok.lower())

    # 1) explicit "MOVE: xxx" (last one wins)
    for tok in reversed(re.findall(r"MOVE:\s*\**\s*`?([^\s`*]+)", text, flags=re.IGNORECASE)):
        if (m := lookup(tok)):
            return m
    # 2) fallback: last legal move mentioned in the final few lines
    tail = " ".join(text.strip().splitlines()[-3:])
    for tok in reversed(re.split(r"\s+", tail)):
        if (m := lookup(tok)):
            return m
    return None


def build_prompt(board: chess.Board, san_history: list[str], color: str, feedback: str = "") -> str:
    numbered = []
    for i in range(0, len(san_history), 2):
        pair = " ".join(san_history[i : i + 2])
        numbered.append(f"{i // 2 + 1}. {pair}")
    legal = ", ".join(board.san(m) for m in board.legal_moves)
    prompt = (
        f"You are playing {color}.\n\n"
        f"Moves so far: {' '.join(numbered) if numbered else '(none, you move first)'}\n\n"
        f"Current position (FEN): {board.fen()}\n"
        f"Board:\n{board}\n\n"
        f"Legal moves: {legal}\n"
    )
    if feedback:
        prompt += f"\nIMPORTANT: {feedback}\n"
    prompt += "\nEnd your reply with 'MOVE: <move>'."
    return prompt


def get_legal_move(player: Player, board: chess.Board, san_history, color, retries: int):
    feedback = ""
    for attempt in range(1, retries + 1):
        prompt = build_prompt(board, san_history, color, feedback)
        try:
            reply = player.ask(SYSTEM_PROMPT, prompt)
        except Exception as exc:  # network / API errors
            feedback = f"Your previous request failed ({exc}). Try again."
            print(f"   ! API error from {player.label}: {exc}")
            continue
        move = parse_move(board, reply)
        if move:
            return move, attempt - 1
        feedback = (
            "Your previous reply did not contain a legal move. "
            "Pick exactly one move from the legal moves list and end with 'MOVE: <move>'."
        )
        print(f"   ! {player.label} gave an illegal/unparseable move (attempt {attempt}/{retries})")
        print(f"     reply ended with: ...{reply.strip()[-200:]!r}")
    return None, retries


# ----------------------------------------------------------------------------
# Game loop
# ----------------------------------------------------------------------------
def default_pgn_path(white: Player, black: Player) -> str:
    """games/<timestamp>_<white>_vs_<black>.pgn, next to this script."""

    def slug(text: str) -> str:
        return re.sub(r"[^A-Za-z0-9._-]+", "-", text).strip("-")

    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "games")
    os.makedirs(folder, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    return os.path.join(folder, f"{stamp}_{slug(white.label)}_vs_{slug(black.label)}.pgn")


def play(white: Player, black: Player, max_plies: int, retries: int, pgn_path: str, quiet: bool):
    pgn_path = pgn_path or default_pgn_path(white, black)
    board = chess.Board()
    game = chess.pgn.Game()
    game.headers.update(
        {
            "Event": "AI Chess Arena",
            "Date": dt.date.today().strftime("%Y.%m.%d"),
            "White": white.label,
            "Black": black.label,
        }
    )
    node = game
    san_history: list[str] = []
    illegal = {"White": 0, "Black": 0}
    forfeit_by = None

    while not board.is_game_over(claim_draw=True) and len(san_history) < max_plies:
        player, color = (white, "White") if board.turn == chess.WHITE else (black, "Black")
        move, bad = get_legal_move(player, board, san_history, color, retries)
        illegal[color] += bad
        if move is None:
            forfeit_by = color
            break
        san = board.san(move)
        san_history.append(san)
        board.push(move)
        node = node.add_variation(move)
        n = (len(san_history) + 1) // 2
        print(f"{n}{'.' if color == 'White' else '...'} {san:<8} ({player.label})")
        if not quiet:
            print(board, "\n")

    if forfeit_by:
        result = "0-1" if forfeit_by == "White" else "1-0"
        reason = f"{forfeit_by} forfeited (too many illegal moves)"
    elif board.is_game_over(claim_draw=True):
        result = board.result(claim_draw=True)
        reason = board.outcome(claim_draw=True).termination.name
    else:
        result, reason = "1/2-1/2", f"move limit ({max_plies} plies) reached"

    game.headers["Result"] = result
    game.headers["Termination"] = reason
    with open(pgn_path, "w") as f:
        print(game, file=f, end="\n\n")

    print("\n=== GAME OVER ===")
    print(f"Result: {result}  ({reason})")
    print(f"Illegal-move attempts: White={illegal['White']}, Black={illegal['Black']}")
    print(f"PGN saved to {pgn_path}")


def main():
    ap = argparse.ArgumentParser(description="OpenAI vs Anthropic chess arena")
    ap.add_argument("--white", default="openai:gpt-6.3-astra", help="openai:<model> | anthropic:<model> | random")
    ap.add_argument("--black", default="anthropic:claude-fable-5-2", help="same format as --white")
    ap.add_argument("--max-plies", type=int, default=200, help="stop after this many half-moves")
    ap.add_argument("--retries", type=int, default=3, help="attempts per move before forfeit")
    ap.add_argument("--pgn", default=None, help="output file (default: games/<timestamp>_<white>_vs_<black>.pgn)")
    ap.add_argument("--quiet", action="store_true", help="don't print the board after every move")
    args = ap.parse_args()

    play(make_player(args.white), make_player(args.black), args.max_plies, args.retries, args.pgn, args.quiet)


if __name__ == "__main__":
    main()
