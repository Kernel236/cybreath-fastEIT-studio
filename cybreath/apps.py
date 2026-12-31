from django.apps import AppConfig
from django.conf import settings


class CybreathConfig(AppConfig):
    name = "cybreath"

    def ready(self):
        # Django does not create the folder for the temporary uploads by itself.
        settings.FILE_UPLOAD_TEMP_DIR.mkdir(parents=True, exist_ok=True)
