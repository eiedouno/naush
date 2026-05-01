"""Color theme for naush."""

from __future__ import annotations

from prompt_toolkit.styles import Style


def naush_style() -> Style:
    return Style.from_dict({
        # Command-word validation overlay.
        "command.valid":   "#9ece6a bold",
        "command.invalid": "#f7768e bold",

        # Quotes
        "quote.open":   "#f7768e",
        "quote.closed": "#7aa2f7",

        # Bottom prompt.
        "prompt":         "#7aa2f7 bold",
        "prompt.cwd":     "#7dcfff",
        "prompt.error":   "#f7768e bold",
        "prompt.exit":    "#f7768e",
        "separator":      "#3b4261",

        # Top dashboard.
        "dashboard.header":       "bg:#1a1b26 #c0caf5",
        "dashboard.user":         "bg:#1a1b26 #9ece6a bold",
        "dashboard.at":           "bg:#1a1b26 #565f89",
        "dashboard.host":         "bg:#1a1b26 #7aa2f7 bold",
        "dashboard.cwd":          "bg:#1a1b26 #e0af68",
        "dashboard.time":         "bg:#1a1b26 #565f89",
        "dashboard.welcome":      "#c0caf5",
        "dashboard.welcome.dim":  "#565f89 italic",
        "dashboard.section":      "#bb9af7 bold",
        "dashboard.cmd":          "#c0caf5",
        "dashboard.cmd.ok":       "#9ece6a",
        "dashboard.cmd.fail":     "#f7768e bold",
        "dashboard.code":         "#565f89",

        # History pane — command headers (legacy, kept for safety).
        "history.cmd.ok":   "#9ece6a bold",
        "history.cmd.fail": "#f7768e bold",

        # History pane — styled command bar.
        "history.cmd.bar":       "bg:#1e2030 #c0caf5",
        "history.cmd.bar.ok":    "bg:#1e2030 #9ece6a bold",
        "history.cmd.bar.fail":  "bg:#1e2030 #f7768e bold",
        "history.cmd.bar.path":  "bg:#1e2030 #565f89 italic",
        "history.cmd.bar.cmd":   "bg:#1e2030 #c0caf5 bold",

        # prompt_toolkit's built-in completion menu classes.
        "completion-menu":                          "bg:#1a1b26 #c0caf5",
        "completion-menu.completion":               "bg:#1a1b26 #c0caf5",
        "completion-menu.completion.current":       "bg:#3b4261 #ffffff bold",
        "completion-menu.meta.completion":          "bg:#1a1b26 #565f89",
        "completion-menu.meta.completion.current":  "bg:#3b4261 #c0caf5",
        "completion-menu.scrollbar.background":     "bg:#1a1b26",
        "completion-menu.scrollbar.button":         "bg:#3b4261",

        # Inline auto-suggestion (history hint).
        "auto-suggestion": "#414868 italic",

        # Floating keybindings help overlay.
        "help.frame":  "bg:#1a1b26 #3b4261",
        "help.key":    "bg:#1a1b26 #7aa2f7 bold",
        "help.desc":   "bg:#1a1b26 #c0caf5",
    })
