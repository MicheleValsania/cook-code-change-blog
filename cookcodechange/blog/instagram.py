"""Recupero del feed Instagram lato server.

Il token resta sul server (settings.INSTAGRAM_ACCESS_TOKEN, letto dall'ambiente)
e la risposta viene messa in cache per non chiamare l'API a ogni visita.
"""
import json
import logging
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import urlopen

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

API_URL = 'https://graph.instagram.com/me/media'
CACHE_KEY = 'instagram_feed'
CACHE_SECONDS = 60 * 60  # 1 ora
ERROR_CACHE_SECONDS = 5 * 60  # in caso di errore non ritentare a ogni visita
CAPTION_LENGTH = 100


def _short_caption(caption):
    if not caption:
        return ''
    first_line = caption.split('\n')[0]
    if len(first_line) > CAPTION_LENGTH:
        return first_line[:CAPTION_LENGTH].rstrip() + '…'
    return first_line


def get_instagram_posts(limit=10):
    """Restituisce una lista di dict {media_url, permalink, caption}. Mai eccezioni."""
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached

    token = getattr(settings, 'INSTAGRAM_ACCESS_TOKEN', '')
    if not token:
        return []

    query = urlencode({
        'fields': 'id,caption,media_type,media_url,permalink',
        'limit': limit,
        'access_token': token,
    })
    try:
        with urlopen(f'{API_URL}?{query}', timeout=5) as response:
            data = json.load(response)
    except (URLError, TimeoutError, ValueError) as exc:
        # Il messaggio non include l'URL, quindi il token non finisce nei log
        logger.warning('Feed Instagram non disponibile: %s', exc.__class__.__name__)
        cache.set(CACHE_KEY, [], ERROR_CACHE_SECONDS)
        return []

    posts = [
        {
            'media_url': item['media_url'],
            'permalink': item['permalink'],
            'caption': _short_caption(item.get('caption')),
        }
        for item in data.get('data', [])
        if item.get('media_type') in ('IMAGE', 'CAROUSEL_ALBUM') and item.get('media_url')
    ]
    cache.set(CACHE_KEY, posts, CACHE_SECONDS)
    return posts
