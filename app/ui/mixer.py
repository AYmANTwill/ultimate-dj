"""
Mixer page — find harmonic transitions between tracks AND preview the
blend in real time via the dual-deck crossfader.

Workflow:
1. Pick a track on the left  → loads on Deck A + finds transitions
2. Click any transition       → loads on Deck B
3. Crossfader slider mixes A↔B (equal-power curve)
4. ▶ on each deck plays/pauses independently

Performance:
- Track list and transition list are both FastList (ttk.Treeview).
- all_tracks() and find_transitions() run off the UI thread — selecting
  a track in a 5000-track library never freezes the UI.
"""
from __future__ import annotations

import json
import threading

import customtkinter as ctk

from app.config import COLORS, load_config, save_config
from app.engine import grids, mood, planner, player, rekordbox_bridge
from app.engine.library import (
    get_connection, all_tracks, find_transitions, set_cue_points,
    transition_score_breakdown,
)
from app.logger import log_error
from app.ui.deck import DeckWidget
from app.ui.fastlist import FastList
from app.ui.helpers import attach_tooltip, font


# criterion -> (button, explanation)
_CRITERIA_LABELS = {
    "history": ("Historique", "Ce que tu as déjà joué ensemble, souvent ou "
                              "récemment dans Rekordbox"),
    "tempo": ("Tempo", "Un BPM proche du morceau en cours et du set"),
    "key": ("Clé", "Une clé compatible sur la roue Camelot"),
    "folder": ("Dossier", "Le même dossier. Désactive-le pour sortir de ton "
                          "style habituel"),
    "mood": ("Ambiance", "Un son proche du morceau en cours et du set. Utile "
                         "surtout quand Dossier est désactivé"),
}


def _clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def _feel(track: dict) -> str:
    """'Énergie 8,2 · sombre, hypnotique'"""
    text = f"Énergie {track.get('energy') or 0:.1f}".replace(".", ",")
    described = mood.words(track, 2)
    return f"{text} · {described}" if described else text


