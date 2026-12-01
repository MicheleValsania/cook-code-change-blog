# blog/views.py
from django.http import Http404, JsonResponse
from django.shortcuts import render, get_object_or_404
from django.views.decorators.http import require_GET

from .instagram import get_instagram_posts
from .models import Post, Tag, Resource, StaticPage
import logging

logger = logging.getLogger('django')

def landing_page(request):
    logger.debug('Accessing landing page')
    return render(request, 'blog/landing_page.html')

def homepage(request):
    logger.debug('Accessing blog homepage')
    # Retrieve recent posts and resources
    posts = Post.objects.all().order_by('-created_at')[:3]
    resources = Resource.objects.all()
    logger.debug(f'Found {len(posts)} recent posts')
    return render(request, 'blog/homepage.html', {
        'posts': posts,
        'resources': resources
    })

def posts_by_tag(request, tag_name):
    logger.debug(f'Fetching posts for tag: {tag_name}')
    tag = get_object_or_404(Tag, name=tag_name)
    posts = tag.posts.all().order_by('-created_at')
    return render(request, 'blog/posts_by_tag.html', {
        'title': f'Articles : {tag.name}',
        'posts': posts,
        'archive': _archive(),
    })

def post_detail(request, pk):
    logger.debug(f'Accessing post detail for pk: {pk}')
    post = get_object_or_404(Post, pk=pk)
    related_posts = Post.objects.filter(category=post.category).exclude(pk=pk).order_by('-created_at')[:3]
    logger.debug(f'Found {len(related_posts)} related posts')
    return render(request, 'blog/post_detail.html', {
        'post': post,
        'related_posts': related_posts
    })

CATEGORY_TITLES = {
    'VENTRE': 'Le Ventre',
    'TETE': 'La Tête',
    'COEUR': 'Le Cœur',
}


def category_posts(request, category):
    logger.debug(f'Fetching posts for category: {category}')
    if category not in CATEGORY_TITLES:
        raise Http404('Catégorie inconnue')
    posts = Post.objects.filter(category=category).order_by('-created_at')
    return render(request, 'blog/posts_by_tag.html', {
        'title': CATEGORY_TITLES[category],
        'posts': posts,
        'archive': _archive(),
    })


def _archive(limit=20):
    """Derniers articles du blog, pour la colonne « Archives »."""
    return Post.objects.only('id', 'title', 'created_at').order_by('-created_at')[:limit]


def codeur_page(request):
    logger.debug('Accessing codeur page')
    page = get_object_or_404(StaticPage, page_type='CODEUR')
    return render(request, 'blog/codeur.html', {
        'page': page,
    })

def explorateur_page(request):
    logger.debug('Accessing explorateur page')
    page = get_object_or_404(StaticPage, page_type='EXPLORATEUR')
    return render(request, 'blog/explorateur.html', {
        'page': page,
    })


@require_GET
def instagram_feed(request):
    return JsonResponse({'posts': get_instagram_posts()})
