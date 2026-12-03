"""Server MCP di cookcodechange per Claude (connettore personalizzato).

Processo separato da gunicorn, in ascolto solo su 127.0.0.1; nginx lo espone
in HTTPS su https://cookcodechange.com/mcp.

Sicurezza
- Ogni richiesta deve avere « Authorization: Bearer <CLAUDE_MCP_TOKEN> ».
  Il token sta solo nel .env del server e in Bitwarden (≥ 32 caratteri).
  È distinto dal token di lettura dell'API editoriale.
- Claude crea solo bozze: nessuno strumento pubblica, ritira o cancella.
- Ogni modifica entra nella cronologia (autore « claude ») ed è ripristinabile.

Avvio:  venv/bin/python mcp_server.py   (servizio systemd cookcodechange-mcp)
"""
import logging
import os
import secrets
from typing import Annotated, Literal, Optional

import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'cookcodechange.settings')
django.setup()  # carica anche il .env

from asgiref.sync import sync_to_async  # noqa: E402
from django.db import close_old_connections  # noqa: E402
from mcp.server.fastmcp import FastMCP  # noqa: E402
from mcp.server.fastmcp.exceptions import ToolError  # noqa: E402
from mcp.server.transport_security import TransportSecuritySettings  # noqa: E402
from mcp.types import ToolAnnotations  # noqa: E402
from pydantic import Field  # noqa: E402

from blog import editorial_tools as tools  # noqa: E402

logger = logging.getLogger('cookcodechange.mcp')

HOST = '127.0.0.1'
PORT = int(os.environ.get('CLAUDE_MCP_PORT', '8003'))
MIN_TOKEN_LENGTH = 32

INSTRUCTIONS = """\
Site cookcodechange.com : « Les carnets de Michele Valsania, chef ». Articles en français.
Rubriques : COOK (la restauration), CODE (IA et écriture numérique),
CHANGE (parcours, philosophie et littérature).
Règles :
- un nouvel article est toujours un brouillon ; Michele relit et publie depuis l'admin ;
- chaque écriture exige une raison courte, visible dans l'historique ;
- toute modification est réversible (list_versions, restore_version) ;
- le contenu est du HTML simple (p, h2, h3, strong, i, ul/ol, blockquote, figure/img) ;
- impossible de téléverser des images : réutiliser seulement des URL d'images déjà présentes ;
- lire le contenu juste avant de le modifier (get_post, list_pages, list_projects) et passer
  son version_id en expected_version_id : si Michele l'a modifié entre-temps, la modification
  est refusée ; il faut alors relire, jamais réécrire à partir d'une ancienne copie ;
- partir toujours du texte actuel et ne changer que ce qui est demandé ;
- contenu visible sur le site (article publié, page, projet) : montrer d'abord à Michele
  la modification (avant / après), attendre son accord, puis seulement confirm_live=true.
"""

READ = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
CREATE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False)
EDIT = ToolAnnotations(readOnlyHint=False, destructiveHint=True, idempotentHint=False, openWorldHint=False)

Reason = Annotated[str, Field(description="Raison courte de la modification (apparaît dans l'historique).")]
ExpectedVersion = Annotated[Optional[int], Field(
    description="version_id lu juste avant (get_post, list_pages, list_projects). "
                "Refus si le contenu a changé depuis.")]
ConfirmLive = Annotated[bool, Field(
    description="Obligatoire pour un contenu visible sur le site. Seulement après l'accord explicite "
                "de Michele sur la modification montrée (avant / après).")]
Category = Literal['COOK', 'CODE', 'CHANGE']
Kind = Literal['post', 'page', 'project']


async def call(fn, *args, **kwargs):
    """Esegue una funzione Django (sincrona) fuori dal loop asincrono."""
    def run():
        close_old_connections()
        try:
            return fn(*args, **kwargs)
        finally:
            close_old_connections()
    try:
        return await sync_to_async(run, thread_sensitive=True)()
    except tools.EditorialError as exc:
        raise ToolError(str(exc)) from exc


