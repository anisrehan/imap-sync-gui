"""
Reusable custom widgets.
"""
import tkinter as tk
from typing import Callable, Dict, List, Optional

try:
    from ttkbootstrap import ScrolledFrame
except ImportError:
    try:
        from ttkbootstrap.widgets.scrolled import ScrolledFrame
    except ImportError:
        from ttkbootstrap.scrolled import ScrolledFrame

TEXT = "#1f2d3d"
MUTED = "#5f6f81"


class BlockList(ScrolledFrame):
    """A scrollable list of coloured two-line blocks with single selection."""

    def __init__(self, parent, bg="#eaf3fe", sel_bg="#c5dcf8",
                 border="#c9dcf2", sel_border="#3b82d6",
                 on_select: Optional[Callable[[int], None]] = None,
                 on_double: Optional[Callable[[int], None]] = None):
        super().__init__(parent, autohide=True, bootstyle="round")
        self.columnconfigure(0, weight=1)
        self._bg, self._sel_bg = bg, sel_bg
        self._border, self._sel_border = border, sel_border
        self._on_select = on_select
        self._on_double = on_double
        self._blocks: Dict[int, tuple] = {}
        self._selected: Optional[int] = None
        self._row = 0

    def clear(self) -> None:
        for w in self.winfo_children():
            w.destroy()
        self._blocks.clear()
        self._selected = None
        self._row = 0

    def add(self, key: int, line1: str, line2: str) -> None:
        block = tk.Frame(self, bg=self._bg, highlightthickness=2,
                         highlightbackground=self._border,
                         highlightcolor=self._border, cursor="hand2")
        block.grid(row=self._row, column=0, sticky="ew", padx=6, pady=4)
        self._row += 1

        l1 = tk.Label(block, text=line1, bg=self._bg, fg=TEXT,
                      font=("", 10, "bold"), anchor="w")
        l1.pack(fill="x", padx=12, pady=(9, 1))
        l2 = tk.Label(block, text=line2, bg=self._bg, fg=MUTED,
                      font=("", 9), anchor="w")
        l2.pack(fill="x", padx=12, pady=(0, 9))

        for w in (block, l1, l2):
            w.bind("<Button-1>", lambda _e, k=key: self.select(k))
            w.bind("<Double-Button-1>", lambda _e, k=key: self._double(k))
        self._blocks[key] = (block, [l1, l2])

    def _double(self, key: int) -> None:
        if self._on_double:
            self._on_double(key)

    def selected(self) -> Optional[int]:
        return self._selected

    def select(self, key: Optional[int], notify: bool = True, see: bool = False) -> None:
        if self._selected in self._blocks:
            self._paint(self._selected, self._bg, self._border)
        self._selected = key if key in self._blocks else None
        if self._selected is not None:
            self._paint(self._selected, self._sel_bg, self._sel_border)
            if see:
                self._scroll_to(self._selected)
        if notify and self._on_select and self._selected is not None:
            self._on_select(self._selected)

    def _paint(self, key: int, bg: str, border: str) -> None:
        block, labels = self._blocks[key]
        block.configure(bg=bg, highlightbackground=border, highlightcolor=border)
        for lbl in labels:
            lbl.configure(bg=bg)

    def _scroll_to(self, key: int) -> None:
        try:
            self.update_idletasks()
            block = self._blocks[key][0]
            total = max(1, self.winfo_reqheight())
            self.yview_moveto(max(0.0, (block.winfo_y() - 30) / total))
        except Exception:
            pass
