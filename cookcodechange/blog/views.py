from django.core.paginator import Paginator
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.text import Truncator

from .models import Post, Resource, StaticPage, Tag

# Rubriche: slug dell'URL → codice salvato nel database
RUBRICS = {slug: code for code, slug in Post.CATEGORY_SLUGS.items()}

# Vecchi codici delle rubriche (fino al 2026), per i redirect
OLD_CATEGORIES = {'VENTRE': 'cook', 'TETE': 'code', 'COEUR': 'change'}

POSTS_PER_PAGE = 10


def _page_text(page_type):
    """Testo introduttivo modificabile dall'admin (StaticPage), o None."""
    return StaticPage.objects.filter(page_type=page_type).first()


def _description(page, fallback):
    """Meta description ricavata dal testo introduttivo della pagina."""
    if page:
        text = Post(content=page.content).plain_text()
        if text:
            return Truncator(text).chars(158)
    return fallback


def home(request):
    posts = list(Post.published.all()[:7])
    intro = _page_text('ACCUEIL')
    rubrics = []
    for code, label in Post.CATEGORY_CHOICES:
        page = _page_text(code)
        name, _, subtitle = label.partition(' — ')
        rubrics.append({
            'slug': Post.CATEGORY_SLUGS[code],
            'name': name,
            'subtitle': page.subtitle if page and page.subtitle else subtitle,
            'count': Post.published.filter(category=code).count(),
        })
    return render(request, 'blog/home.html', {
        'intro': intro,
        'featured': posts[0] if posts else None,
        'recent_posts': posts[1:],
        'rubrics': rubrics,
        'projects': Resource.objects.all(),
        'description': _description(
            intro, "Les carnets de Michele Valsania, chef : restauration, IA et écriture "
                   "numérique, parcours de changement, philosophie et littérature."),
    })


def all_posts(request):
    page = Paginator(Post.published.all(), POSTS_PER_PAGE).get_page(request.GET.get('page'))
    return render(request, 'blog/post_list.html', {
        'title': 'Tous les articles',
        'subtitle': 'Restauration, écriture numérique, parcours de changement',
        'description': "Tous les articles de Cook Code Change, le blog de Michele Valsania : "
                       "restauration, IA et écriture numérique, philosophie et littérature.",
        'page_obj': page,
        'posts': page.object_list,
        # le pagine successive alla prima non vanno nell'indice di Google
        'noindex': page.number > 1,
    })


def rubric(request, rubric_slug):
    code = RUBRICS.get(rubric_slug)
    if not code:
        raise Http404('Rubrique inconnue')
    page = _page_text(code)
    name, _, subtitle = dict(Post.CATEGORY_CHOICES)[code].partition(' — ')
    return render(request, 'blog/post_list.html', {
        'title': page.title if page else name,
        'subtitle': page.subtitle if page and page.subtitle else subtitle,
        'intro': page,
        'description': _description(page, f"{name} : {subtitle}. Les articles de Michele Valsania."),
        'posts': Post.published.filter(category=code),
        'rubric_slug': rubric_slug,
    })


def about_page(request, page_type):
    """Pagine del menu « Mes casquettes », modificabili dall'admin."""
    page = get_object_or_404(StaticPage, page_type=page_type)
    return render(request, 'blog/about_page.html', {
        'page': page,
        'description': _description(page, page.subtitle),
        'projects': Resource.objects.all() if page_type == 'DEVELOPPEUR' else [],
    })


def posts_by_tag(request, tag_name):
    tag = get_object_or_404(Tag, name=tag_name)
    return render(request, 'blog/post_list.html', {
        'title': f'Articles : {tag.name}',
        'description': f"Les articles de Cook Code Change sur le thème « {tag.name} ».",
        'posts': Post.published.filter(tags=tag),
    })


def post_detail(request, slug):
    post = get_object_or_404(Post, slug=slug)
    # Le bozze (e gli articoli programmati) sono visibili solo allo staff, come anteprima
    if not post.is_public and not request.user.is_staff:
        raise Http404('Article introuvable')
    same_rubric = Post.published.filter(category=post.category).exclude(pk=post.pk)
    date = post.display_date
    return render(request, 'blog/post_detail.html', {
        'post': post,
        'related_posts': same_rubric[:4],
        # articolo precedente e successivo nella stessa rubrica (in ordine di data)
        'previous_post': same_rubric.filter(published_at__lt=date).first(),
        'next_post': same_rubric.filter(published_at__gt=date).order_by('published_at').first(),
        'is_preview': not post.is_public,
    })


# --- Redirect permanenti dai vecchi indirizzi -------------------------------

def old_post_redirect(request, pk):
    return redirect(get_object_or_404(Post.published, pk=pk), permanent=True)


def old_category_redirect(request, category):
    slug = OLD_CATEGORIES.get(category) or Post.CATEGORY_SLUGS.get(category)
    if not slug:
        raise Http404('Catégorie inconnue')
    return redirect(f'rubric_{slug}', permanent=True)
