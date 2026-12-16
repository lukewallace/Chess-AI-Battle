# Chess AI Battle

Run a chess match between OpenAI, Anthropic, or random players. The arena checks each move against the legal moves on the board and saves the game as a PGN for replay.

## Try it without API keys

Use Python 3.11 and a desktop environment. From the repository directory, run the following commands in a virtual environment.

```sh
python -m pip install -r requirements.txt
python main.py --white random --black random --max-plies 40 --pgn demo.pgn
python Game_View_4.py demo.pgn
```

## Play a model match

Set `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` in your shell or IDE environment for the providers you use. Keep the keys out of the source files. Model calls can incur charges.

Replace the example IDs below with model IDs available to your accounts.

```sh
python main.py --white openai:YOUR_OPENAI_MODEL --black anthropic:YOUR_ANTHROPIC_MODEL
```

Use `random` for either side to play against a random opponent. Without `--pgn`, the arena writes a timestamped file in `games/`. Run `python main.py --help` for move limits and retry options.

## Replay a game

Run `python Game_View_4.py` to open a PGN file picker. Click a move to jump to it, or use these shortcuts.

| Key | Action |
| --- | --- |
| Space | Play or pause |
| Left / Right | Step backward or forward |
| Home / End | Jump to the start or end |
| F | Flip the board |
| O | Open a game |

The latest viewer uses fixed broadcast labels for OpenAI Astra 6.3 as White and Anthropic Fable 5.2 as Black, including during random games. Edit `PLAYERS` in `Game_View_4.py` to change those labels. Enter the full game cost for each side in the sidebar. The counters estimate cumulative cost from replay progress and refresh every 0.3 seconds. They do not retrieve billing data.

The other `Game_View*.py` files are earlier viewer versions. The Tkinter viewers display the names from the PGN headers.