class MixerPage(ctk.CTkFrame):
    def __init__(self, parent):
        super().__init__(parent, fg_color=COLORS["bg_dark"])
        self._tracks: list[dict] = []
        self._filtered: list[dict] = []
        self._selected: dict | None = None         # current Deck A
        self._b_track: dict | None = None          # current Deck B
        self._transitions: list[tuple[dict, float]] = []
        self._tx_verdicts: dict[str, tuple[str, float | None]] = {}
        self._key_binds: list[str] = []
        self._played: list[dict] = []    # tracks before Deck A in this set
        self._syncing = False
        self._pane_height = 0
        self._sync_shown: tuple | None = None
        self._build_ui()

    def _build_ui(self):
        ctk.CTkLabel(
            self, text="Mixer",
            font=font(26, "bold"),
            text_color=COLORS["text"],
        ).pack(anchor="w", padx=30, pady=(24, 4))
        ctk.CTkLabel(
            self, text="Select a track to find harmonically compatible transitions",
            font=font(13),
            text_color=COLORS["text_dim"],
        ).pack(anchor="w", padx=30, pady=(0, 16))

        # Outer vertical PanedWindow — top half holds the two list
        # columns, bottom half holds the dual decks. The user can drag
        # the gutter between them to give more vertical room to either.
        import tkinter as tk
        self._main_pane = tk.PanedWindow(
            self, orient="vertical",
            bg=COLORS["bg_dark"], sashwidth=6, sashrelief="flat",
            bd=0, opaqueresize=False)
        self._main_pane.pack(fill="both", expand=True, padx=30, pady=(0, 16))

        # Top half — horizontal split between Library list and Transitions
        # list. Drag the vertical gutter to widen one at the expense of
        # the other. Min sizes prevent collapse to 0.
        self._cols_pane = tk.PanedWindow(
            self._main_pane, orient="horizontal",
            bg=COLORS["bg_dark"], sashwidth=6, sashrelief="flat",
            bd=0, opaqueresize=False)
        self._main_pane.add(self._cols_pane,
                             minsize=200, height=440, stretch="always")

        # Left: track selector ──────────────────────────────────────
        left = ctk.CTkFrame(self._cols_pane,
                             fg_color=COLORS["bg_card"], corner_radius=12)
        self._cols_pane.add(left, minsize=240, width=420, stretch="always")

        ctk.CTkLabel(left, text="Your Library",
                     font=font(14, "bold"),
                     text_color=COLORS["accent"]).pack(anchor="w", padx=12, pady=(10, 4))

        self.search_entry = ctk.CTkEntry(
            left, placeholder_text="Filter...", height=32,
            fg_color=COLORS["bg_input"], border_color=COLORS["bg_input"],
            text_color=COLORS["text"])
        self.search_entry.pack(fill="x", padx=12, pady=(0, 6))
        self.search_entry.bind("<KeyRelease>", lambda e: self._filter_tracks())

        self.lib_table = FastList(
            left,
            [("title", "Title", 240),
             ("bpm",   "BPM",    60),
             ("cam",   "Cam",    60)],
            on_select=lambda rows: self._select_track(rows[0]) if rows else None,
            height=18,
        )
        self.lib_table.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        # Right: transitions ────────────────────────────────────────
        right = ctk.CTkFrame(self._cols_pane,
                              fg_color=COLORS["bg_card"], corner_radius=12)
        self._cols_pane.add(right, minsize=240, width=520, stretch="always")

        ctk.CTkLabel(right, text="Best Transitions",
                     font=font(14, "bold"),
                     text_color=COLORS["accent2"]).pack(anchor="w", padx=12, pady=(10, 4))

        self.selected_label = ctk.CTkLabel(
            right, text="Select a track from the left",
            text_color=COLORS["text_dim"], font=font(12))
        self.selected_label.pack(anchor="w", padx=12, pady=(0, 4))
        self._build_criteria(right)

        # Create the transitions table — but DON'T pack it yet. The
        # bottom-anchored widgets (feedback row + hint) need to claim
        # their pixel budget first; only then we pack the table with
        # expand=True so it auto-shrinks to whatever space remains
        # above them. This is the canonical Tk "header / content /
        # footer" pattern — without it, expand=True swallowed the
        # space that the feedback buttons should have lived in and
        # they were rendered below the visible area.
        self.tx_table = FastList(
            right,
            [("score", "Score", 60),
             ("title", "Title", 240),
             ("bpm",   "BPM",    60),
             ("cam",   "Cam",    60),
             ("why",   "Pourquoi", 250)],
            on_select=lambda rows: self._load_b(rows[0]) if rows else None,
            on_double_click=lambda row: self._show_breakdown(row),
            height=12,
        )

        # ── L5: feedback row (pinned to the bottom of `right`) ───
        # 👍 adds +12 to that pair's score forever, 👎 subtracts 25
        # (effectively banning it), × clears the vote. Persisted in
        # transition_feedback table + data/feedback.jsonl audit log via
        # engine.feedback. Scorer reads this on every call so the
        # transitions list re-orders immediately after a vote.
        fb_row = ctk.CTkFrame(right, fg_color=COLORS["bg_input"],
                                corner_radius=8, height=38)
        fb_row.pack(side="bottom", fill="x", padx=12, pady=(2, 8))
        fb_row.pack_propagate(False)   # honour our explicit height
        self._fb_clear_btn = ctk.CTkButton(
            fb_row, text="×", width=30, height=28,
            font=font(13, "bold"),
            fg_color="transparent",
            hover_color=COLORS["bg_card"],
            text_color=COLORS["text_dim"],
            command=lambda: self._vote(0), state="disabled")
        self._fb_clear_btn.pack(side="right", padx=(2, 6), pady=4)
        self._fb_dislike_btn = ctk.CTkButton(
            fb_row, text="👎", width=42, height=28,
            font=font(12, "bold"),
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["error"],
            text_color=COLORS["text"],
            command=lambda: self._vote(-1), state="disabled")
        self._fb_dislike_btn.pack(side="right", padx=2, pady=4)
        self._fb_like_btn = ctk.CTkButton(
            fb_row, text="👍", width=42, height=28,
            font=font(12, "bold"),
            fg_color=COLORS["bg_card"],
            hover_color=COLORS["success"],
            text_color=COLORS["text"],
            command=lambda: self._vote(1), state="disabled")
        self._fb_like_btn.pack(side="right", padx=2, pady=4)
        self._fb_status = ctk.CTkLabel(
            fb_row, text="Sélectionne une transition pour la noter",
            font=font(10), text_color=COLORS["text_dim"],
            anchor="w")
        self._fb_status.pack(side="left", fill="x", expand=True,
                              padx=(8, 0), pady=4)

        # Hint label — pinned just above the feedback row
        ctk.CTkLabel(
            right,
            text="Double-clic : détail du score  ·  F = 👍  ·  D = 👎  ·  "
                 "X = annuler le vote",
            font=font(10), text_color=COLORS["text_dim"]
        ).pack(side="bottom", anchor="w", padx=12, pady=(0, 4))

        # « L4 doute » — packed on demand by _update_doubt_panel();
        # bottom-packed after the hint so it stacks just above it.
        self._doubt_frame = ctk.CTkFrame(right, fg_color="transparent")

        # NOW pack the table — fills whatever vertical space is left
        # above the hint + feedback row. Auto-resizes when the user
        # drags the PanedWindow sash.
        self.tx_table.pack(fill="both", expand=True, padx=8, pady=(0, 4))

        # ── Dual-deck preview (bottom pane of the vertical sash) ─
        # Wrapping the explanatory header + the decks_row in a single
        # CTkFrame so they live as one PanedWindow pane that can be
        # resized as a unit.
        bottom_pane = ctk.CTkFrame(self._main_pane, fg_color="transparent")
        # Start tall enough that BOTH decks show waveform + transport
        # (Play / Stop / + cue) without clipping — the user can shrink
        # if they want via the sash. Was 240, but ~80px of buttons were
        # cut off below the time labels.
        self._main_pane.add(
            bottom_pane, minsize=240, height=340, stretch="never")
        self._bottom_pane = bottom_pane

        ctk.CTkLabel(
            bottom_pane,
            text="Preview de transition — charge ta track sur Deck A, "
                 "clique une transition à droite pour la coller sur Deck B, "
                 "et bouge le crossfader pour entendre le mix.",
            font=font(11), text_color=COLORS["text_dim"],
            justify="left", wraplength=900,
        ).pack(anchor="w", pady=(0, 4))

        self.decks_row = ctk.CTkFrame(
            bottom_pane, fg_color=COLORS["bg_card"], corner_radius=12)
        self.decks_row.pack(fill="both", expand=True)
        # No pack_propagate(False) — the PanedWindow pane controls
        # height now, so child decks fill the available space

        self.deck_a = None
        self.deck_b = None
        self.xfade = None
        self._decks_built = False
        self._hot_cues: dict[str, dict[int, float]] = {}
        self._goal = "hold"                  # what the DJ wants: planner.GOALS

    _VOTE_KEY_SEQS = ("<KeyPress-f>", "<KeyPress-d>", "<KeyPress-x>")

    def on_show(self):
        # Defer DB load so the page paints first
        self.after_idle(lambda: threading.Thread(
            target=self._load_thread, daemon=True).start())
        threading.Thread(target=self._read_hot_cues, daemon=True,
                         name="hot-cues").start()
        # Build the dual decks lazily — they're heavy (~26 CTk widgets total)
        if not self._decks_built:
            self.after_idle(self._build_decks)
        self._bind_vote_keys()

    def _read_hot_cues(self):
        """Rekordbox takes seconds to open: once per visit, off the page."""
        self._hot_cues = rekordbox_bridge.hot_cues()

    def on_hide(self):
        # Stop both decks when the user navigates away — otherwise audio
        # keeps playing in the background which is jarring.
        try:
            player.stop("A")
            player.stop("B")
            threading.Thread(target=player.release, daemon=True).start()
        except Exception as e:
            log_error("mixer: stopping the decks failed", e)
        self._unbind_vote_keys()

    def _bind_vote_keys(self):
        """F = 👍, D = 👎, X = clear — active only while the Mixer page
        is shown; ignored when the focus is in a text entry."""
        if self._key_binds:
            return
        top = self.winfo_toplevel()
        self._key_binds = [
            top.bind(seq, lambda e, v=val: self._vote_key(e, v), add="+")
            for seq, val in zip(self._VOTE_KEY_SEQS, (1, -1, 0))
        ]

    def _unbind_vote_keys(self):
        top = self.winfo_toplevel()
        for seq, fid in zip(self._VOTE_KEY_SEQS, self._key_binds):
            try:
                top.unbind(seq, fid)
            except Exception:
                pass
        self._key_binds = []

    def _vote_key(self, event, value: int):
        try:
            cls = event.widget.winfo_class()
        except Exception:
            cls = ""
        if cls in ("Entry", "TEntry", "Text", "TCombobox"):
            return
        if not self._selected or not self._b_track:
            return
        self._vote(value)

    def _build_decks(self):
        if self._decks_built:
            return
        # Two equal halves, whatever the titles say.
        halves = ctk.CTkFrame(self.decks_row, fg_color="transparent")
        halves.pack(fill="both", expand=True)
        halves.grid_columnconfigure((0, 1), weight=1, uniform="deck")
        halves.grid_rowconfigure(0, weight=1)
        deck_a_col = ctk.CTkFrame(halves, fg_color="transparent")
        deck_a_col.grid(row=0, column=0, sticky="nsew", padx=(8, 4), pady=8)
        ctk.CTkLabel(deck_a_col, text="Deck A · current",
                     font=font(11, "bold"),
                     text_color=COLORS["accent"]
                     ).pack(anchor="w", padx=4)
        self.deck_a = DeckWidget(
            deck_a_col, deck="A",
            on_cues_changed=lambda cues: self._save_cues(self._selected, cues))
        self.deck_a.pack(fill="x", padx=2, pady=(2, 0))

        deck_b_col = ctk.CTkFrame(halves, fg_color="transparent")
        deck_b_col.grid(row=0, column=1, sticky="nsew", padx=(4, 8), pady=8)
        # Header row: "Deck B · next" label + Sync to A button + status
        b_head = ctk.CTkFrame(deck_b_col, fg_color="transparent")
        b_head.pack(fill="x", padx=4)
        self.b_title = ctk.CTkLabel(b_head, text="Deck B · next",
                                    font=font(11, "bold"),
                                    text_color=COLORS["accent2"])
        self.b_title.pack(side="left")
        self.sync_btn = ctk.CTkButton(
            b_head,
            text="SYNC",
            width=90, height=24,
            font=font(11, "bold"),
            fg_color=COLORS["bg_input"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            command=self._toggle_sync,
            state="disabled")
        self.sync_btn.pack(side="right")
        self.promote_btn = ctk.CTkButton(
            b_head, text="←  Passer sur A", width=120, height=24,
            font=font(11, "bold"),
            fg_color=COLORS["bg_input"], hover_color=COLORS["accent_hover"],
            text_color=COLORS["text"],
            command=self._promote_b, state="disabled")
        self.promote_btn.pack(side="right", padx=(0, 6))
        attach_tooltip(self.promote_btn,
                       "Le morceau du deck B devient le morceau en cours, "
                       "sans couper le son, et les suggestions repartent "
                       "de lui")
        self.sync_status = ctk.CTkLabel(
            b_head, text="", font=font(10),
            text_color=COLORS["text_dim"])
        self.sync_status.pack(side="right", padx=8)

        self.deck_b = DeckWidget(
            deck_b_col, deck="B",
            on_cues_changed=lambda cues: self._save_cues(self._b_track, cues))
        self.deck_b.pack(fill="x", padx=2, pady=(2, 0))

        # Crossfader
        xfade_row = ctk.CTkFrame(self.decks_row, fg_color="transparent")
        xfade_row.pack(side="bottom", fill="x", padx=12, pady=(0, 8),
                       before=halves)
        ctk.CTkLabel(xfade_row, text="A", font=font(12, "bold"),
                     text_color=COLORS["accent"]
                     ).pack(side="left", padx=(0, 6))
        self._build_plan_row(halves)
        self.xfade_var = ctk.DoubleVar(value=0.5)
        player.crossfade(0.5)
        self.xfade = ctk.CTkSlider(
            xfade_row, from_=0, to=1, variable=self.xfade_var,
            command=lambda v: player.crossfade(float(v)),
            progress_color=COLORS["accent2"])
        self.xfade.pack(side="left", fill="x", expand=True, padx=4)
        ctk.CTkLabel(xfade_row, text="B", font=font(12, "bold"),
                     text_color=COLORS["accent2"]
                     ).pack(side="right", padx=(6, 0))
        self._decks_built = True
        for deck in (self.deck_a, self.deck_b):
            deck.cue_strip.bind(
                "<Configure>", lambda _e: self.after_idle(self._fit_decks))
        self._fit_decks()
        # Update sync indicator periodically
        self.after(500, self._refresh_sync_indicator)

    def _load_thread(self):
        try:
            tracks = all_tracks(get_connection())
        except Exception as e:
            log_error("mixer.load failed", e)
            tracks = []
        self.after(0, lambda t=tracks: self._on_loaded(t))
        try:
            from app.engine import recommender
            recommender.get(get_connection())    # ready before the first click
        except Exception as e:
            log_error("recommender preload failed", e)

    def _on_loaded(self, tracks: list[dict]):
        self._tracks = tracks
        self._filtered = tracks
        self._render_lib_table(tracks)

    def _render_lib_table(self, tracks: list[dict]):
        rows = [
            ((t["title"] or "?")[:60],
             f"{(t['bpm'] or 0):.0f}",
             t["camelot"] or "?")
            for t in tracks
        ]
        self.lib_table.set_rows(rows)

    def _filter_tracks(self):
        q = self.search_entry.get().strip().lower()
        if not q:
            self._filtered = self._tracks
        else:
            self._filtered = [t for t in self._tracks
                              if q in (t["title"] or "").lower()]
        self._render_lib_table(self._filtered)

    def _select_track(self, row: tuple):
        # Find the track dict matching the row by title prefix (it's
        # what the FastList knows). The list is small enough to scan.
        title_shown = row[0]
        # Take the first track whose displayed title matches
        match = next(
            (t for t in self._filtered
             if (t["title"] or "?")[:60] == title_shown),
            None,
        )
        if not match:
            return
        self._played = []           # a hand-picked track starts a new chain
        # Load the selected track on Deck A — make sure the lazy deck
        # is built first (in case the user clicks before idle has fired)
        if not self._decks_built:
            self._build_decks()
        self.deck_a.load_track(match)
        self._suggest_from(match)

    def _build_criteria(self, parent):
        """Switches for what the suggestions are based on."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=12, pady=(0, 6))
        self._criteria_label = ctk.CTkLabel(
            row, text="Basé sur", font=font(11),
            text_color=COLORS["text_dim"])
        self._criteria_label.pack(side="left", padx=(0, 6))
        self._criteria = set(load_config()["suggestion_criteria"])
        self._criteria_btns = {}
        for key, (name, hint) in _CRITERIA_LABELS.items():
            button = ctk.CTkButton(
                row, text=name, height=24, width=70, corner_radius=12,
                font=font(11, "bold"),
                command=lambda k=key: self._toggle_criterion(k))
            button.pack(side="left", padx=2)
            attach_tooltip(button, hint)
            self._criteria_btns[key] = button
        self._paint_criteria()

    def _paint_criteria(self):
        for key, button in self._criteria_btns.items():
            on = key in self._criteria
            button.configure(
                fg_color=COLORS["accent"] if on else COLORS["bg_input"],
                text_color=COLORS["bg_dark"] if on else COLORS["text_dim"])

    def _toggle_criterion(self, key: str):
        """At least one stays on: nothing selected would mean nothing to
        rank by."""
        chosen = self._criteria ^ {key}
        if not chosen:
            return
        self._criteria = chosen
        self._paint_criteria()
        save_config({**load_config(), "suggestion_criteria": sorted(chosen)})
        if self._selected:
            # A new combination is learned once, which takes a few seconds.
            self._criteria_label.configure(text="Calcul…",
                                           text_color=COLORS["accent"])
            self._suggest_from(self._selected)

    def _promote_b(self):
        """Deck B's track becomes the current one and the search goes on
        from it. The sound never stops."""
        if not self._b_track:
            return
        track = self._b_track
        if self._selected:
            self._played = [*self._played, self._selected]
        volume = float(self.deck_b.vol_var.get())
        player.hand_over("B", "A")
        self.deck_b.clear()
        self.b_title.configure(text="Deck B · next")
        self._b_track = None
        self.deck_a.take_over(track, volume)
        # The track changed side: mirror the crossfader to stay as loud.
        self.xfade_var.set(1.0 - float(self.xfade_var.get()))
        player.crossfade(float(self.xfade_var.get()))
        for button in (self.sync_btn, self.promote_btn):
            button.configure(state="disabled")
        self._suggest_from(track)
        self._refresh_feedback_state()
        self._show_plan()

    def _suggest_from(self, match: dict):
        """Make `match` the current track and look for what follows it."""
        self._selected = match
        chain = (f"  |  {len(self._played) + 1}e morceau du set"
                 if self._played else "")
        self.selected_label.configure(
            text=f"{match['title']}  —  {(match['bpm'] or 0):.0f} BPM  |  "
                 f"{match['key']}  ({match['camelot']})  |  "
                 f"{_feel(match)}{chain}",
            text_color=COLORS["text"])
        # Compute transitions off the UI thread — O(N) over the library
        threading.Thread(
            target=self._tx_thread, args=(match,), daemon=True).start()

    def _tx_thread(self, track: dict):
        criteria, goal = frozenset(self._criteria), self._goal
        try:
            transitions = find_transitions(get_connection(), track, limit=20,
                                           played=self._played,
                                           criteria=criteria, goal=goal)
        except Exception as e:
            log_error("find_transitions failed", e)
            transitions = []
        verdicts: dict[str, tuple[str, float | None]] = {}
        for t, _s in transitions:
            if "why" in t:
                continue            # learned ranking: it explains itself
            try:
                bd = transition_score_breakdown(track, t)
                verdicts[t["path"]] = (bd["l4_verdict"], bd["l4_delta"])
            except Exception:
                verdicts[t["path"]] = ("absent", None)
        # A newer choice of track or criteria makes this answer obsolete.
        self.after(0, lambda: self._selected is track
                   and (criteria, goal) == (self._criteria, self._goal)
                   and self._render_transitions(transitions, verdicts))

    def _show_reasons(self, match: dict, score: float):
        """Why the model trained on the DJ's sets proposes this track."""
        from app.ui.helpers import info
        reasons = match["why"].replace(" · ", "\n•  ")
        info("Pourquoi ce morceau",
             f"{(self._selected.get('title') or '?')[:60]}\n"
             f"→  {(match.get('title') or '?')[:60]}\n\n"
             f"•  {reasons or 'proche de tes habitudes'}\n\n"
             + (f"Score {score:.0f} : mieux que {score:.0f} % des "
                "enchaînements que tu as vraiment joués dans Rekordbox."
                if self._goal == "hold" else
                f"Score {score:.0f} : tes habitudes, corrigées par ce que tu "
                "veux faire de la salle."))

    def _show_breakdown(self, row: tuple):
        """Modal popup explaining how this transition scored what it
        scored. Helps the user trust the AI's choices (or not)."""
        if not self._selected:
            return
        title_shown = row[1] if len(row) > 1 else ""
        match = next(
            (t for (t, _s) in self._transitions
             if (t["title"] or "?")[:60] == title_shown),
            None)
        if not match:
            return
        if "why" in match:
            self._show_reasons(match, float(row[0]))
            return
        bd = transition_score_breakdown(self._selected, match)

        win = ctk.CTkToplevel(self)
        win.title("Score de transition — détail")
        win.configure(fg_color=COLORS["bg_dark"])
        win.transient(self.winfo_toplevel())
        from app.ui.helpers import center_modal
        center_modal(win, self, rel_w=0.45, rel_h=0.6,
                     min_w=480, min_h=420, max_w=680, max_h=640)
        try:
            win.grab_set()
        except Exception:
            pass

        ctk.CTkLabel(
            win, text=f"Score total : {bd['total']}/100",
            font=font(20, "bold"),
            text_color=COLORS["accent"]).pack(anchor="w", padx=20,
                                                pady=(20, 4))
        ctk.CTkLabel(
            win,
            text=f"{(self._selected.get('title') or '?')[:40]}  →  "
                 f"{(match.get('title') or '?')[:40]}",
            font=font(11), text_color=COLORS["text_dim"]
        ).pack(anchor="w", padx=20, pady=(0, 4))

        verdict = bd.get("l4_verdict", "absent")
        delta = bd.get("l4_delta")
        if verdict == "dispute":
            v_txt = (f"⚠ L4 conteste l'heuristique : {delta:+.1f} pts "
                     f"(heuristique {bd.get('heuristic_total', 0):.0f}/100)")
            v_col = COLORS["warning"]
        elif verdict == "agree":
            v_txt = f"L4 renforce l'heuristique ({delta:+.1f} pts)"
            v_col = COLORS["success"]
        elif verdict == "neutral":
            v_txt = f"L4 neutre ({delta:+.1f} pts)"
            v_col = COLORS["text_dim"]
        else:
            v_txt = "L4 absent — modèle non entraîné"
            v_col = COLORS["text_dim"]
        ctk.CTkLabel(
            win, text=v_txt, font=font(11, "bold"), text_color=v_col
        ).pack(anchor="w", padx=20, pady=(0, 10))

        body = ctk.CTkFrame(win, fg_color=COLORS["bg_card"],
                             corner_radius=8)
        body.pack(fill="both", expand=True, padx=20, pady=(0, 12))

        for axis, color in [("key", COLORS["accent"]),
                              ("bpm", COLORS["warning"]),
                              ("energy", COLORS["success"]),
                              ("audio", COLORS["accent2"])]:
            d = bd[axis]
            row_f = ctk.CTkFrame(body, fg_color="transparent")
            row_f.pack(fill="x", padx=12, pady=4)
            ctk.CTkLabel(
                row_f, text=axis.upper(), width=70, anchor="w",
                font=font(11, "bold"), text_color=color
            ).pack(side="left")
            ctk.CTkLabel(
                row_f, text=f"{d['score']:5.1f}", width=50,
                font=font(11), text_color=COLORS["text"]
            ).pack(side="left")
            ctk.CTkLabel(
                row_f, text=f"× {d['weight']:.2f} = "
                            f"{d['score'] * d['weight']:5.1f}",
                width=110, font=font(10),
                text_color=COLORS["text_dim"]
            ).pack(side="left")
            ctk.CTkLabel(
                row_f, text=d["label"][:32], anchor="w",
                font=font(10), text_color=COLORS["text_dim"]
            ).pack(side="left", padx=(8, 0), fill="x", expand=True)

        # Bonuses + penalties
        ctk.CTkFrame(body, fg_color=COLORS["bg_input"], height=1
                      ).pack(fill="x", padx=12, pady=(8, 4))
        for label, val, sign_color, extra in [
            ("Genre bonus",     bd["genre_bonus"], COLORS["success"], ""),
            ("Rating modifier", bd["rating_mod"],  COLORS["warning"], ""),
            ("Same artist pen", bd["same_artist"], COLORS["error"],   ""),
            ("Co-occurrence",   bd["cooc_bonus"],  COLORS["accent2"], ""),
            ("L4 Siamese",      bd.get("model_bonus", 0.0),
                                COLORS["accent"],
                                bd.get("model_label", "")),
            ("Feedback 👍/👎",   bd.get("feedback", 0.0),
                                COLORS["success"]
                                if bd.get("feedback", 0) >= 0
                                else COLORS["error"], ""),
        ]:
            if val == 0:
                continue
            sign = "+" if val > 0 else ""
            text = f"{label:18s}  {sign}{val:.1f}"
            if extra:
                text += f"    {extra}"
            ctk.CTkLabel(
                body, text=text,
                font=font(11), text_color=sign_color, anchor="w",
                justify="left"
            ).pack(anchor="w", padx=12, pady=2)

        ctk.CTkButton(
            win, text="Fermer", width=100, height=32,
            fg_color=COLORS["bg_card"], hover_color=COLORS["bg_input"],
            text_color=COLORS["text"],
            command=win.destroy
        ).pack(pady=(0, 16))

    def _load_b(self, row: tuple):
        """Load the chosen transition target on Deck B for crossfade test."""
        # Score column at index 0, title at index 1
        title_shown = row[1] if len(row) > 1 else ""
        # Find the transition whose track title matches
        match = next(
            (t for (t, _s) in self._transitions
             if (t["title"] or "?")[:60] == title_shown),
            None,
        )
        if match:
            self._set_deck_b(match)

    def _set_deck_b(self, match: dict):
        """Load a transition target on Deck B (from the list or the
        doubt panel) and refresh sync + feedback state."""
        if not self._decks_built:
            self._build_decks()
        self.deck_b.load_track(match)
        self._b_track = match
        self.b_title.configure(text=f"Deck B · {_feel(match)}")
        for button in (self.sync_btn, self.promote_btn):
            button.configure(state="normal")
        self._refresh_feedback_state()
        self._show_plan()

    def _vote(self, value: int) -> None:
        """Persist a 👍 / 👎 / clear on the currently-loaded (A, B) pair
        and re-score the transitions list so the change is visible
        immediately. ``value`` is +1, -1 or 0 (clear)."""
        if not self._selected or not self._b_track:
            return
        path_a = self._selected.get("path") or ""
        path_b = self._b_track.get("path") or ""
        if not path_a or not path_b:
            return
        try:
            from app.engine.feedback import record as _fb_record
            _fb_record(path_a, path_b, value, source="mixer")
        except Exception as e:
            log_error("feedback.record failed", e)
            return
        self._refresh_feedback_state()
        # Re-rank transitions to reflect the new score modifier — runs
        # off-thread because find_transitions is O(N) over the library.
        if self._selected:
            threading.Thread(
                target=self._tx_thread, args=(self._selected,),
                daemon=True).start()

    def _refresh_feedback_state(self) -> None:
        """Update the feedback row's label + button states based on the
        currently-loaded (Deck A, Deck B) pair."""
        if not self._selected or not self._b_track:
            self._fb_status.configure(
                text="Sélectionne une transition pour la noter",
                text_color=COLORS["text_dim"])
            for b in (self._fb_like_btn, self._fb_dislike_btn,
                       self._fb_clear_btn):
                try:
                    b.configure(state="disabled")
                except Exception:
                    pass
            return
        try:
            from app.engine.feedback import state as _fb_state
            s = _fb_state(self._selected.get("path") or "",
                           self._b_track.get("path") or "")
        except Exception:
            s = 0
        # Enable the three voting buttons
        for b in (self._fb_like_btn, self._fb_dislike_btn,
                   self._fb_clear_btn):
            try:
                b.configure(state="normal")
            except Exception:
                pass
        # Status label reflects current vote (and which button is "active")
        if s > 0:
            self._fb_status.configure(
                text="👍 Aimé — bonus +12 appliqué",
                text_color=COLORS["success"])
            self._fb_like_btn.configure(fg_color=COLORS["success"])
            self._fb_dislike_btn.configure(fg_color=COLORS["bg_card"])
        elif s < 0:
            self._fb_status.configure(
                text="👎 Pénalisée — score –25",
                text_color=COLORS["error"])
            self._fb_like_btn.configure(fg_color=COLORS["bg_card"])
            self._fb_dislike_btn.configure(fg_color=COLORS["error"])
        else:
            self._fb_status.configure(
                text="Note cette transition (👍 / 👎)",
                text_color=COLORS["text_dim"])
            self._fb_like_btn.configure(fg_color=COLORS["bg_card"])
            self._fb_dislike_btn.configure(fg_color=COLORS["bg_card"])

    def _build_plan_row(self, above):
        """What the planner advises for the two loaded tracks."""
        row = ctk.CTkFrame(self.decks_row, fg_color="transparent")
        row.pack(side="bottom", fill="x", padx=12, pady=(0, 6), before=above)
        self._goal_menu = ctk.CTkOptionMenu(
            row, values=list(planner.GOAL_NAMES), width=150, height=26,
            font=font(11, "bold"), fg_color=COLORS["bg_input"],
            button_color=COLORS["accent"], text_color=COLORS["text"],
            dropdown_fg_color=COLORS["bg_card"],
            command=self._choose_goal)
        self._goal_menu.set(next(iter(planner.GOAL_NAMES)))
        self._goal_menu.pack(side="left", padx=(0, 10))
        self._plan_label = ctk.CTkLabel(
            row, text="", font=font(11), anchor="w", justify="left",
            text_color=COLORS["text"],
            height=54)       # three lines from the start: nothing ever moves
        self._plan_label.pack(side="left", fill="x", expand=True)
        # Long steps go to the next line; CTk wants the width unscaled.
        row.bind("<Configure>", lambda e: self._plan_label.configure(
            wraplength=max(300, int(e.width / self._get_widget_scaling())
                           - 180)))
        attach_tooltip(self._goal_menu, "Où veux-tu emmener la salle ?")

    def _choose_goal(self, name: str):
        """The wish changes which tracks are proposed, and how to bring in
        the one already loaded."""
        self._goal = planner.GOAL_NAMES[name]
        self._show_plan()
        if self._selected:
            self._criteria_label.configure(text="Calcul…",
                                           text_color=COLORS["accent"])
            self._suggest_from(self._selected)

    def _show_plan(self):
        """One line for the best plan, its gestures underneath."""
        if not self._selected or not self._b_track:
            self._plan_label.configure(text="")
            return
        found = planner.plans(self._selected, self._b_track,
                              self._goal,
                              now=player.position("A"), limit=1,
                              cues=self._hot_cues.get(rekordbox_bridge
                                  ._norm_path(self._b_track["path"])))
        if not found:
            self._plan_label.configure(
                text="Pas de plan sûr : tempos trop éloignés, ou plus assez "
                     "de temps sur A")
            return
        plan = found[0]
        verb = planner.leave_verb(plan)
        leave = {"sortir": "sortir de A", "boucler": "boucler A"}.get(
            verb, verb)
        doubt = [name for name, track in (("A", self._selected),
                                          ("B", self._b_track))
                 if grids.is_suspect(track)]
        self._plan_label.configure(text=(
            (f"⚠ {' et '.join(doubt)} : {grids.WARNING} · " if doubt else "")
            + f"{plan.technique.capitalize()} · {leave} à "
            f"{_clock(plan.leave_at)} · entrer dans B à "
            f"{_clock(plan.enter_at)} ({plan.enters_on}) — {plan.why}\n"
            + "  ›  ".join(plan.steps)))

    def _fit_decks(self):
        """Give the deck pane the height its content needs on this display.
        A fixed height cut rows off at 125 % scaling, or when a fifth cue
        starts a second row."""
        self.update_idletasks()
        needed = self._bottom_pane.winfo_reqheight()
        if needed != self._pane_height:
            self._pane_height = needed
            self._main_pane.paneconfigure(self._bottom_pane, height=needed,
                                          minsize=needed)

    def _save_cues(self, track: dict | None, cues: list[dict]):
        """Keep the cues in the library, and in the row already loaded so
        they are still there when the track is picked again."""
        if not track:
            return
        set_cue_points(get_connection(), track["path"], cues)
        saved = json.dumps(cues, ensure_ascii=False)
        for known in [track, *(t for t in self._tracks
                               if t["path"] == track["path"])]:
            known["cue_points"] = saved

    def _toggle_sync(self):
        """Lock Deck B's tempo and beats onto Deck A, or release it."""
        if player.synced_bpm("B"):
            player.unsync("B")
            self._show_sync_state()
            return
        if not self._selected:
            self.sync_status.configure(
                text="charge d'abord un morceau sur Deck A",
                text_color=COLORS["warning"])
            return
        path_a, path_b = self._selected["path"], self._b_track["path"]
        self._syncing = True
        self.sync_btn.configure(state="disabled")
        self.sync_status.configure(text="calage sur A…",
                                   text_color=COLORS["accent"])

        def work():
            try:
                ok = (player.load("A", path_a) and player.load("B", path_b)
                      and player.sync("B", "A"))
            except Exception as e:
                log_error("sync failed", e)
                ok = False
            self.after(0, lambda: self._after_sync(ok))

        threading.Thread(target=work, daemon=True, name="sync").start()

    def _after_sync(self, ok: bool):
        self._syncing = False
        self.sync_btn.configure(state="normal")
        self._show_sync_state()
        if not ok:
            self.sync_status.configure(
                text="Sync impossible : pas de tempo détecté",
                text_color=COLORS["error"])

    def _show_sync_state(self):
        """Green while locked, otherwise the tempo gap."""
        bpm = player.synced_bpm("B")
        self.sync_btn.configure(
            fg_color=COLORS["success"] if bpm else COLORS["bg_input"],
            text_color=COLORS["bg_dark"] if bpm else COLORS["text"])
        if bpm:
            self.sync_status.configure(text=f"✓ calé sur A · {bpm:.1f} BPM",
                                       text_color=COLORS["success"])
            return
        a_bpm = float((self._selected or {}).get("bpm") or 0)
        b_bpm = float((self._b_track or {}).get("bpm") or 0)
        gap = b_bpm - a_bpm
        self.sync_status.configure(
            text=f"écart {gap:+.1f} BPM" if a_bpm and b_bpm else "",
            text_color=COLORS["text_dim"])

    def _refresh_sync_indicator(self):
        """Loading another track on Deck A releases the lock: keep the
        button honest."""
        locked = bool(player.synced_bpm("B"))
        pair = (locked, (self._selected or {}).get("path"),
                (self._b_track or {}).get("path"))
        if not self._syncing and pair != self._sync_shown:
            self._sync_shown = pair
            self._show_sync_state()
        self.after(500, self._refresh_sync_indicator)

    def _render_transitions(self, transitions: list[tuple[dict, float]],
                            verdicts: dict | None = None):
        # Cache for _load_b so we don't have to re-query the DB
        self._criteria_label.configure(text="Basé sur",
                                       text_color=COLORS["text_dim"])
        self._transitions = list(transitions)
        self._tx_verdicts = dict(verdicts or {})
        rows = []
        tags = []
        for t, score in transitions:
            v, delta = self._tx_verdicts.get(t["path"], ("absent", None))
            l4_cell = t.get("why", "")
            if v == "dispute" and delta is not None:
                l4_cell = f"{'▲' if delta > 0 else '▼'} {delta:+.0f}"
            rows.append((
                f"{score:.0f}",
                (t["title"] or "?")[:60],
                f"{(t['bpm'] or 0):.0f}",
                t["camelot"] or "?",
                l4_cell,
            ))
            # Learned scores compare with the DJ's real transitions, whose
            # middle is 50; the hand-written ones are plain marks out of 100.
            good, fair = (50, 20) if "why" in t else (80, 50)
            if score >= good:
                tags.append(("ok",))
            elif score >= fair:
                tags.append(("warn",))
            else:
                tags.append(("err",))
        self.tx_table.set_rows(rows, row_tags=tags)
        self._update_doubt_panel()

    def _update_doubt_panel(self):
        """Surface the top disputed transitions (L4 vs heuristic) as
        one-click vote targets — the highest-value feedback labels."""
        for w in self._doubt_frame.winfo_children():
            w.destroy()
        disputes = []
        for t, _s in self._transitions:
            v, delta = self._tx_verdicts.get(t["path"], ("absent", None))
            if v == "dispute" and delta is not None:
                disputes.append((t, delta))
        if not disputes:
            self._doubt_frame.pack_forget()
            return
        ctk.CTkLabel(
            self._doubt_frame, text="🤔 L4 doute — tranche :",
            font=font(10, "bold"),
            text_color=COLORS["warning"]).pack(side="left", padx=(0, 6))
        for t, delta in disputes[:3]:
            arrow = "▲" if delta > 0 else "▼"
            ctk.CTkButton(
                self._doubt_frame,
                text=f"{arrow} {(t['title'] or '?')[:22]} ({delta:+.0f})",
                height=22, font=font(9),
                fg_color=COLORS["bg_input"],
                hover_color=COLORS["bg_card"],
                text_color=COLORS["text"],
                command=lambda m=t: self._set_deck_b(m)
            ).pack(side="left", padx=2)
        self._doubt_frame.pack(side="bottom", fill="x", padx=12,
                                pady=(0, 2))
