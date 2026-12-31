"""From a file to a recording: the same rules for the upload page and for manage.py import_folder."""

import hashlib

from django.conf import settings

from .fasteit_bridge import UnreadableFile, read_header
from .models import Recording


class AlreadyUploaded(Exception):
    """The same content is already a recording the user can see."""

    def __init__(self, twin):
        super().__init__(f"Already uploaded, as {twin.filename}.")
        self.twin = twin


def import_file(file, name, user, study):
    """Save a copy of the file in the app, let fastEIT read its header and create its recording.

    Args:
        file: The content, a Django File (an uploaded file, or File(open(path, "rb"))).
        name: The original file name, shown in the app until the user renames it.
        user: Who uploads or imports it.
        study: Where it goes; None for the unassigned files.

    Returns:
        The new Recording, "To segment".

    Raises:
        AlreadyUploaded: the same content (even with another name) is already a recording the user can see.
        UnreadableFile: fastEIT cannot read the file; nothing is kept. Its message never holds a path of the server.
    """
    # The fingerprint of the content: the same file twice is refused, even renamed.
    digest = hashlib.sha256()
    for chunk in file.chunks():
        digest.update(chunk)
    sha256 = digest.hexdigest()
    twin = Recording.objects.visible_to(user).filter(sha256=sha256).first()
    if twin is not None:
        raise AlreadyUploaded(twin)

    recording = Recording(study=study, uploaded_by=user, filename=name, sha256=sha256)
    recording.file.save(name, file, save=False)  # a copy in MEDIA_ROOT/recordings/, with a generated name
    try:
        for field, value in read_header(recording.file.path).items():
            setattr(recording, field, value)
        recording.save()
    except UnreadableFile as error:
        # The message of fastEIT can hold the path of the copy on the server: the original name instead.
        reason = str(error).replace(recording.file.path, name).replace(str(settings.MEDIA_ROOT), "")
        recording.file.delete(save=False)
        raise UnreadableFile(reason) from error
    except Exception:
        recording.file.delete(save=False)  # never a file without its recording
        raise
    return recording
