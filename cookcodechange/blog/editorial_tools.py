"""Operazioni editoriali condivise: API di lettura (editorial_api) e server MCP per Claude.

Regole (decise il 3/12/2026):
- i nuovi articoli nascono sempre in bozza; pubblicare, ritirare e cancellare
  restano azioni di Michele nell'admin;
- le modifiche ai contenuti esistenti sono ammesse, ma ognuna entra nella
  cronologia (django-simple-history) con autore « claude » e motivo, quindi è
  ripristinabile dall'admin;
- l'HTML in arrivo viene ripulito (niente script, iframe, eventi, javascript:);
- ogni modifica deve indicare la versione letta (expected_version_id): se nel
  frattempo il contenuto è cambiato (per esempio Michele ha lavorato nell'admin)
  la modifica viene rifiutata invece di sovrascrivere il suo lavoro;
- per i contenuti visibili sul sito (articoli pubblicati, pagine, progetti)
  serve confirm_live=True, da usare solo dopo l'approvazione di Michele.
"""
import logging

import nh3
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction

from .models import Post, Resource, StaticPage, Tag

logger = logging.getLogger(__name__)

ASSISTANT_USERNAME = 'claude'
PUBLIC_PAGE_TYPES = ['ACCUEIL', 'COOK', 'CODE', 'CHANGE']
PAGE_SIZE = 25
MODELS = {'post': Post, 'page': StaticPage, 'project': Resource}


class EditorialError(ValueError):
    """Errore comprensibile da restituire così com'è all'assistente."""


# ---------------------------------------------------------------- HTML

_ATTRIBUTES = {tag: set(attrs) for tag, attrs in nh3.ALLOWED_ATTRIBUTES.items()}
_ATTRIBUTES['*'] = _ATTRIBUTES.get('*', set()) | {'class', 'style'}
_ATTRIBUTES['img'] = _ATTRIBUTES.get('img', set()) | {'src', 'alt', 'width', 'height', 'loading'}


def clean_html(html):
    """HTML sicuro, compatibile con quello prodotto da CKEditor (figure, immagini, tabelle, codice)."""
    return nh3.clean(
        html or '',
        attributes=_ATTRIBUTES,
        url_schemes={'http', 'https', 'mailto'},
        filter_style_properties={'width', 'height', 'aspect-ratio', 'text-align'},
        link_rel='noopener',
    )


# ---------------------------------------------------------------- serializzazione

def post_summary(post):
    return {
        "id": post.pk, "slug": post.slug, "title": post.title,
        "category": post.category, "updated_at": post.updated_at.isoformat(),
        "status": post.status,
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "url": post.get_absolute_url(), "cover_url": post.cover_url,
        "meta_description": post.meta_description,
    }


def post_detail(post):
    return {**post_summary(post), "version_id": current_version(post),
            "is_public": post.is_public, "content_html": post.content,
            "seo_title": post.seo_title, "keywords": post.keywords,
            "tags": list(post.tags.order_by("name").values_list("name", flat=True))}


def page_detail(page):
    return {"id": page.pk, "version_id": current_version(page),
            "page_type": page.page_type, "title": page.title,
            "subtitle": page.subtitle, "content": page.content,
            "updated_at": page.updated_at.isoformat()}


def project_detail(project):
    return {"id": project.pk, "version_id": current_version(project),
            "title": project.title, "url": project.url,
            "description": project.description}


# ---------------------------------------------------------------- lettura

def list_posts(page=1, status=None, category=None):
    qs = Post.objects.order_by("-created_at", "-pk")
    if status:
        qs = qs.filter(status=_choice(status, Post.STATUS_CHOICES, 'status'))
    if category:
        qs = qs.filter(category=_choice(category, Post.CATEGORY_CHOICES, 'category'))
    result = Paginator(qs, PAGE_SIZE).get_page(page)
    return {"items": [post_summary(p) for p in result],
            "page": result.number, "pages": result.paginator.num_pages}


def get_post(post_id):
    return post_detail(_get(Post, post_id))


