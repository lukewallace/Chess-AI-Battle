#!/usr/bin/env python3
"""PGN viewer. Python 3.9+
Install: python -m pip install python-chess PyQt5
Run: python Game_View_4.py [game.pgn]
Keys: O open, F flip, Space play/pause, Left/Right step, Home/End jump.
"""
import sys
from pathlib import Path

import chess
import chess.pgn
from PyQt5.QtCore import Qt, QRectF, QTimer, QSize, QElapsedTimer, QLocale
from PyQt5.QtGui import QColor, QFont, QPainter, QPainterPath, QIcon, QPixmap, QPen
from PyQt5.QtSvg import QSvgRenderer
from PyQt5.QtWidgets import (
    QApplication, QWidget, QLabel, QPushButton, QShortcut, QVBoxLayout,
    QHBoxLayout, QFrame, QSlider, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QFileDialog, QMessageBox, QDoubleSpinBox,
)

MINT = "#82e0ba"
INK = "#10171e"
TEXT = "#f1f5f8"
MUTED = "#a3b2c2"
PLAYER_HEIGHT = 106
PLAYERS = {
    chess.BLACK: ("Anthropic", "Fable 5.2"),
    chess.WHITE: ("OpenAI", "Astra 6.3"),
}
STYLE = """
QWidget { color: #f1f5f8; background: transparent; font: 14px "Segoe UI"; }
#viewer { background: #10171e; }
#panel { background: #19232d; border-radius: 15px; }
#heading { font-size: 18px; font-weight: bold; }
#muted { color: #a3b2c2; font-size: 13px; }
#score { background: #283944; color: #91e8c5; padding: 5px 10px; border-radius: 7px; font-weight: bold; }
#line { background: #30404e; }
QDoubleSpinBox { background: #10171e; border: 1px solid #405461; border-radius: 7px;
                 padding: 5px 8px; color: #f1f5f8; font-size: 15px; font-weight: bold; }
QDoubleSpinBox:focus { border-color: #82e0ba; }
QPushButton { background: #283642; border: 0; border-radius: 9px; font-weight: bold; padding: 0 10px; }
QPushButton:hover { background: #394b5a; }
QPushButton:pressed { background: #425867; }
QPushButton#primary { background: #82e0ba; color: #10171e; }
QPushButton#primary:hover { background: #a3f0d1; }
QPushButton:disabled, QPushButton#primary:disabled { background: #24303b; color: #788896; }
QTableWidget { border: none; alternate-background-color: #202c37; font-size: 15px; outline: none; }
QTableWidget::item { border: 0; border-radius: 6px; }
QTableWidget::item:hover { background: #304250; }
QTableWidget::item:selected { background: #82e0ba; color: #10171e; }
QHeaderView::section { border: none; background: #19232d; color: #a3b2c2; font-size: 12px; font-weight: bold; height: 32px; }
QScrollBar:vertical { width: 7px; background: transparent; }
QScrollBar::handle:vertical { background: #465968; border-radius: 3px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QSlider { min-height: 20px; }
QSlider::groove:horizontal { height: 4px; background: #394a58; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #82e0ba; border-radius: 2px; }
QSlider::handle:horizontal { width: 12px; margin: -4px 0; background: #82e0ba; border-radius: 6px; }
"""
PATHS = {
    "open": "M2 19V5H9L12 8H20V11 M2 19L5 11H22L19 19Z",
    "flip": "M3 9H20L16 5 M21 15H4L8 19",
    "first": "M6 5V19 M17 5L10 12L17 19",
    "prev": "M15 5L8 12L15 19",
    "next": "M9 5L16 12L9 19",
    "last": "M18 5V19 M7 5L14 12L7 19",
    "play": "M7 5L18 12L7 19Z",
    "pause": "M7 5H10V19H7Z M14 5H17V19H14Z",
}


def icon(name):
    filled = name in ("play", "pause")
    color = INK if filled or name == "open" else TEXT
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">'
           f'<path d="{PATHS[name]}" stroke="{color}" stroke-width="2" '
           f'stroke-linejoin="round" stroke-linecap="round" '
           f'fill="{color if filled else "none"}"/></svg>')
    return svg_icon(QSvgRenderer(svg.encode()))


def svg_icon(renderer):
    pix = QPixmap(96, 96)
    pix.fill(Qt.transparent)
    painter = QPainter(pix)
    renderer.render(painter)
    painter.end()
    return QIcon(pix)


