"""
CheckList — a fast, virtualised checkable list.

A clickable ☑/☐ column in front of a themed ``ttk.Treeview`` (via FastList),
so hundreds of rows render instantly. It owns the check state — keyed by the
item's stable index so filtering never loses ticks — and the click-to-toggle
behaviour, which used to be copy-pasted into every "pick some tracks" screen
(the playlist selector and the keyword-search results).

    cl = CheckList(
        parent,
        columns=[("title", "Titre", 320), ("artist", "Artiste", 200)],
        row_values=lambda item, i: (item["title"], item["artist"]),
        default_checked=False,
        on_change=lambda n: go_btn.configure(text=f"Download {n}"))
    cl.pack(fill="both", expand=True)
    cl.set_items(results)
    ...
    chosen = cl.checked_items()
"""
from __future__ import annotations

from typing import Callable, Sequence

import customtkinter as ctk

from app.ui.fastlist import FastList

_CHECKED = "☑"
_UNCHECKED = "☐"


class CheckList(ctk.CTkFrame):
    """A FastList with a leading clickable ☑/☐ column.

    ``columns`` are the data columns (id, label, width) — the checkbox
    column is added in front automatically. ``row_values(item, index)``
    returns the tuple of data-cell values for one item (same order as
    ``columns``). Selection is tracked by the item's index in the full
    list, so filtering (which re-renders only the visible subset) never
    changes what is checked.
    """

    def __init__(self, parent, *,
                 columns: list[tuple[str, str, int]],
                 row_values: Callable[[dict, int], tuple],
                 default_checked: bool = False,
                 on_change: Callable[[int], None] | None = None,
                 height: int = 14):
        super().__init__(parent, fg_color="transparent")
        self._row_values = row_values
        self._on_change = on_change
        self._default = default_checked
        self._items: list[dict] = []
        self._checked: dict[int, bool] = {}
        self._iid_to_idx: dict[str, int] = {}
        self._filter = ""

        self._table = FastList(self, [("_chk", "", 44), *columns],
                               sortable=False, height=height)
        self._table.pack(fill="both", expand=True)
        self._table.tree.column("_chk", anchor="center")
        self._table.tree.bind("<Button-1>", self._on_click)

    # ── public API ───────────────────────────────────────────────

    def set_items(self, items: Sequence[dict]) -> None:
        self._items = list(items)
        self._checked = {i: self._default for i in range(len(self._items))}
        self._render()

    def checked_items(self) -> list[dict]:
        return [self._items[i] for i in range(len(self._items))
                if self._checked.get(i)]

    def checked_count(self) -> int:
        return sum(1 for v in self._checked.values() if v)

    def set_all(self, value: bool, *, visible_only: bool = True) -> None:
        idxs = self._visible_indices() if visible_only \
            else range(len(self._items))
        for i in idxs:
            self._checked[i] = value
        self._render()

    def set_filter(self, query: str) -> None:
        self._filter = (query or "").strip().lower()
        self._render()

    @property
    def tree(self):
        return self._table.tree

    # ── internals ────────────────────────────────────────────────

    def _match(self, i: int, item: dict) -> bool:
        if not self._filter:
            return True
        hay = " ".join(str(v) for v in self._row_values(item, i)).lower()
        return self._filter in hay

    def _visible_indices(self) -> list[int]:
        return [i for i, it in enumerate(self._items) if self._match(i, it)]

    def _row(self, i: int) -> tuple:
        glyph = _CHECKED if self._checked.get(i) else _UNCHECKED
        return (glyph, *self._row_values(self._items[i], i))

    def _render(self) -> None:
        idxs = self._visible_indices()
        self._table.set_rows([self._row(i) for i in idxs])
        self._iid_to_idx = dict(zip(self._table.tree.get_children(""), idxs))
        self._notify()

    def _toggle(self, iid: str) -> None:
        i = self._iid_to_idx.get(iid)
        if i is None:
            return
        self._checked[i] = not self._checked.get(i, False)
        self._table.update_row(iid, self._row(i))
        self._notify()

    def _on_click(self, event):
        iid = self._table.tree.identify_row(event.y)
        if iid:
            self._toggle(iid)
        return "break"     # click = toggle, never a drag-select

    def _notify(self) -> None:
        if self._on_change:
            try:
                self._on_change(self.checked_count())
            except Exception:
                pass
