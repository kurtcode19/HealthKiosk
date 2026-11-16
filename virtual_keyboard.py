"""Docked touch keyboard for the kiosk.

Lives inside the kiosk window instead of an external Onboard popup, so it
cannot cover the field being typed and needs no xdotool/gdbus. Tapping a
field selects its layout: letters for text, a pad for numbers. The keyboard
stays up for the whole form and is hidden by Done or a screen change.
"""
import customtkinter as ctk

from config import Config

DESIGN_HEIGHT = 190                    # 480-tall design grid, scaled like the UI
KEYBOARD_HEIGHT = min(210, max(180, round(DESIGN_HEIGHT * Config.SCREEN_HEIGHT / 480)))

FACE = "#ffffff"
SPECIAL = "#e5e5ea"
HOVER = "#d8d8dd"
TEXT = "#1f1f1f"
MUTED = "#5b5b5b"
ACCENT = "#007AFF"

ABC_ROWS = (
    tuple("1234567890"),
    tuple("qwertyuiop"),
    ("a", "s", "d", "f", "g", "h", "j", "k", "l", "⌫"),
    ("⇧", "z", "x", "c", "v", "b", "n", "m", "space"),
)
SYM_ROWS = (
    tuple("1234567890"),
    ("-", "/", ":", ";", "(", ")", "$", "&", "@", '"'),
    ("#", "%", "*", "+", "=", "_", "?", "!", "'", "⌫"),
    ("ABC", ",", ".", "space"),
)
NUM_ROWS = (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"))

WIDE = {"⌫": 2, "⇧": 2, "space": 3, "Clear": 2, "?123": 2, "ABC": 2}


class VirtualKeyboard(ctk.CTkFrame):
    """A phone-style keyboard docked to the bottom of the app window."""

    def __init__(self, master, on_activity=None, on_done=None, on_select=None):
        super().__init__(master, fg_color="#f2f2f7", corner_radius=0,
                         height=KEYBOARD_HEIGHT)
        # Children must not decide the docked height; the app reserves exactly
        # KEYBOARD_HEIGHT above the bottom edge for forms.
        self.pack_propagate(False)
        self.grid_propagate(False)
        self._on_activity = on_activity
        self._on_done = on_done
        self._on_select = on_select
        self._modes = {}              # entry -> "text" | "int" | "decimal"
        self._target = None
        self._mode = "text"
        self._page = "abc"            # "abc" | "sym"
        self._caps = False
        self._visible = False

        bar = ctk.CTkFrame(self, fg_color="transparent")
        bar.pack(fill="x", padx=8, pady=(5, 2))
        self._toggle = ctk.CTkButton(
            bar, text="?123", width=64, height=27, corner_radius=8,
            fg_color=SPECIAL, hover_color=HOVER, text_color=TEXT,
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._toggle_page)
        self._toggle.pack(side="left")
        self._bar_label = ctk.CTkLabel(bar, text="", text_color=MUTED,
                                       font=ctk.CTkFont(size=13))
        self._bar_label.pack(side="left", padx=10)
        ctk.CTkButton(
            bar, text="Done", width=84, height=27, corner_radius=8,
            fg_color=ACCENT, hover_color="#0051D5",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._done).pack(side="right")

        self._body = ctk.CTkFrame(self, fg_color="transparent")
        self._body.pack(fill="both", expand=True, padx=6, pady=(0, 5))

    # ------------------------------------------------------------- wiring

    def attach(self, entry, mode="text"):
        """Register a field's layout; a tap on it shows that keyboard."""
        self._modes[entry] = mode

        def on_tap(_e, widget=entry):
            if self._on_select is not None:
                self._on_select(widget)
            else:
                self.show(widget)

        entry.bind("<Button-1>", on_tap)

    def show(self, entry=None):
        if entry is not None:
            self.select(entry)
        self._render()
        self.pack(side="bottom", fill="x")
        self.lift()
        self._visible = True

    def select(self, entry):
        self._target = entry
        self._mode = self._modes.get(entry, "text")
        if self._mode != "text":
            self._page = "abc"
        self._focus_target()

    def hide(self):
        self._visible = False
        self.pack_forget()

    # ------------------------------------------------------------- drawing

    def _render(self):
        for child in self._body.winfo_children():
            child.destroy()

        if self._mode == "text":
            if self._toggle.winfo_manager() == "":
                self._toggle.pack(side="left", before=self._bar_label)
            self._toggle.configure(text="ABC" if self._page == "sym" else "?123")
            self._bar_label.configure(text="")
            rows = SYM_ROWS if self._page == "sym" else ABC_ROWS
        else:
            if self._toggle.winfo_manager():
                self._toggle.pack_forget()
            self._bar_label.configure(text="Numbers")
            last = ("Clear", "0", "⌫") if self._mode == "int" else (".", "0", "⌫")
            rows = NUM_ROWS + (last,)

        for spec in rows:
            row = ctk.CTkFrame(self._body, fg_color="transparent")
            row.pack(fill="both", expand=True, pady=1)
            row.rowconfigure(0, weight=1)
            for column, token in enumerate(spec):
                weight = 1 if self._mode != "text" else WIDE.get(token, 1)
                row.columnconfigure(column, weight=weight)
                self._key(row, token).grid(row=0, column=column,
                                           sticky="nsew", padx=1)

    def _key(self, parent, token):
        special = token in WIDE or token == "⌫"
        label = token
        if token == "space":
            label = "space"
        elif len(token) == 1 and token.isalpha():
            label = token.upper() if self._caps else token

        highlighted = token == "⇧" and self._caps
        return ctk.CTkButton(
            parent, text=label, width=10, height=22, corner_radius=7,
            fg_color=ACCENT if highlighted else (SPECIAL if special else FACE),
            hover_color="#0051D5" if highlighted else HOVER,
            text_color="#ffffff" if highlighted else TEXT,
            font=ctk.CTkFont(size=17 if len(label) == 1 else 13,
                             weight="bold" if len(label) == 1 else "normal"),
            command=lambda t=token: self._press(t))

    # -------------------------------------------------------------- typing

    def _press(self, token):
        if self._on_activity is not None:
            self._on_activity()
        if self._target is None:
            return
        try:
            if token == "⌫":
                position = self._target.index("insert")
                if position > 0:
                    self._target.delete(position - 1)
            elif token == "space":
                self._target.insert("insert", " ")
            elif token == "⇧":
                self._caps = not self._caps
                self._render()
            elif token in ("?123", "ABC"):
                self._page = "sym" if token == "?123" else "abc"
                self._render()
            elif token == "Clear":
                self._target.delete(0, "end")
            else:
                self._target.insert("insert", token.upper() if self._caps else token)
        except Exception:
            pass  # the field went away with its screen
        self._focus_target()

    def _toggle_page(self):
        self._page = "sym" if self._page == "abc" else "abc"
        self._render()
        self._focus_target()

    def _done(self):
        if self._on_done is not None:
            self._on_done()
        else:
            self.hide()

    def _focus_target(self):
        try:
            if self._target is not None and self._target.winfo_exists():
                self._target.focus_set()
        except Exception:
            pass