def label(text, style="muted"):
    widget = QLabel()
    widget.setTextFormat(Qt.PlainText)
    widget.setText(text)
    widget.setObjectName(style)
    return widget


def row(layout, spacing=8):
    line = QHBoxLayout()
    line.setSpacing(spacing)
    layout.addLayout(line)
    return line


def button(layout, name, title, action, hint, width, primary=False):
    btn = QPushButton(icon(name), title)
    btn.setIconSize(QSize(19, 19))
    btn.setFixedSize(width, 40)
    btn.setToolTip(hint)
    btn.setAccessibleName(hint)
    btn.setFocusPolicy(Qt.NoFocus)
    btn.setCursor(Qt.PointingHandCursor)
    if primary:
        btn.setObjectName("primary")
    btn.clicked.connect(action)
    layout.addWidget(btn)
    return btn


class Dollars(QDoubleSpinBox):
    def __init__(self, company):
        super().__init__()
        self.setAccessibleName(company + " total in USD")
        self.setLocale(QLocale.c())
        self.setRange(0, 999999.99)
        self.setDecimals(2)
        self.setPrefix("$ ")
        self.setButtonSymbols(QDoubleSpinBox.NoButtons)
        self.setAlignment(Qt.AlignRight)
        self.setMinimumWidth(0)
        self.setToolTip("Full game cost in USD. Estimated spend follows replay progress.")

    def validate(self, text, pos):
        return super().validate(text.replace(",", "."), pos)

    def valueFromText(self, text):
        return super().valueFromText(text.replace(",", "."))

    def wheelEvent(self, event):
        event.ignore()


