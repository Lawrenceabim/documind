import os
import threading

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

application = get_asgi_application()

# These need the apps, which the line above has loaded.
from django.conf import settings  # noqa: E402

from apps.knowledge.embedder import get_embedder  # noqa: E402

if settings.PRELOAD_EMBEDDING_MODEL:
    # In the background, because the website can already be shown.
    threading.Thread(target=get_embedder().embed_question, args=("ready",), daemon=True).start()