def list_pages():
    pages = StaticPage.objects.filter(page_type__in=PUBLIC_PAGE_TYPES).order_by("page_type")
    return {"items": [page_detail(p) for p in pages]}


def list_projects():
    return {"items": [project_detail(p) for p in Resource.objects.order_by("pk")]}


def list_tags():
    return {"items": list(Tag.objects.order_by("name").values_list("name", flat=True))}


def list_versions(kind, object_id):
    obj = _get(_model(kind), object_id)
    return {"items": [{
        "version_id": v.history_id,
        "date": v.history_date.isoformat(),
        "type": v.get_history_type_display(),
        "by": v.history_user.get_username() if v.history_user else None,
        "reason": v.history_change_reason,
        "title": v.title,
    } for v in obj.history.order_by("-history_date")[:50]]}


def get_version(kind, object_id, version_id):
    obj = _get(_model(kind), object_id)
    version = obj.history.filter(history_id=version_id).first()
    if version is None:
        raise EditorialError(f"Version {version_id} introuvable pour cet objet.")
    serializer = {'post': post_detail, 'page': page_detail, 'project': project_detail}[kind]
    data = serializer(version.instance) if kind != 'post' else {
        **post_summary(version.instance), "content_html": version.content,
        "seo_title": version.seo_title, "keywords": version.keywords}
    return {**data, "version_id": version.history_id, "date": version.history_date.isoformat()}


# ---------------------------------------------------------------- scrittura

@transaction.atomic
def create_draft(title, content_html, category, reason, tags=None,
                 seo_title='', meta_description='', keywords=''):
    post = Post(title=title, content=clean_html(content_html),
                category=_choice(category, Post.CATEGORY_CHOICES, 'category'),
                status=Post.DRAFT, published_at=None,
                seo_title=seo_title, meta_description=meta_description, keywords=keywords)
    _save(post, reason)
    if tags is not None:
        _set_tags(post, tags)
    logger.info("assistant: bozza creata post=%s", post.pk)
    return post_detail(post)


@transaction.atomic
def update_post(post_id, reason, expected_version_id, confirm_live=False, title=None,
                content_html=None, category=None, seo_title=None, meta_description=None,
                keywords=None, tags=None):
    post = _get(Post, post_id, lock=True)
    _guard(post, expected_version_id, confirm_live, live=post.status == Post.PUBLISHED)
    changes = {'title': title, 'seo_title': seo_title,
               'meta_description': meta_description, 'keywords': keywords}
    for field, value in changes.items():
        if value is not None:
            setattr(post, field, value)
    if content_html is not None:
        post.content = clean_html(content_html)
    if category is not None:
        post.category = _choice(category, Post.CATEGORY_CHOICES, 'category')
    _save(post, reason)
    if tags is not None:
        _set_tags(post, tags)
    logger.info("assistant: articolo modificato post=%s", post.pk)
    return post_detail(post)


@transaction.atomic
def update_page(page_type, reason, expected_version_id, confirm_live=False, title=None,
                subtitle=None, content_html=None):
    page_type = _choice(page_type, [(p, p) for p in PUBLIC_PAGE_TYPES], 'page_type')
    page = StaticPage.objects.select_for_update().filter(page_type=page_type).first()
    if page is None:
        raise EditorialError(f"La page {page_type} n'existe pas encore : créez-la dans l'admin.")
    _guard(page, expected_version_id, confirm_live, live=True)
    if title is not None:
        page.title = title
    if subtitle is not None:
        page.subtitle = subtitle
    if content_html is not None:
        page.content = clean_html(content_html)
    _save(page, reason)
    logger.info("assistant: pagina modificata %s", page_type)
    return page_detail(page)


@transaction.atomic
def create_project(title, url, reason, description=''):
    project = Resource(title=title, url=url, description=description)
    _save(project, reason)
    logger.info("assistant: progetto creato %s", project.pk)
    return project_detail(project)


@transaction.atomic
def update_project(project_id, reason, expected_version_id, confirm_live=False, title=None,
                   url=None, description=None):
    project = _get(Resource, project_id, lock=True)
    _guard(project, expected_version_id, confirm_live, live=True)
    for field, value in {'title': title, 'url': url, 'description': description}.items():
        if value is not None:
            setattr(project, field, value)
    _save(project, reason)
    logger.info("assistant: progetto modificato %s", project.pk)
    return project_detail(project)


