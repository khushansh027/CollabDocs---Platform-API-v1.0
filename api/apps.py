"""
 - ApiConfig is the configuration class for the API app.
 - It defines the app's name and default auto field type.
 - The ready() method is overridden to import the signals module, which registers the signal handlers defined in signals.py.
 - This ensures that the signal handlers are connected and active for the entire lifetime of the server.
 - AppConfig.ready() is called once when Django starts.
 - It's the correct place to connect signals so they're only registered once & are active for the entire lifetime of server. 
"""

from django.apps import AppConfig


class ApiConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "api"

    def ready(self):
        # Import the signals module to register all @receiver decorators.
        # Without this import, the signals are never connected.
        import api.signals  # noqa: F401
