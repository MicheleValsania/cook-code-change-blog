from django.conf import settings


def site(request):
    """Dati comuni a tutte le pagine: indirizzo ufficiale e URL canonico."""
    return {
        'SITE_URL': settings.SITE_URL,
        'canonical_url': settings.SITE_URL + request.path,
    }
