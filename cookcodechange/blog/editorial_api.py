"""Read-only editorial adapter. Disabled unless a dedicated token is configured."""
import os
import secrets
from functools import wraps

from django.http import JsonResponse
from django.views.decorators.http import require_GET
from django.core.paginator import Paginator

from .models import Post, Resource, StaticPage


def editorial_read(view):
    @wraps(view)
    @require_GET
    def wrapped(request, *args, **kwargs):
        token = os.environ.get("CHEFSIDE_EDITORIAL_READ_TOKEN", "")
        supplied = request.headers.get("Authorization", "")
        if len(token) < 32 or not secrets.compare_digest(
            supplied.encode("utf-8"), ("Bearer " + token).encode("utf-8")
        ):
            response = JsonResponse({"error": "unauthorized"}, status=401)
            response["WWW-Authenticate"] = "Bearer"
        else:
            response = view(request, *args, **kwargs)
        response["Cache-Control"] = "no-store"
        response["X-Robots-Tag"] = "noindex, nofollow"
        return response
    return wrapped


def post_summary(post):
    return {
        "id": post.pk, "slug": post.slug, "title": post.title,
        "category": post.category, "updated_at": post.updated_at.isoformat(),
        "status": post.status,
        "published_at": post.published_at.isoformat() if post.published_at else None,
        "url": post.get_absolute_url(), "cover_url": post.cover_url,
        "meta_description": post.meta_description,
    }


@editorial_read
def posts(request):
    page = Paginator(Post.objects.order_by("-created_at", "-pk"), 25).get_page(
        request.GET.get("page", 1)
    )
    return JsonResponse({"items": [post_summary(p) for p in page],
                         "page": page.number, "pages": page.paginator.num_pages})


@editorial_read
def post_detail(request, pk):
    post = Post.objects.filter(pk=pk).first()
    if post is None:
        return JsonResponse({"error": "not_found"}, status=404)
    return JsonResponse({**post_summary(post), "content_html": post.content,
                         "seo_title": post.seo_title, "keywords": post.keywords,
                         "tags": list(post.tags.order_by("name").values_list("name", flat=True))})


@editorial_read
def projects(request):
    return JsonResponse({"items": list(Resource.objects.order_by("pk").values(
        "id", "title", "url", "description"))})


@editorial_read
def pages(request):
    return JsonResponse({"items": list(StaticPage.objects.filter(
        page_type__in=["ACCUEIL", "COOK", "CODE", "CHANGE"]
    ).order_by("page_type").values("id", "page_type", "title", "subtitle", "content", "updated_at"))})
