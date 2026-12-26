"""Everything drawn on the terminal: prompts, headers, tables and bars."""
import sys

import questionary
from rich import box
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .profiles import ProfileError

console = Console(highlight=False)
ACCENT = "#2fbf71"
BAR_WIDTH = 16

STYLE = questionary.Style([
    ("qmark", f"fg:{ACCENT} bold"),
    ("question", "bold"),
    ("pointer", f"fg:{ACCENT} bold"),
    ("highlighted", f"fg:{ACCENT} bold"),
    ("answer", f"fg:{ACCENT}"),
    ("instruction", "fg:#808080"),
    ("separator", "fg:#808080"),
    ("on", f"fg:{ACCENT}"),
    ("off", "fg:#808080"),
])


# --- Prompts ----------------------------------------------------------------

def _run(question):
    if not sys.stdin.isatty():
        raise ProfileError("os menus precisam de um terminal; use 'play <mapping>' ou 'list'")
    return question.unsafe_ask()


def select(title, options, default=None):
    """Arrow-key list of (value, label). A None value is a section heading.

    A label is a text, or a list of (style, text) pieces.
    """
    choices = []
    selected = None
    # questionary treats a value of None as "use the title", so go by position.
    for index, (value, label) in enumerate(options):
        if value is None:
            choices.append(questionary.Separator(f"\n  {label}"))
            continue
        choice = questionary.Choice(label, value=index)
        if default is not None and value == default:
            selected = choice
        choices.append(choice)
    index = _run(questionary.select(
        title, choices=choices, default=selected, style=STYLE, qmark="♪", pointer="❯",
        instruction="(↑ ↓ e Enter)"))
    return options[index][0]


def text(title, default="", validate=None):
    return _run(questionary.text(title, default=default, validate=validate,
                                 style=STYLE, qmark="♪")).strip()


def confirm(title, default=False):
    # questionary.confirm only takes y/n.
    return select(title, [(True, "Sim"), (False, "Não")], default=default)


def pause():
    _run(questionary.press_any_key_to_continue("Aperte qualquer tecla pra voltar", style=STYLE))


def waiting(message, hint):
    line = Text.assemble((message, "bold"), (f"   {hint}", "dim"))
    return console.status(line, spinner_style=ACCENT)


# --- Drawing ----------------------------------------------------------------

def percent(done, total):
    return round(100 * done / total) if total else 0


def bar(done, total, width=BAR_WIDTH):
    """Return the filled and empty parts of a progress bar."""
    filled = round(width * done / total) if total else 0
    return "█" * filled, "░" * (width - filled)


def bar_pieces(done, total):
    filled, empty = bar(done, total)
    return [("class:on", filled), ("class:off", empty), ("", f" {percent(done, total):>3}%")]


def short_progress(done, total):
    filled, empty = bar(done, total)
    return Text.assemble((filled, ACCENT), (empty, "dim"), f" {percent(done, total):>3}%  {done}/{total}")


def header(title, *lines):
    """Clear the screen and show a title box."""
    console.clear()
    body = Text(title, style="bold")
    for line in lines:
        body.append("\n")
        body.append_text(line if isinstance(line, Text) else Text(line, style="dim"))
    console.print(Panel(body, title=f"[bold {ACCENT}]♪ MIDI Game Controller[/]", title_align="left",
                        border_style=ACCENT, box=box.ROUNDED, padding=(0, 2), expand=False))
    console.print()


def progress_line(done, total, what):
    filled, empty = bar(done, total, 24)
    return Text.assemble((filled, ACCENT), (empty, "dim"), (f" {percent(done, total)}%", "bold"),
                         (f"  {done} de {total} {what}", "dim"))


def table(title, columns):
    result = Table(title=title, title_justify="left", title_style="bold", box=box.SIMPLE_HEAD,
                   header_style=ACCENT)
    for column in columns:
        result.add_column(column)
    return result


def success(message):
    console.print(f"[{ACCENT}]✓[/] ", end="")
    console.print(message, markup=False)


def warn(message):
    console.print("[yellow]![/] ", end="")
    console.print(message, markup=False)
