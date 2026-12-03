from urllib.parse import urlparse

from django.conf import settings
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Post


class _SiteSitemap(Sitemap):
    """Usa sempre l'indirizzo ufficiale (SITE_URL), qualunque dominio abbia la richiesta."""
    protocol = urlparse(settings.SITE_URL).scheme or 'https'

    def get_domain(self, site=None):
        return urlparse(settings.SITE_URL).netloc


class PostSitemap(_SiteSitemap):
    changefreq = 'monthly'
    priority = 0.8

    def items(self):
        return Post.published.all()

    def lastmod(self, post):
        return post.updated_at


class PageSitemap(_SiteSitemap):
    changefreq = 'weekly'

    def items(self):
        return ['home', 'rubric_cook', 'rubric_code', 'rubric_change', 'all_posts',
                'about_developpeur', 'about_explorateur',
                'portfolio:portfolio', 'portfolio:about', 'portfolio:gallery']

    def location(self, name):
        return reverse(name)

    def priority(self, name):
        return 1.0 if name == 'home' else 0.6


sitemaps = {'pages': PageSitemap, 'articles': PostSitemap}
