"""Gas / Split: one simple window showing the 407 Google Sheet.

The Sheet is the ledger. This window only reads it; the Add buttons open the
Sheet on the right tab. Needs nothing beyond Python itself.
"""

from __future__ import annotations

import csv
import ctypes
import io
import queue
import sys
import threading
import tkinter as tk
import webbrowser
from datetime import date
from pathlib import Path
from urllib.request import urlopen

SHEET = "https://docs.google.com/spreadsheets/d/1sXEm_B6vRTfb1-TdgJNWcDKyUYDfftK_bTD_5PJHnYI"
LIVE = SHEET + "/gviz/tq?tqx=out:csv&headers=0&sheet=Feed"
SAVED = Path(__file__).resolve().parent / "docs" / "data.csv"
TABS = {"+ Trip": 401988946, "+ Expense": 347838332, "+ Payment": 1601622802}
REFRESH_MS = 60_000

PAGE, CARD, LINE = "#101010", "#191919", "#303030"
INK, MUTED, GOOD, OWE = "#efefef", "#9c9c9c", "#4cc75f", "#ff8a80"
BUTTON = "#2370cd"
# Same order as the month rows in the Sheet's Feed tab.
TYPES = {"Fuel": "#338ced", "Tolls": "#e76624", "Food": "#00a888", "Parking": "#d28e05", "Other": "#e24d8b", "Oil": "#9887ef"}
FONT = "Segoe UI"


def money(value: float) -> str:
    return f"${abs(value):,.2f}"


def parse(text: str) -> list[list[str]]:
    rows = [row for row in csv.reader(io.StringIO(text)) if row and row[0]]
    if not any(row[0] == "person" for row in rows):
        raise ValueError("The Sheet did not return ledger data.")
    return rows


def of(rows: list[list[str]], kind: str) -> list[list[str]]:
    return [row for row in rows if row[0] == kind]


def load() -> tuple[list[list[str]], str]:
    """Live rows and a status line, or the saved copy if the Sheet is unavailable."""
    try:
        with urlopen(LIVE, timeout=20) as response:
            rows = parse(response.read().decode("utf-8"))
        info = of(rows, "info")[0]
        waiting = int(info[2]) + int(info[3])
        return rows, f"Live. {waiting} need a fix or a gas price." if waiting else "Live from the Google Sheet"
    except (OSError, ValueError):
        rows = parse(SAVED.read_text(encoding="utf-8"))
        saved = date.fromisoformat(of(rows, "saved")[0][1])
        return rows, f"Saved copy from {saved:%B} {saved.day}, {saved.year}"


