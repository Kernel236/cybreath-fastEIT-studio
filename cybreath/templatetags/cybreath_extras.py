"""Template filters of the app: {% load cybreath_extras %} in a template."""

import math

from django import template

register = template.Library()

# The keys of the tables of fastEIT: text typed by the users, even when it looks like a number (patient "007").
KEYS = {"patient_id", "label", "phase"}


@register.filter
def cell(value, column):
    """A cell of a table of fastEIT written for reading: a number with 3 decimals at most and no trailing zeros
    ("63.959999999999994" -> "63.96", "450.0" -> "450"); a key, a text and an empty cell as they are. The file keeps
    every digit: this is only how the page shows it."""
    if column in KEYS or value == "":
        return value
    try:
        number = float(value)
    except ValueError:
        return value
    if not math.isfinite(number):
        return value
    text = f"{number:.3f}".rstrip("0").rstrip(".")
    return "0" if text == "-0" else text