@transaction.atomic
def restore_version(kind, object_id, version_id, reason, expected_version_id, confirm_live=False):
    """Rimette il contenuto di una versione. Per un articolo, stato e data di pubblicazione restano quelli attuali."""
    current = _get(_model(kind), object_id, lock=True)
    live = current.status == Post.PUBLISHED if kind == 'post' else True
    _guard(current, expected_version_id, confirm_live, live=live)
    version = current.history.filter(history_id=version_id).first()
    if version is None:
        raise EditorialError(f"Version {version_id} introuvable pour cet objet.")
    # la pubblicazione resta una decisione di Michele: stato e data non si ripristinano
    keep = {'id', 'status', 'published_at', 'updated_at'}
    for field in current._meta.concrete_fields:
        if field.attname not in keep:
            setattr(current, field.attname, getattr(version, field.attname))
    _save(current, reason)
    logger.info("assistant: ripristinata versione %s di %s %s", version_id, kind, object_id)
    return get_version(kind, object_id, current.history.latest().history_id)


# ---------------------------------------------------------------- utilità interne

def assistant_user():
    user, created = get_user_model().objects.get_or_create(
        username=ASSISTANT_USERNAME, defaults={'is_active': False})
    if created:
        user.set_unusable_password()
        user.save(update_fields=['password'])
    return user


def current_version(obj):
    """Identificativo dell'ultima versione nella cronologia (None se non ce n'è)."""
    latest = obj.history.order_by('-history_id').values_list('history_id', flat=True).first()
    return latest


def _guard(obj, expected_version_id, confirm_live, live):
    current = current_version(obj)
    if expected_version_id != current:
        last = obj.history.order_by('-history_id').first()
        who = last.history_user.get_username() if last and last.history_user else 'inconnu'
        when = last.history_date.strftime('%d/%m/%Y %H:%M') if last else '?'
        raise EditorialError(
            f"Contenu modifié depuis votre lecture (version {current}, par {who} le {when} UTC ; "
            f"vous aviez lu la version {expected_version_id}). Relisez-le avant de le modifier, "
            f"pour ne pas écraser ce travail.")
    if live and not confirm_live:
        raise EditorialError(
            "Contenu visible sur le site : montrez d'abord la modification à Michele "
            "(avant / après) et relancez avec confirm_live=true seulement après son accord.")


def _save(obj, reason):
    reason = (reason or '').strip()
    if not reason:
        raise EditorialError("Indiquez brièvement la raison de la modification (elle apparaît dans l'historique).")
    try:
        obj.full_clean()
    except ValidationError as exc:
        raise EditorialError(_format_errors(exc)) from exc
    obj._history_user = assistant_user()
    obj._change_reason = f"Claude : {reason}"[:100]
    obj.save()


def _set_tags(post, names):
    tags = []
    for name in names:
        name = str(name).strip()[:50]
        if name:
            tags.append(Tag.objects.get_or_create(name=name)[0])
    post.tags.set(tags)


def _get(model, pk, lock=False):
    qs = model.objects.select_for_update() if lock else model.objects
    obj = qs.filter(pk=pk).first()
    if obj is None:
        raise EditorialError(f"{model._meta.verbose_name} {pk} introuvable.")
    return obj


def _model(kind):
    if kind not in MODELS:
        raise EditorialError(f"Type inconnu « {kind} » : utilisez post, page ou project.")
    return MODELS[kind]


def _choice(value, choices, name):
    value = str(value).upper()
    allowed = [c[0] for c in choices]
    if value not in allowed:
        raise EditorialError(f"{name} invalide « {value} » : valeurs possibles {', '.join(allowed)}.")
    return value


def _format_errors(exc):
    if hasattr(exc, 'message_dict'):
        return '; '.join(f"{field} : {' '.join(msgs)}" for field, msgs in exc.message_dict.items())
    return ' '.join(exc.messages)
