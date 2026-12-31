"""The static files of the deploy (lesson 12)."""

from django.contrib.staticfiles.storage import ManifestStaticFilesStorage


class StaticFiles(ManifestStaticFilesStorage):
    """Every file name with the hash of its content (app.3f2a1c.css), also inside the imports of our JavaScript
    modules (import ... from "./review_rules.js"): a new version of a module has a new name everywhere, so the
    browser can keep the files for ever and never runs an old module with a new one."""

    support_js_module_import_aggregation = True
