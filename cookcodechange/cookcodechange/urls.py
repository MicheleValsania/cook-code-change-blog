"""
URL configuration for cookcodechange project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.1/topics/http/urls/
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse

from blog.sitemaps import sitemaps
from blog import editorial_api


def robots_txt(request):
    lines = [
        'User-agent: *',
        'Disallow: /admin/',
        'Disallow: /ckeditor5/',
        f'Sitemap: {settings.SITE_URL}/sitemap.xml',
    ]
    return HttpResponse('\n'.join(lines) + '\n', content_type='text/plain')


urlpatterns = [
    path('robots.txt', robots_txt),
    path('sitemap.xml', sitemap, {'sitemaps': sitemaps}, name='sitemap'),
    path('admin/', admin.site.urls),
    path('api/editorial/v1/posts/', editorial_api.posts),
    path('api/editorial/v1/posts/<int:pk>/', editorial_api.post_detail),
    path('api/editorial/v1/projects/', editorial_api.projects),
    path('api/editorial/v1/pages/', editorial_api.pages),
    path('', include('blog.urls')),  # Blog gestisce tutto, inclusa la landing page
    path('chef/', include('portfolio.urls')),  # Portfolio URLs under /chef/
    path('ckeditor5/', include('django_ckeditor_5.urls')),
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
