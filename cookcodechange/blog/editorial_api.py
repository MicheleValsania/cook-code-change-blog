"""Read-only editorial adapter. Disabled unless a dedicated token is configured.

La logica sta in editorial_tools, condivisa con il server MCP di Claude."""
import os
import secrets
from functools import wraps

from django.http import JsonResponse
from django.views.decorators.http import require_GET

from . import editorial_tools as tools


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


@editorial_read
def posts(request):
    try:
        page = int(request.GET.get("page", 1))
    except ValueError:
        page = 1
    return JsonResponse(tools.list_posts(page=page))


@editorial_read
def post_detail(request, pk):
    try:
        return JsonResponse(tools.get_post(pk))
    except tools.EditorialError:
        return JsonResponse({"error": "not_found"}, status=404)


@editorial_read
def projects(request):
    return JsonResponse(tools.list_projects())


@editorial_read
def pages(request):
    return JsonResponse(tools.list_pages())