mcp = FastMCP(
    'cookcodechange',
    instructions=INSTRUCTIONS,
    host=HOST, port=PORT,
    stateless_http=True, json_response=True,
    # Endpoint pubblico protetto dal token: la protezione DNS-rebinding
    # (pensata per server locali senza autenticazione) qui non serve.
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


# ------------------------------------------------------------------ lettura

@mcp.tool(annotations=READ)
async def list_posts(page: int = 1, status: Optional[Literal['DRAFT', 'PUBLISHED']] = None,
                     category: Optional[Category] = None) -> dict:
    """Liste les articles (25 par page, plus récents d'abord), filtrables par statut et rubrique."""
    return await call(tools.list_posts, page=max(1, page), status=status, category=category)


@mcp.tool(annotations=READ)
async def get_post(post_id: int) -> dict:
    """Lit un article complet : HTML, SEO, tags, statut."""
    return await call(tools.get_post, post_id)


@mcp.tool(annotations=READ)
async def list_pages() -> dict:
    """Lit les textes d'introduction de l'accueil (ACCUEIL) et des rubriques (COOK, CODE, CHANGE)."""
    return await call(tools.list_pages)


@mcp.tool(annotations=READ)
async def list_projects() -> dict:
    """Liste les projets affichés en page d'accueil (« Mes projets »)."""
    return await call(tools.list_projects)


@mcp.tool(annotations=READ)
async def list_tags() -> dict:
    """Liste les tags existants (à réutiliser plutôt que d'en créer des variantes)."""
    return await call(tools.list_tags)


@mcp.tool(annotations=READ)
async def list_versions(kind: Kind, object_id: int) -> dict:
    """Historique d'un article, d'une page ou d'un projet (50 dernières versions)."""
    return await call(tools.list_versions, kind, object_id)


@mcp.tool(annotations=READ)
async def get_version(kind: Kind, object_id: int, version_id: int) -> dict:
    """Contenu complet d'une version passée."""
    return await call(tools.get_version, kind, object_id, version_id)


# ------------------------------------------------------------------ scrittura

@mcp.tool(annotations=CREATE)
async def create_draft(title: str, content_html: str, category: Category, reason: Reason,
                       tags: Optional[list[str]] = None, seo_title: str = '',
                       meta_description: str = '', keywords: str = '') -> dict:
    """Crée un article en BROUILLON (jamais publié). Michele le relit et le publie depuis l'admin.
    meta_description : 50–160 caractères ; générée automatiquement si vide."""
    return await call(tools.create_draft, title, content_html, category, reason, tags=tags,
                      seo_title=seo_title, meta_description=meta_description, keywords=keywords)


@mcp.tool(annotations=EDIT)
async def update_post(post_id: int, reason: Reason, expected_version_id: ExpectedVersion,
                      confirm_live: ConfirmLive = False, title: Optional[str] = None,
                      content_html: Optional[str] = None, category: Optional[Category] = None,
                      seo_title: Optional[str] = None, meta_description: Optional[str] = None,
                      keywords: Optional[str] = None, tags: Optional[list[str]] = None) -> dict:
    """Modifie un article (seuls les champs fournis changent). Ne change jamais le statut ni la date
    de publication. Article publié : visible tout de suite, donc confirm_live=true seulement après
    l'accord de Michele. content_html remplace tout le texte : partir de la version lue juste avant."""
    return await call(tools.update_post, post_id, reason, expected_version_id,
                      confirm_live=confirm_live, title=title, content_html=content_html,
                      category=category, seo_title=seo_title, meta_description=meta_description,
                      keywords=keywords, tags=tags)


@mcp.tool(annotations=EDIT)
async def update_page(page_type: Literal['ACCUEIL', 'COOK', 'CODE', 'CHANGE'], reason: Reason,
                      expected_version_id: ExpectedVersion, confirm_live: ConfirmLive = False,
                      title: Optional[str] = None, subtitle: Optional[str] = None,
                      content_html: Optional[str] = None) -> dict:
    """Modifie le texte d'introduction de l'accueil ou d'une rubrique (visible tout de suite :
    confirm_live=true seulement après l'accord de Michele)."""
    return await call(tools.update_page, page_type, reason, expected_version_id,
                      confirm_live=confirm_live, title=title, subtitle=subtitle,
                      content_html=content_html)


@mcp.tool(annotations=CREATE)
async def create_project(title: str, url: str, reason: Reason, description: str = '') -> dict:
    """Ajoute un projet à « Mes projets » (visible tout de suite en page d'accueil)."""
    return await call(tools.create_project, title, url, reason, description=description)


@mcp.tool(annotations=EDIT)
async def update_project(project_id: int, reason: Reason, expected_version_id: ExpectedVersion,
                         confirm_live: ConfirmLive = False, title: Optional[str] = None,
                         url: Optional[str] = None, description: Optional[str] = None) -> dict:
    """Modifie un projet de « Mes projets » (visible tout de suite : confirm_live=true seulement
    après l'accord de Michele). La suppression se fait seulement dans l'admin."""
    return await call(tools.update_project, project_id, reason, expected_version_id,
                      confirm_live=confirm_live, title=title, url=url, description=description)


@mcp.tool(annotations=EDIT)
async def restore_version(kind: Kind, object_id: int, version_id: int, reason: Reason,
                          expected_version_id: ExpectedVersion,
                          confirm_live: ConfirmLive = False) -> dict:
    """Rétablit une version passée. Pour un article, le statut et la date de publication actuels
    sont conservés. Contenu visible sur le site : confirm_live=true seulement après accord."""
    return await call(tools.restore_version, kind, object_id, version_id, reason,
                      expected_version_id, confirm_live=confirm_live)


# ------------------------------------------------------------------ autenticazione

class BearerAuth:
    """Middleware ASGI: senza il token giusto, 401 prima di toccare l'MCP.

    Accetta « Bearer <token> » oppure il token da solo, ignorando gli spazi
    ai bordi (errori frequenti nel copia-incolla). Il log spiega il motivo
    del rifiuto senza mai scrivere il token.
    """

    def __init__(self, app, token):
        self.app = app
        self.expected = token.encode()

    def check(self, header):
        value = header.decode('latin-1').strip()
        if not value:
            return 'header Authorization assente'
        if value[:7].lower() == 'bearer ':
            value = value[7:].strip()
        if secrets.compare_digest(value.encode('latin-1', 'replace'), self.expected):
            return None
        return f'token diverso (ricevuti {len(value)} caratteri, attesi {len(self.expected)})'

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http':
            problem = self.check(dict(scope.get('headers') or []).get(b'authorization', b''))
            if problem:
                logger.warning('MCP: richiesta rifiutata: %s', problem)
                await send({'type': 'http.response.start', 'status': 401, 'headers': [
                    (b'content-type', b'application/json'), (b'www-authenticate', b'Bearer'),
                    (b'cache-control', b'no-store')]})
                await send({'type': 'http.response.body', 'body': b'{"error":"unauthorized"}'})
                return
        await self.app(scope, receive, send)


def build_app(token=None):
    token = token if token is not None else os.environ.get('CLAUDE_MCP_TOKEN', '')
    if len(token) < MIN_TOKEN_LENGTH:
        raise SystemExit(f'CLAUDE_MCP_TOKEN assente o troppo corto (minimo {MIN_TOKEN_LENGTH} caratteri).')
    return BearerAuth(mcp.streamable_http_app(), token)


if __name__ == '__main__':
    import uvicorn
    logging.basicConfig(level=logging.INFO, format='%(levelname)s %(name)s: %(message)s')
    uvicorn.run(build_app(), host=HOST, port=PORT, log_level='warning', proxy_headers=False)
