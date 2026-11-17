"""The first opening of an installation (lesson 12): the setup code that lets the person who installed it create the
administrator in the browser, at /setup/, while the installation has no user at all.

The code is made when the server starts (manage.py first_run, in the start of the container) and printed in its log:
only who can read the log of the server can use it. Its file keeps only the hash (as a password); the page spends it
once. Twelve letters and digits of 31 (no 0, O, 1, I, L): 59 bits, far too many to guess.
"""

import secrets
from pathlib import Path

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password

ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def code_file():
    """Where the hash of the code is kept: in the folder of the data, which survives a restart of the container."""
    return Path(settings.MEDIA_ROOT) / ".setup_code"


def normalized(code):
    """The code as typed, in capitals, without spaces and dashes: "k7qx 9m2d-t4pa" is K7QX9M2DT4PA."""
    return "".join(code.upper().split()).replace("-", "")


def new_code():
    """A new code: its hash in the file (any older code is gone), the code itself returned, in three groups of four."""
    code = "".join(secrets.choice(ALPHABET) for _ in range(12))
    path = code_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(make_password(code))
    return f"{code[:4]}-{code[4:8]}-{code[8:]}"


def code_matches(code):
    """Whether this is the code of the file (none made yet: never)."""
    try:
        stored = code_file().read_text()
    except FileNotFoundError:
        return False
    return check_password(normalized(code), stored)


def spend_code():
    """Delete the file of the code: True if this call deleted it. Of two people at the same instant, one goes on."""
    try:
        code_file().unlink()
    except FileNotFoundError:
        return False
    return True
