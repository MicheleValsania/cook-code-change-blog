"""Regole degli strumenti editoriali usati da Claude (via MCP) e dall'API di lettura."""
import json

from django.contrib.auth import get_user_model
from django.test import TestCase, TransactionTestCase

from . import editorial_tools as tools
from .models import Post, Resource, StaticPage

ARTICLE = '<p>Texte</p><figure class="image"><img src="/media/posts/a.jpg" style="aspect-ratio:4/3;" width="800" height="600"></figure>'


class DraftOnlyTests(TestCase):

    def test_create_draft_is_never_public(self):
        data = tools.create_draft('Nouvel article', ARTICLE, 'cook', reason='premier jet', tags=['Cuisine'])
        post = Post.objects.get(pk=data['id'])
        self.assertEqual(post.status, Post.DRAFT)
        self.assertIsNone(post.published_at)
        self.assertFalse(Post.published.filter(pk=post.pk).exists())
        self.assertEqual(data['tags'], ['Cuisine'])

    def test_update_never_changes_publication(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Publié', content='<p>a</p>', category='COOK')
        published_at = post.published_at
        tools.update_post(post.pk, 'correction', tools.current_version(post), confirm_live=True,
                          content_html='<p>b</p>')
        post.refresh_from_db()
        self.assertEqual((post.status, post.published_at, post.content), (Post.PUBLISHED, published_at, '<p>b</p>'))

    def test_reason_is_required(self):
        with self.assertRaises(tools.EditorialError):
            tools.create_draft('Titre', '<p>a</p>', 'COOK', reason='  ')
        self.assertFalse(Post.objects.exists())

    def test_invalid_values_are_explained(self):
        with self.assertRaisesMessage(tools.EditorialError, 'COOK, CODE, CHANGE'):
            tools.create_draft('Titre', '<p>a</p>', 'DESSERT', reason='x')
        with self.assertRaisesMessage(tools.EditorialError, 'url'):
            tools.create_project('Projet', 'pas une url', reason='x')
        with self.assertRaises(tools.EditorialError):
            tools.get_post(999)


class HistoryAttributionTests(TestCase):

    def test_changes_are_signed_and_restorable(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Article', content='<p>original</p>', category='COOK')
        original = post.history.latest().history_id
        tools.update_post(post.pk, 'réécriture', tools.current_version(post), confirm_live=True,
                          content_html='<p>nouveau</p>')
        latest = post.history.latest()
        self.assertEqual(latest.history_user.username, 'claude')
        self.assertEqual(latest.history_change_reason, 'Claude : réécriture')
        self.assertFalse(latest.history_user.is_active)  # ne peut pas se connecter à l'admin
        self.assertFalse(latest.history_user.has_usable_password())

        Post.objects.filter(pk=post.pk).update(status=Post.DRAFT)  # retiré entre-temps par Michele
        tools.restore_version('post', post.pk, original, 'retour arrière', tools.current_version(post))
        post.refresh_from_db()
        self.assertEqual(post.content, '<p>original</p>')
        self.assertEqual(post.status, Post.DRAFT)  # la restauration ne republie pas

    def test_versions_listing(self):
        page = StaticPage.objects.get(page_type='COOK')
        tools.update_page('cook', 'nouvelle intro', tools.current_version(page), confirm_live=True,
                          subtitle='Sous-titre')
        versions = tools.list_versions('page', page.pk)['items']
        self.assertEqual(versions[0]['reason'], 'Claude : nouvelle intro')
        old = tools.get_version('page', page.pk, versions[-1]['version_id'])
        self.assertEqual(old['page_type'], 'COOK')


class OverwriteProtectionTests(TestCase):
    """Non si sovrascrive il lavoro di Michele e non si tocca il sito senza conferma."""

    def setUp(self):
        self.chef = get_user_model().objects.create_superuser('mikomiko', 'm@m.fr', 'pass')
        self.post = Post.objects.create(status=Post.PUBLISHED, title='Article',
                                        content='<p>version lue</p>', category='COOK')

    def test_stale_copy_is_refused(self):
        read = tools.get_post(self.post.pk)['version_id']
        # Michele ajoute une image dans l'admin après la lecture
        self.post.content = '<figure><img src="/media/couverture.png"></figure><p>version lue</p>'
        self.post._history_user = self.chef
        self.post.save()
        with self.assertRaisesMessage(tools.EditorialError, 'mikomiko'):
            tools.update_post(self.post.pk, 'correction', read, confirm_live=True,
                              content_html='<p>ancienne copie</p>')
        self.post.refresh_from_db()
        self.assertIn('couverture.png', self.post.content)  # son travail est intact

    def test_live_content_needs_confirmation(self):
        version = tools.get_post(self.post.pk)['version_id']
        with self.assertRaisesMessage(tools.EditorialError, 'confirm_live'):
            tools.update_post(self.post.pk, 'correction', version, content_html='<p>x</p>')
        page = StaticPage.objects.get(page_type='COOK')
        with self.assertRaisesMessage(tools.EditorialError, 'confirm_live'):
            tools.update_page('COOK', 'intro', tools.current_version(page), subtitle='x')
        project = tools.create_project('Projet', 'https://example.com', 'test')
        with self.assertRaisesMessage(tools.EditorialError, 'confirm_live'):
            tools.update_project(project['id'], 'test', project['version_id'], title='y')
        self.post.refresh_from_db()
        self.assertEqual(self.post.content, '<p>version lue</p>')

    def test_drafts_need_no_confirmation(self):
        draft = tools.create_draft('Brouillon', '<p>a</p>', 'COOK', reason='premier jet')
        updated = tools.update_post(draft['id'], 'suite', draft['version_id'], content_html='<p>b</p>')
        self.assertEqual(updated['content_html'], '<p>b</p>')
        self.assertNotEqual(updated['version_id'], draft['version_id'])


class HtmlCleaningTests(TestCase):

    def test_ckeditor_markup_survives(self):
        cleaned = tools.clean_html(ARTICLE + '<pre><code class="language-python">x = 1</code></pre>')
        for fragment in ['class="image"', 'aspect-ratio', 'src="/media/posts/a.jpg"', 'language-python']:
            self.assertIn(fragment, cleaned)

    def test_dangerous_markup_removed(self):
        cleaned = tools.clean_html(
            '<p onclick="x()">a</p><script>alert(1)</script><iframe src="https://e.vil"></iframe>'
            '<a href="javascript:alert(1)">b</a><p style="position:fixed">c</p>')
        for bad in ['onclick', '<script', 'alert', '<iframe', 'javascript:', 'position']:
            self.assertNotIn(bad, cleaned)


class McpServerTests(TransactionTestCase):
    """Il server HTTP: token obbligatorio, strumenti esposti, una bozza creata davvero."""

    TOKEN = 'x' * 40
    HEADERS = {'Accept': 'application/json, text/event-stream', 'Content-Type': 'application/json'}

    def rpc(self, client, method, params=None, token=TOKEN):
        headers = dict(self.HEADERS)
        if token:
            headers['Authorization'] = f'Bearer {token}'
        body = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params or {}}
        return client.post('/mcp', headers=headers, content=json.dumps(body))

    def test_server(self):
        from starlette.testclient import TestClient
        from mcp_server import build_app

        with self.assertRaises(SystemExit):
            build_app('court')

        with TestClient(build_app(self.TOKEN)) as client:
            self.assertEqual(self.rpc(client, 'tools/list', token=None).status_code, 401)
            self.assertEqual(self.rpc(client, 'tools/list', token='y' * 40).status_code, 401)
            # token senza « Bearer » o con spazi: accettato
            raw = dict(self.HEADERS, Authorization=f'  {self.TOKEN} ')
            body = json.dumps({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/list', 'params': {}})
            self.assertEqual(client.post('/mcp', headers=raw, content=body).status_code, 200)

            init = self.rpc(client, 'initialize', {
                'protocolVersion': '2025-06-18', 'capabilities': {},
                'clientInfo': {'name': 'test', 'version': '1'}})
            self.assertEqual(init.status_code, 200)
            self.assertIn('brouillon', init.json()['result']['instructions'])

            listed = self.rpc(client, 'tools/list').json()['result']['tools']
            names = {t['name'] for t in listed}
            for tool in listed:
                if tool['name'] in {'update_post', 'update_page', 'update_project', 'restore_version'}:
                    self.assertIn('expected_version_id', tool['inputSchema']['required'], tool['name'])
            self.assertIn('create_draft', names)
            self.assertFalse(names & {'publish_post', 'delete_post'})

            result = self.rpc(client, 'tools/call', {'name': 'create_draft', 'arguments': {
                'title': 'Via MCP', 'content_html': '<p>Bonjour</p>', 'category': 'CODE',
                'reason': 'test'}}).json()['result']
            self.assertFalse(result.get('isError'))
            self.assertEqual(Post.objects.get(title='Via MCP').status, Post.DRAFT)

            error = self.rpc(client, 'tools/call', {'name': 'get_post', 'arguments': {'post_id': 999}}).json()
            self.assertTrue(error['result']['isError'])
            self.assertIn('introuvable', error['result']['content'][0]['text'])