class App(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("Gas / Split")
        self.configure(bg=PAGE)
        self.scale = self.winfo_fpixels("1i") / 96
        self.geometry(f"{self.px(940)}x{self.px(700)}")
        self.minsize(self.px(820), self.px(640))
        if sys.platform == "win32":
            self.update_idletasks()
            window = ctypes.windll.user32.GetParent(self.winfo_id())
            dark = ctypes.c_int(1)
            ctypes.windll.dwmapi.DwmSetWindowAttribute(window, 20, ctypes.byref(dark), 4)  # Dark title bar.
        self.results: queue.Queue = queue.Queue()
        self.shown: list[list[str]] | None = None
        self.loading = False

        top = tk.Frame(self, bg=PAGE)
        top.pack(fill="x", padx=28, pady=(22, 14))
        title = tk.Frame(top, bg=PAGE)
        title.pack(side="left")
        tk.Label(title, text="Gas / Split", font=(FONT, 22, "bold"), fg=INK, bg=PAGE).pack(anchor="w")
        self.status = tk.Label(title, text="Loading...", font=(FONT, 10), fg=MUTED, bg=PAGE)
        self.status.pack(anchor="w")
        self.button(top, "Open Sheet", f"{SHEET}/edit", LINE, INK).pack(side="right", padx=(8, 0))
        for text, tab in reversed(TABS.items()):
            self.button(top, text, f"{SHEET}/edit#gid={tab}", BUTTON, "#ffffff").pack(side="right", padx=(8, 0))

        self.body = tk.Frame(self, bg=PAGE)
        self.body.pack(fill="both", expand=True, padx=28, pady=(0, 24))
        self.refresh()
        self.check()

    def px(self, size: int) -> int:
        """Match sizes in pixels to the display's text scaling."""
        return round(size * self.scale)

    def button(self, parent: tk.Misc, text: str, url: str, bg: str, fg: str) -> tk.Button:
        return tk.Button(parent, text=text, command=lambda: webbrowser.open(url), font=(FONT, 11, "bold"), bg=bg, fg=fg,
                         activebackground=bg, activeforeground=fg, relief="flat", bd=0, padx=16, pady=8, cursor="hand2")

    def refresh(self) -> None:
        self.after(REFRESH_MS, self.refresh)
        if self.loading:
            return
        self.loading = True

        def work() -> None:
            try:
                self.results.put(load())
            except Exception as exc:
                self.results.put((None, f"Could not load the numbers: {exc}"))

        threading.Thread(target=work, daemon=True).start()

    def check(self) -> None:
        """Only this thread may touch the window, so results arrive by queue."""
        try:
            rows, status = self.results.get_nowait()
        except queue.Empty:
            pass
        else:
            self.loading = False
            self.status.configure(text=status)
            if rows and rows != self.shown:
                self.shown = rows
                self.draw(rows)
        self.after(200, self.check)

    def card(self, parent: tk.Misc, title: str = "") -> tk.Frame:
        frame = tk.Frame(parent, bg=CARD, highlightbackground=LINE, highlightthickness=1, padx=18, pady=14)
        if title:
            tk.Label(frame, text=title, font=(FONT, 12, "bold"), fg=INK, bg=CARD).pack(anchor="w", pady=(0, 6))
        return frame

    def draw(self, rows: list[list[str]]) -> None:
        for child in self.body.winfo_children():
            child.destroy()
        people = tk.Frame(self.body, bg=PAGE)
        people.pack(fill="x")
        for column, row in enumerate(of(rows, "person")):
            value = float(row[2])
            card = self.card(people)
            card.grid(row=0, column=column, sticky="nsew", padx=(0 if column == 0 else 12, 0))
            people.grid_columnconfigure(column, weight=1, uniform="people")
            tk.Label(card, text=row[1], font=(FONT, 12, "bold"), fg=INK, bg=CARD).pack(anchor="w")
            tk.Label(card, text=money(value), font=(FONT, 26, "bold"), fg=GOOD if value > 0 else OWE if value < 0 else INK, bg=CARD).pack(anchor="w")
            tk.Label(card, text="gets back" if value > 0 else "owes" if value < 0 else "settled up", font=(FONT, 11), fg=MUTED, bg=CARD).pack(anchor="w")

        lower = tk.Frame(self.body, bg=PAGE)
        lower.pack(fill="both", expand=True, pady=(12, 0))
        lower.grid_columnconfigure((0, 1), weight=1, uniform="half")
        lower.grid_rowconfigure(1, weight=1)
        settle = self.card(lower, "Settle up")
        settle.grid(row=0, column=0, sticky="nsew")
        for row in of(rows, "settle"):
            tk.Label(settle, text=row[1], font=(FONT, 13), fg=INK, bg=CARD).pack(anchor="w", pady=1)
        chart = self.card(lower, "Spending by month")
        chart.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        self.draw_chart(chart, of(rows, "month")[:6][::-1])
        latest = self.card(lower, "Latest")
        latest.grid(row=0, column=1, rowspan=2, sticky="nsew", padx=(12, 0))
        entries = [row for row in rows if row[0] in ("trip", "expense", "payment")]
        for row in entries[:11]:
            self.draw_entry(latest, row)

    def draw_entry(self, parent: tk.Misc, row: list[str]) -> None:
        kind, when, label, payer, amount = row[:5]
        day = date.fromisoformat(when)
        line = tk.Frame(parent, bg=CARD)
        line.pack(fill="x", pady=5)
        tk.Label(line, text=f"{day:%b} {day.day}", width=7, anchor="w", font=(FONT, 10), fg=MUTED, bg=CARD).pack(side="left")
        tk.Label(line, text=money(float(amount)) if amount else "No price yet", font=(FONT, 11, "bold"), fg=INK, bg=CARD).pack(side="right")
        text = label if kind == "payment" else f"{label}, {payer} paid"
        tk.Label(line, text=text if len(text) <= 34 else text[:33] + "\u2026", font=(FONT, 11), fg=INK, bg=CARD).pack(side="left")

    def draw_chart(self, parent: tk.Misc, months: list[list[str]]) -> None:
        legend = tk.Frame(parent, bg=CARD)
        legend.pack(anchor="w")
        costs = [[float(value or 0) for value in month[2:8]] for month in months]
        for index, (name, color) in enumerate(TYPES.items()):
            if not any(month[index] for month in costs):
                continue
            tk.Frame(legend, bg=color, width=self.px(10), height=self.px(10)).pack(side="left", padx=(0, 5))
            tk.Label(legend, text=name, font=(FONT, 10), fg=MUTED, bg=CARD).pack(side="left", padx=(0, 14))
        canvas = tk.Canvas(parent, bg=CARD, highlightthickness=0, height=self.px(150))
        canvas.pack(fill="both", expand=True)

        def paint(_event: object = None) -> None:
            canvas.delete("all")
            width, height = canvas.winfo_width(), canvas.winfo_height()
            floor, half = height - self.px(24), self.px(12)
            top = max([1.0] + [sum(month) for month in costs])
            for index, month in enumerate(months):
                x = width * (index + 0.5) / len(months)
                y = floor
                for value, color in zip(costs[index], TYPES.values()):
                    tall = value / top * (floor - self.px(24))
                    if tall > 0:
                        canvas.create_rectangle(x - half, y - tall, x + half, y, fill=color, width=0)
                        y -= tall + 2
                canvas.create_text(x, y - self.px(9), text=f"${sum(costs[index]):,.0f}", font=(FONT, 10, "bold"), fill=INK)
                canvas.create_text(x, floor + self.px(13), text=f"{date.fromisoformat(month[1] + '-01'):%b}", font=(FONT, 10), fill=MUTED)
            canvas.create_line(0, floor, width, floor, fill=LINE)

        canvas.bind("<Configure>", paint)


if __name__ == "__main__":
    if sys.platform == "win32":
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # Sharp text on scaled displays.
    App().mainloop()