class BoardView(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(320, 320 + 2 * PLAYER_HEIGHT)
        self.flipped = False
        self.spent = [0, 0]  # cents indexed by chess.BLACK and chess.WHITE
        self.board = chess.Board()
        self.last = None
        self.headers = {}
        self.finished = False
        self.art = {}
        # Both sides use the same solid Segoe UI Symbol silhouettes.
        font = QFont("Segoe UI Symbol")
        font.setPixelSize(720)
        for kind in chess.PIECE_TYPES:
            path = QPainterPath()
            path.addText(0, 0, font, chess.Piece(kind, chess.BLACK).unicode_symbol())
            self.art[kind] = path.translated(-path.boundingRect().center())

    def paintEvent(self, event):
        p = QPainter(self)
        side = min(self.width(), self.height() - 2 * PLAYER_HEIGHT)
        p.translate((self.width() - side) // 2, (self.height() - side) // 2)
        board = self.board
        checked = board.king(board.turn) if board.is_check() else None
        p.setRenderHint(QPainter.Antialiasing)
        self.player(p, self.flipped, -PLAYER_HEIGHT, side)
        self.player(p, not self.flipped, side, side)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, side, side), 10, 10)
        p.setClipPath(clip)
        font = QFont("Segoe UI")
        font.setBold(True)
        font.setPixelSize(max(10, int(side / 64)))
        p.setFont(font)
        edges = [round(i * side / 8) for i in range(9)]
        for sq in chess.SQUARES:
            file, rank = chess.square_file(sq), chess.square_rank(sq)
            i, j = (7 - file, rank) if self.flipped else (file, 7 - rank)
            x, y = edges[i], edges[j]
            w, h = edges[i+1] - x, edges[j+1] - y
            light = (file + rank) % 2
            color = "#f0d9b5" if light else "#b58863"
            if self.last and sq in (self.last.from_square, self.last.to_square):
                color = "#f7ec74" if light else "#dac331"
            p.setRenderHint(QPainter.Antialiasing, False)
            p.fillRect(x, y, w, h, QColor(color))
            p.setRenderHint(QPainter.Antialiasing, True)
            p.setPen(QColor("#fff6e6" if color == "#b58863" else "#6c462e"))
            rect = QRectF(x+3, y+1, w-6, h-2)
            if not i:
                p.drawText(rect, Qt.AlignLeft | Qt.AlignTop, str(rank+1))
            if j == 7:
                p.drawText(rect, Qt.AlignRight | Qt.AlignBottom, chr(97+file))
            piece = board.piece_at(sq)
            if piece:
                p.save()
                p.translate(x + w/2, y + h/2)
                scale = min(w, h) / 810
                p.scale(scale, scale)
                path = self.art[piece.piece_type]
                if piece.color == chess.WHITE:
                    p.strokePath(path, QPen(QColor("#222222"), 45, Qt.SolidLine,
                                            Qt.RoundCap, Qt.RoundJoin))
                p.fillPath(path, QColor("#ffffff" if piece.color else "#1a1a1a"))
                p.restore()
            if sq == checked:
                p.save()
                p.setBrush(Qt.NoBrush)
                p.setPen(QPen(QColor("#d62828"), min(w, h) / 18))
                p.drawRect(QRectF(x, y, w, h).adjusted(w/36, h/36, -w/36, -h/36))
                p.restore()
        p.end()

    def player(self, p, white, y, width):
        company, model = PLAYERS[white]
        center = y + PLAYER_HEIGHT / 2
        p.setPen(QColor("#8b9ba8"))
        p.setBrush(QColor(TEXT if white else "#212c37"))
        p.drawRoundedRect(QRectF(1, center-10, 20, 20), 5, 5)
        font = QFont("Segoe UI")
        font.setPixelSize(min(44, width // 10))
        font.setPixelSize(min(54, width // 10))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor(TEXT))
        company_width = max(p.fontMetrics().horizontalAdvance(name) for name, _ in PLAYERS.values())
        p.drawText(QRectF(0, center-49, width, 56), Qt.AlignCenter, company)
        p.drawText(QRectF(0, center-56, width, 64), Qt.AlignCenter, company)
        font.setPixelSize(min(31, width // 13))
        p.setFont(font)
        p.drawText(QRectF(0, center+5, width, 42), Qt.AlignCenter, model)
        amount = f"${self.spent[white] / 100:,.2f}"
        available = (width - p.fontMetrics().horizontalAdvance(model)) / 2 - 10
        font.setPixelSize(28)
        p.setFont(font)
        label_space = (width - company_width) / 2 - 9
        while font.pixelSize() > 10 and p.fontMetrics().horizontalAdvance("Token Cost") > label_space:
            font.setPixelSize(font.pixelSize() - 1)
            p.setFont(font)
        p.setPen(QColor(TEXT))
        p.drawText(QRectF(0, center-49, width-1, 56),
                   Qt.AlignRight | Qt.AlignVCenter, "Token Cost")
        size = min(28, width // 20)
        while size > 10:
            font.setPixelSize(size)
            p.setFont(font)
            if p.fontMetrics().horizontalAdvance(amount) <= available:
                break
            size -= 1
        p.drawText(QRectF(0, center+5, width-1, 42),
                   Qt.AlignRight | Qt.AlignVCenter, amount)


class Viewer(QWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("viewer")
        self.setWindowTitle("PGN Viewer")
        self.positions = [chess.Board()]
        self.moves, self.sans, self.cells = [], [], []
        self.idx = 0
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setTimerType(Qt.PreciseTimer)
        self.timer.timeout.connect(self.tick)
        self.clock = QElapsedTimer()
        self.fraction = 0.0
        self.move_ms = 1000
        self.refresh = QTimer(self)
        self.refresh.setTimerType(Qt.PreciseTimer)
        self.refresh.setInterval(300)
        self.refresh.timeout.connect(self.update_spend)
        self.game_path = None
        self.saved_totals = {}
        self.view = BoardView()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 16, 22, 14)
        layout.setSpacing(12)
        body = row(layout, 22)
        body.addWidget(self.view, 1)
        sidebar = QVBoxLayout()
        body.addLayout(sidebar)
        top = row(sidebar, 12)
        button(top, "flip", " Flip", self.flip, "Flip board (F)", 132)
        button(top, "open", " Open PGN", self.open_file, "Open PGN (O)", 200, True)
        panel = QFrame()
        panel.setObjectName("panel")
        panel.setFixedWidth(344)
        sidebar.addWidget(panel, 1)
        box = QVBoxLayout(panel)
        box.setContentsMargins(18, 18, 18, 18)
        box.setSpacing(10)
        header = row(box)
        header.addWidget(label("Game review", "heading"))
        header.addStretch()
        self.score = label("", "score")
        header.addWidget(self.score)
        self.score.hide()
        self.meta = label("Open a PGN to review a game")
        box.addWidget(self.meta)
        costs = row(box, 10)
        self.totals = {}
        for color in (chess.BLACK, chess.WHITE):
            company = PLAYERS[color][0]
            column = QVBoxLayout()
            column.setSpacing(4)
            column.addWidget(label(company + " total (USD)"))
            field = Dollars(company)
            field.valueChanged.connect(self.update_spend)
            self.totals[color] = field
            column.addWidget(field)
            costs.addLayout(column, 1)
        self.table = QTableWidget(0, 3)
        t = self.table
        t.setHorizontalHeaderLabels(["#", "White", "Black"])
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        t.horizontalHeader().setSectionResizeMode(0, QHeaderView.Fixed)
        t.setColumnWidth(0, 48)
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(34)
        t.setShowGrid(False)
        t.setAlternatingRowColors(True)
        t.setFrameShape(QFrame.NoFrame)
        t.setFocusPolicy(Qt.NoFocus)
        t.setSelectionMode(QAbstractItemView.SingleSelection)
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        t.cellClicked.connect(self.jump)
        t.setCursor(Qt.PointingHandCursor)
        box.addWidget(t, 1)
        rule = QFrame()
        rule.setObjectName("line")
        rule.setFixedHeight(1)
        box.addWidget(rule)
        status = row(box)
        self.status = label("Starting position", "normal")
        self.count = label("0 / 0")
        status.addWidget(self.status)
        status.addStretch()
        status.addWidget(self.count)
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.setFocusPolicy(Qt.NoFocus)
        self.seek.valueChanged.connect(self.goto)
        box.addWidget(self.seek)
        controls = row(box, 6)
        self.buttons = []
        actions = [
            ("first", "Start (Home)", lambda: self.goto(0)),
            ("prev", "Previous (Left)", lambda: self.goto(self.idx-1)),
            ("play", "Play or pause (Space)", self.toggle),
            ("next", "Next (Right)", lambda: self.goto(self.idx+1)),
            ("last", "End (End)", lambda: self.goto(len(self.moves))),
        ]
        for key, (name, hint, fn) in zip(("Home","Left","Space","Right","End"), actions):
            play = name == "play"
            self.buttons.append(button(controls, name, " Play" if play else "",
                                       fn, hint, 108 if play else 44, play))
            QShortcut(key, self, activated=fn)
        self.play = self.buttons[2]
        QShortcut("F", self, activated=self.flip)
        QShortcut("O", self, activated=self.open_file)
        speed = row(box, 12)
        speed.addWidget(label("Move delay"))
        delay = QSlider(Qt.Horizontal)
        delay.setRange(2, 30)
        delay.setFocusPolicy(Qt.NoFocus)
        speed.addWidget(delay)
        self.seconds = label("")
        self.seconds.setFixedWidth(36)
        speed.addWidget(self.seconds)
        delay.valueChanged.connect(self.set_delay)
        delay.setValue(10)
        self.setStyleSheet(STYLE)
        self.goto(0)
        area = QApplication.primaryScreen().availableGeometry()
        height = min(1050, int(area.height() * .89), area.width()-260)
        self.resize(height+168, height)

    def set_delay(self, value):
        if self.timer.isActive():
            self.fraction = self.progress()
            self.clock.restart()
        self.move_ms = value * 100
        if self.timer.isActive():
            self.timer.start(max(1, round((1-self.fraction)*self.move_ms)))
        self.seconds.setText(f"{value/10:.1f} s")

    def progress(self):
        elapsed = self.clock.elapsed() if self.timer.isActive() else 0
        return min(1.0, self.fraction + elapsed / self.move_ms)

    def update_spend(self):
        # PGNs contain no billing events. Interpolate both totals by replay position.
        ratio = (self.idx + self.progress()) / len(self.moves) if self.moves else 0
        for color, field in self.totals.items():
            cents = round(field.value() * 100)
            self.view.spent[color] = round(cents * ratio)
        self.view.update()

    def flip(self):
        self.view.flipped = not self.view.flipped
        self.view.update()

    def open_file(self):
        self.pause()
        folder = Path(__file__).resolve().parent / "games"
        path, _ = QFileDialog.getOpenFileName(
            self, "Open game", str(folder) if folder.is_dir() else "",
            "PGN files (*.pgn);;All files (*)")
        if path:
            self.load(path)

    def load(self, path):
        self.pause()
        try:
            with open(path, encoding="utf-8-sig") as file:
                game = chess.pgn.read_game(file)
            if game is None:
                raise ValueError("No game found in this file.")
            if game.errors:
                raise ValueError(str(game.errors[0]))
            board = game.board()
            positions, moves, sans = [board.copy(stack=False)], [], []
            for move in game.mainline_moves():
                sans.append(board.san(move))
                moves.append(move)
                board.push(move)
                positions.append(board.copy(stack=False))
        except Exception as exc:
            QMessageBox.warning(self, "Could not open game", str(exc))
            return
        new_path = Path(path).resolve()
        if self.game_path is not None and new_path != self.game_path:
            self.saved_totals[self.game_path] = {c: f.value() for c, f in self.totals.items()}
            for color, field in self.totals.items():
                field.setValue(self.saved_totals.get(new_path, {}).get(color, 0))
        self.game_path = new_path
        self.positions, self.moves, self.sans = positions, moves, sans
        h = self.view.headers = dict(game.headers)
        self.setWindowTitle(f"{Path(path).name} · PGN Viewer")
        result = h.get("Result", "*")
        self.score.setText(result.replace("1/2", "½"))
        self.score.setVisible(result != "*")
        info = "  ·  ".join(h[k] for k in ("Event", "Date", "Termination")
                           if h.get(k) and h[k] not in ("?", "????.??.??"))
        info = info or Path(path).stem
        self.meta.setToolTip(info)
        self.meta.setText(self.meta.fontMetrics().elidedText(info, Qt.ElideRight, 305))
        self.seek.blockSignals(True)
        self.seek.setMaximum(len(moves))
        self.seek.blockSignals(False)
        t = self.table
        t.setRowCount(0)
        self.cells = []
        for i, san in enumerate(sans):
            before = positions[i]
            if before.turn or i == 0:
                r = t.rowCount()
                t.insertRow(r)
                number = QTableWidgetItem(str(before.fullmove_number))
                number.setTextAlignment(Qt.AlignCenter)
                number.setForeground(QColor(MUTED))
                number.setFlags(Qt.ItemIsEnabled)
                t.setItem(r, 0, number)
            col = 1 if before.turn else 2
            item = QTableWidgetItem(san)
            item.setData(Qt.UserRole, i+1)
            item.setTextAlignment(Qt.AlignCenter)
            t.setItem(r, col, item)
            self.cells.append(item)
        self.goto(0)

    def jump(self, r, col):
        item = self.table.item(r, col)
        if item and item.data(Qt.UserRole):
            self.goto(item.data(Qt.UserRole))
        else:
            self.goto(self.idx)

    def pause(self):
        self.fraction = self.progress()
        self.timer.stop()
        self.refresh.stop()
        self.update_spend()
        self.play.setText(" Play")
        self.play.setIcon(icon("play"))

    def toggle(self):
        if self.timer.isActive():
            self.pause()
        elif self.moves:
            if self.idx == len(self.moves):
                self.goto(0)
            self.play.setText(" Pause")
            self.play.setIcon(icon("pause"))
            self.clock.start()
            self.timer.start(max(1, round((1-self.fraction)*self.move_ms)))
            self.refresh.start()

    def tick(self):
        self.fraction = 0
        self.goto(self.idx+1, autoplay=True)
        if self.idx < len(self.moves):
            self.clock.restart()
            self.timer.start(self.move_ms)

    def goto(self, index, autoplay=False):
        n = len(self.moves)
        i = max(0, min(index, n))
        if not autoplay or i == n:
            self.pause()
        self.idx = i
        if not autoplay or i == n:
            self.fraction = 0
            self.update_spend()
        v = self.view
        v.board = self.positions[i]
        v.last = self.moves[i-1] if i else None
        v.finished = v.board.is_game_over() or (
            i == n and v.headers.get("Result", "*") != "*")
        v.update()
        self.seek.blockSignals(True)
        self.seek.setValue(i)
        self.seek.blockSignals(False)
        self.seek.setEnabled(bool(n))
        for btn, enabled in zip(self.buttons, (i, i, n, i<n, i<n)):
            btn.setEnabled(bool(enabled))
        self.count.setText(f"{i} / {n}")
        self.table.clearSelection()
        if i:
            prev = self.positions[i-1]
            dots = "." if prev.turn else "..."
            text = f"{prev.fullmove_number}{dots} {self.sans[i-1]}"
            if v.board.is_checkmate():
                text += "   Checkmate"
            elif v.board.is_stalemate():
                text += "   Stalemate"
            elif v.board.is_check():
                text += "   Check"
            self.table.setCurrentItem(self.cells[i-1])
            self.cells[i-1].setSelected(True)
            self.table.scrollToItem(self.cells[i-1])
        else:
            text = "Starting position"
            self.table.scrollToTop()
        self.status.setText(text)


def main():
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps)
    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    viewer = Viewer()
    viewer.show()
    if len(sys.argv) > 1:
        viewer.load(sys.argv[1])
    else:
        QTimer.singleShot(300, viewer.open_file)
    sys.exit(app.exec_())


if __name__ == "__main__":
    main()