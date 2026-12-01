import json
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Post, StaticPage


class PostSeoTests(TestCase):
    def test_meta_description_has_no_html(self):
        post = Post.objects.create(
            title='Gérer un restaurant',
            content='<p>Le r&ecirc;ve d&#39;ouvrir <strong>un restaurant</strong>&nbsp;en Provence.</p>',
        )
        self.assertNotIn('<', post.meta_description)
        self.assertNotIn('&', post.meta_description)
        self.assertIn('rêve', post.meta_description)

    def test_long_content_is_truncated(self):
        post = Post.objects.create(title='Titre', content='<p>' + 'mot ' * 200 + '</p>')
        self.assertLessEqual(len(post.meta_description), 160)
        self.assertTrue(post.meta_description.endswith('...'))

    def test_keywords_ignore_html_tags(self):
        post = Post.objects.create(
            title='Cuisine', content='<p>cuisine cuisine provence provence provence</p>'
        )
        self.assertTrue(post.keywords.startswith('provence'))
        self.assertNotIn('strong', post.keywords)

    def test_manual_seo_fields_are_kept(self):
        post = Post.objects.create(
            title='Titre', content='<p>Texte</p>', meta_description='Ma description', keywords='a, b'
        )
        self.assertEqual(post.meta_description, 'Ma description')
        self.assertEqual(post.keywords, 'a, b')

    def test_saving_existing_post_works(self):
        post = Post.objects.create(title='Titre', content='<p>Texte</p>')
        post.title = 'Nouveau titre'
        post.save()  # prima il segnale is_featured l'avrebbe fatto crashare se attivo
        self.assertEqual(Post.objects.get(pk=post.pk).title, 'Nouveau titre')


class PublicPagesTests(TestCase):
    def setUp(self):
        StaticPage.objects.create(page_type='CODEUR', title='Le Codeur', content='<p>x</p>')
        StaticPage.objects.create(page_type='EXPLORATEUR', title="L'Explorateur", content='<p>x</p>')
        self.post = Post.objects.create(title='Un article', content='<p>Contenu</p>')

    def test_pages_respond(self):
        for url in ['/', '/blog/', '/codeur/', '/explorateur/', f'/post/{self.post.pk}/', '/chef/']:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_blog_page_contains_no_token(self):
        response = self.client.get('/blog/')
        self.assertNotContains(response, 'access_token')
        self.assertNotContains(response, 'IGAA')


@override_settings(INSTAGRAM_ACCESS_TOKEN='token-segreto')
class InstagramFeedTests(TestCase):
    def setUp(self):
        cache.clear()

    def _fake_response(self, payload):
        response = mock.MagicMock()
        response.__enter__.return_value = response
        response.read.return_value = json.dumps(payload).encode()
        return response

    def test_feed_filters_and_hides_token(self):
        payload = {'data': [
            {'media_type': 'IMAGE', 'media_url': 'https://img/1.jpg', 'permalink': 'https://ig/1',
             'caption': 'Ligne un\nLigne deux'},
            {'media_type': 'VIDEO', 'media_url': 'https://img/2.mp4', 'permalink': 'https://ig/2'},
        ]}
        with mock.patch('blog.instagram.urlopen', return_value=self._fake_response(payload)) as urlopen:
            response = self.client.get(reverse('instagram_feed'))
            self.client.get(reverse('instagram_feed'))  # seconda chiamata: dalla cache
        self.assertEqual(urlopen.call_count, 1)
        data = response.json()
        self.assertEqual(len(data['posts']), 1)
        self.assertEqual(data['posts'][0]['caption'], 'Ligne un')
        self.assertNotIn('token-segreto', response.content.decode())

    def test_feed_error_returns_empty_list(self):
        from urllib.error import URLError
        with mock.patch('blog.instagram.urlopen', side_effect=URLError('down')):
            response = self.client.get(reverse('instagram_feed'))
        self.assertEqual(response.json(), {'posts': []})

    @override_settings(INSTAGRAM_ACCESS_TOKEN='')
    def test_feed_without_token(self):
        with mock.patch('blog.instagram.urlopen') as urlopen:
            response = self.client.get(reverse('instagram_feed'))
        urlopen.assert_not_called()
        self.assertEqual(response.json(), {'posts': []})


