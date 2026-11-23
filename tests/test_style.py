"""The style of the app stays one: the colours, the sizes of the text and the radii of app.css have a name, declared
once in :root (its comments say what each is for), and the rules use only those names. A page written later reuses
them instead of adding a value by hand; when this test fails, the CSS is corrected, not the test."""

import re
from pathlib import Path

CSS = Path(__file__).parent.parent / "cybreath" / "static" / "cybreath" / "app.css"

# Values written by hand on purpose, each with its reason.
FONT_SIZES = {
    "1.2em",  # the sign of a breath in the legend: as big as the text around it, wherever it is
}
RADII = {
    "50%",  # a circle (the dot of a phase that needs work)
}


def rules():
    """app.css without its comments, and without :root (where the names are declared)."""
    text = re.sub(r"/\*.*?\*/", "", CSS.read_text(), flags=re.S)
    return re.sub(r":root\s*\{[^}]*\}", "", text, count=1)


def values(property_name):
    """Every value of a property in the rules, once."""
    return set(re.findall(rf"(?<![-\w]){property_name}:\s*([^;}}]+)", rules()))


def test_no_colour_is_written_outside_root():
    colours = re.findall(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?)\(", rules())

    assert colours == []


def test_the_sizes_of_the_text_are_named():
    by_hand = {v.strip() for v in values("font-size") if not v.strip().startswith("var(--")}

    assert by_hand <= FONT_SIZES


def test_the_radii_are_named():
    by_hand = {v.strip() for v in values("border-radius") if not v.strip().startswith("var(--")}

    assert by_hand <= RADII


# The only gradients: the halo of the first screen of the landing and of the login, and the hatching of an exclusion.
GRADIENTS = {
    "radial-gradient(ellipse at 50% 35%, var(--used-faint) 0, var(--paper) 62%)",
    "radial-gradient(ellipse at 50% 30%, var(--used-faint) 0, var(--paper) 62%)",
    "repeating-linear-gradient(45deg, var(--excluded) 0 3px, transparent 3px 6px)",
}


def test_no_gradient_but_the_halos_and_the_hatching():
    found = set(re.findall(r"(?:repeating-)?(?:radial|linear)-gradient\([^;]*\)", rules()))

    assert found <= GRADIENTS


def test_the_only_shadows_draw_borders():
    shadows = {v.strip() for v in values("box-shadow")}

    assert all(shadow.startswith("inset ") for shadow in shadows), shadows
