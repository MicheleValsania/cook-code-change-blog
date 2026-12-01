# blog/views.py
from django.conf import settings
from django.http import Http404
from django.shortcuts import render, get_object_or_404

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
        'description': f"Les articles de Cook Code Change sur le thème « {tag.name} ».",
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
        'post_image_url': settings.SITE_URL + post.image.url if post.image else '',
        'related_posts': related_posts
    })

CATEGORY_TITLES = {
    'VENTRE': 'Le Ventre',
    'TETE': 'La Tête',
    'COEUR': 'Le Cœur',
}

CATEGORY_DESCRIPTIONS = {
    'VENTRE': "Le Ventre : cuisine, restaurants, produits et métier de chef. Les articles de Michele Valsania, chef privé à Grasse.",
    'TETE': "La Tête : code, intelligence artificielle, lectures et idées. Les articles de Michele Valsania.",
    'COEUR': "Le Cœur : changement, voyages et réflexions personnelles. Les articles de Michele Valsania.",
}


def category_posts(request, category):
    logger.debug(f'Fetching posts for category: {category}')
    if category not in CATEGORY_TITLES:
        raise Http404('Catégorie inconnue')
    posts = Post.objects.filter(category=category).order_by('-created_at')
    return render(request, 'blog/posts_by_tag.html', {
        'title': CATEGORY_TITLES[category],
        'description': CATEGORY_DESCRIPTIONS[category],
        'posts': posts,
        'archive': _archive(),
    })


def _archive(limit=20):
    """Derniers articles du blog, pour la colonne « Archives »."""
    return Post.objects.only('id', 'title', 'created_at').order_by('-created_at')[:limit]


STATIC_PAGE_DESCRIPTIONS = {
    'CODEUR': "Le Codeur : le parcours de Michele Valsania, chef devenu développeur web — Python, Django et projets entre cuisine et code.",
    'EXPLORATEUR': "L'Explorateur : changer de métier, apprendre, explorer. Les réflexions de Michele Valsania sur le changement.",
}

STATIC_PAGE_TAGLINES = {
    'CODEUR': 'Mon percours dans le développement web',
    'EXPLORATEUR': "« Quand le seul outil que l'on possède est un marteau, "
                   "on a tendance à considérer chaque problème comme un clou. »",
}


def _static_page(request, page_type):
    page = get_object_or_404(StaticPage, page_type=page_type)
    return render(request, 'blog/static_page.html', {
        'page': page,
        'header_tagline': STATIC_PAGE_TAGLINES[page_type],
        'page_description': STATIC_PAGE_DESCRIPTIONS[page_type],
    })


def codeur_page(request):
    return _static_page(request, 'CODEUR')


def explorateur_page(request):
    return _static_page(request, 'EXPLORATEUR')