class AdminSeoEndpointTests(TestCase):
    url = '/admin/blog/post/analyze-seo/'

    def test_anonymous_user_is_redirected_to_login(self):
        response = self.client.post(self.url, '{}', content_type='application/json')
        self.assertEqual(response.status_code, 302)
        self.assertIn('/admin/login/', response['Location'])

    def test_staff_user_gets_score(self):
        user = get_user_model().objects.create_superuser('admin', 'a@a.fr', 'pass')
        self.client.force_login(user)
        body = json.dumps({'title': 'Un titre assez long pour le SEO', 'content': '<p>Texte</p>'})
        response = self.client.post(self.url, body, content_type='application/json')
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['success'])

    def test_get_is_rejected(self):
        user = get_user_model().objects.create_superuser('admin', 'a@a.fr', 'pass')
        self.client.force_login(user)
        self.assertEqual(self.client.get(self.url).status_code, 405)


class FrenchContentTests(TestCase):
    def setUp(self):
        self.post = Post.objects.create(title='Gérer un restaurant', content='<p>Texte</p>', category='VENTRE')

    def test_category_page_has_title_and_archive(self):
        response = self.client.get(reverse('category_posts', args=['VENTRE']))
        self.assertContains(response, '<h2>Le Ventre</h2>', html=True)
        self.assertContains(response, 'Gérer un restaurant')

    def test_unknown_category_is_404(self):
        self.assertEqual(self.client.get('/category/Cook/').status_code, 404)

    def test_dates_and_labels_in_french(self):
        Post.objects.filter(pk=self.post.pk).update(created_at='2025-07-21T10:00:00Z')
        response = self.client.get('/blog/')
        self.assertContains(response, '21 juillet 2025')
        self.assertContains(response, 'Lire la suite')
        self.assertNotContains(response, 'Read More')

    def test_no_english_leftovers(self):
        StaticPage.objects.create(page_type='CODEUR', title='Le Codeur', content='<p>x</p>')
        for url in ['/blog/', f'/post/{self.post.pk}/', '/codeur/', '/chef/', '/chef/about/', '/chef/gallery/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                if response.status_code == 404:
                    continue
                for text in ['Read More', 'Designed with', 'About me', 'More from', 'Il tuo browser', '&copy; 2024']:
                    self.assertNotContains(response, text)


class MetaDescriptionUpdateTests(TestCase):
    def test_auto_description_follows_content_changes(self):
        post = Post.objects.create(title='Titre', content='<p>Premier texte</p>')
        post.content = '<p>Nouveau texte</p>'
        post.save()
        self.assertEqual(post.meta_description, 'Nouveau texte')

    def test_manual_description_is_kept_after_edit(self):
        post = Post.objects.create(title='Titre', content='<p>Premier texte</p>')
        post.meta_description = 'Ma description écrite à la main'
        post.save()
        post.content = '<p>Nouveau texte</p>'
        post.save()
        self.assertEqual(post.meta_description, 'Ma description écrite à la main')

    def test_seo_score_is_recomputed_on_edit(self):
        post = Post.objects.create(title='Court', content='<p>x</p>')
        old_score = post.seo_score
        post.title = 'Un titre nettement plus long et descriptif'
        post.save()
        self.assertGreater(post.seo_score, old_score)

    def test_open_graph_tags(self):
        post = Post.objects.create(title='Titre', content='<p>Un contenu</p>')
        response = self.client.get(f'/post/{post.pk}/')
        self.assertContains(response, '<meta property="og:description" content="Un contenu">', html=True)
        self.assertContains(response, f'content="http://testserver/post/{post.pk}/"')
