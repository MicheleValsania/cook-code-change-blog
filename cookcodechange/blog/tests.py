import json

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Post, StaticPage


class PostSeoTests(TestCase):
    def test_meta_description_has_no_html(self):
        post = Post.objects.create(status=Post.PUBLISHED, 
            title='Gérer un restaurant',
            content='<p>Le r&ecirc;ve d&#39;ouvrir <strong>un restaurant</strong>&nbsp;en Provence.</p>',
        )
        self.assertNotIn('<', post.meta_description)
        self.assertNotIn('&', post.meta_description)
        self.assertIn('rêve', post.meta_description)

    def test_long_content_is_truncated(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Titre', content='<p>' + 'mot ' * 200 + '</p>')
        self.assertLessEqual(len(post.meta_description), 160)
        self.assertTrue(post.meta_description.endswith('...'))

    def test_keywords_ignore_html_tags(self):
        post = Post.objects.create(status=Post.PUBLISHED, 
            title='Cuisine', content='<p>cuisine cuisine provence provence provence</p>'
        )
        self.assertTrue(post.keywords.startswith('provence'))
        self.assertNotIn('strong', post.keywords)

    def test_manual_seo_fields_are_kept(self):
        post = Post.objects.create(status=Post.PUBLISHED, 
            title='Titre', content='<p>Texte</p>', meta_description='Ma description', keywords='a, b'
        )
        self.assertEqual(post.meta_description, 'Ma description')
        self.assertEqual(post.keywords, 'a, b')

    def test_saving_existing_post_works(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Titre', content='<p>Texte</p>')
        post.title = 'Nouveau titre'
        post.save()  # prima il segnale is_featured l'avrebbe fatto crashare se attivo
        self.assertEqual(Post.objects.get(pk=post.pk).title, 'Nouveau titre')


class PublicPagesTests(TestCase):
    def setUp(self):
        self.post = Post.objects.create(status=Post.PUBLISHED, title='Un article', content='<p>Contenu</p>')

    def test_pages_respond(self):
        for url in ['/', '/blog/', '/cook/', '/code/', '/change/', self.post.get_absolute_url(),
                    '/le-developpeur/', '/l-explorateur/',
                    '/chef/', '/chef/about/', '/chef/gallery/', '/robots.txt', '/sitemap.xml']:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    def test_about_menu_links_to_the_three_pages(self):
        response = self.client.get('/')
        self.assertContains(response, 'Mes casquettes')
        for url in ['/chef/', '/le-developpeur/', '/l-explorateur/']:
            self.assertContains(response, f'<li><a href="{url}"')

    def test_home_does_not_show_the_intro_text(self):
        self.assertNotContains(self.client.get('/'), 'class="home-intro"')

    def test_blog_page_contains_no_token(self):
        response = self.client.get('/')
        self.assertNotContains(response, 'access_token')
        self.assertNotContains(response, 'IGAA')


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
        self.post = Post.objects.create(status=Post.PUBLISHED, title='Gérer un restaurant', content='<p>Texte</p>', category='COOK')

    def test_rubric_page_lists_its_posts(self):
        response = self.client.get('/cook/')
        self.assertContains(response, 'Gérer un restaurant')
        self.assertNotContains(self.client.get('/code/'), 'Gérer un restaurant')

    def test_dates_and_labels_in_french(self):
        Post.objects.filter(pk=self.post.pk).update(published_at='2025-07-21T10:00:00Z')
        response = self.client.get('/')
        self.assertContains(response, '21 juillet 2025')
        self.assertContains(response, "Lire l'article")
        self.assertNotContains(response, 'Read More')

    def test_no_english_leftovers(self):
        for url in ['/', '/blog/', '/cook/', self.post.get_absolute_url(), '/chef/', '/chef/about/', '/chef/gallery/']:
            with self.subTest(url=url):
                response = self.client.get(url)
                for text in ['Read More', 'Designed with', 'About me', 'More from', 'Il tuo browser', '&copy; 2024']:
                    self.assertNotContains(response, text)


class SlugAndRedirectTests(TestCase):
    def test_slug_from_title(self):
        post = Post.objects.create(status=Post.PUBLISHED, title="Le Restaurant de l'Amour Retrouvé", content='<p>x</p>')
        self.assertEqual(post.slug, 'le-restaurant-de-l-amour-retrouve')
        self.assertEqual(post.get_absolute_url(), '/blog/le-restaurant-de-l-amour-retrouve/')

    def test_duplicate_titles_get_unique_slugs(self):
        a = Post.objects.create(status=Post.PUBLISHED, title='Saisir le Vide', content='<p>x</p>')
        b = Post.objects.create(status=Post.PUBLISHED, title='Saisir le Vide', content='<p>x</p>')
        self.assertEqual((a.slug, b.slug), ('saisir-le-vide', 'saisir-le-vide-2'))

    def test_slug_does_not_change_when_title_changes(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Premier titre', content='<p>x</p>')
        post.title = 'Nouveau titre'
        post.save()
        self.assertEqual(post.slug, 'premier-titre')

    def test_old_urls_redirect_permanently(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Un article', content='<p>x</p>', category='CODE')
        cases = {
            f'/post/{post.pk}/': post.get_absolute_url(),
            '/category/VENTRE/': '/cook/',
            '/category/TETE/': '/code/',
            '/category/COEUR/': '/change/',
            '/codeur/': '/code/',
            '/explorateur/': '/change/',
        }
        for old, new in cases.items():
            with self.subTest(old=old):
                response = self.client.get(old)
                self.assertEqual(response.status_code, 301)
                self.assertEqual(response['Location'], new)

    def test_unknown_things_are_404(self):
        for url in ['/post/9999/', '/category/AUTRE/', '/blog/n-existe-pas/']:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 404)


class CoverAndSitemapTests(TestCase):
    def test_cover_is_first_image_of_content(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Avec image', content='<figure><img src="/media/chef.png"></figure><p>x</p>')
        self.assertEqual(post.cover_url, '/media/chef.png')
        self.assertEqual(post.cover_absolute_url, 'https://cookcodechange.com/media/chef.png')
        self.assertContains(self.client.get('/'), 'src="/media/chef.png"')

    @override_settings(ALLOWED_HOSTS=['www.cookcodechange.com'])
    def test_sitemap_uses_official_domain_and_slugs(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Mon article', content='<p>x</p>')
        xml = self.client.get('/sitemap.xml', HTTP_HOST='www.cookcodechange.com').content.decode()
        self.assertIn('<loc>https://cookcodechange.com/blog/mon-article/</loc>', xml)
        self.assertIn('<loc>https://cookcodechange.com/cook/</loc>', xml)
        self.assertNotIn('www.cookcodechange', xml)

    def test_robots_points_to_sitemap(self):
        body = self.client.get('/robots.txt').content.decode()
        self.assertIn('Sitemap: https://cookcodechange.com/sitemap.xml', body)
        self.assertIn('Disallow: /admin/', body)

    def test_article_has_structured_data(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Mon article', content='<p>x</p>', meta_description='Résumé')
        response = self.client.get(post.get_absolute_url())
        self.assertContains(response, '"@type": "BlogPosting"')
        self.assertContains(response, '"headline": "Mon article"')

    def test_archive_pagination_noindex_after_first_page(self):
        for i in range(12):
            Post.objects.create(status=Post.PUBLISHED, title=f'Article {i}', content='<p>x</p>')
        self.assertContains(self.client.get('/blog/'), 'index, follow')
        self.assertContains(self.client.get('/blog/?page=2'), 'noindex, follow')


class MetaDescriptionUpdateTests(TestCase):
    def test_auto_description_follows_content_changes(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Titre', content='<p>Premier texte</p>')
        post.content = '<p>Nouveau texte</p>'
        post.save()
        self.assertEqual(post.meta_description, 'Nouveau texte')

    def test_manual_description_is_kept_after_edit(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Titre', content='<p>Premier texte</p>')
        post.meta_description = 'Ma description écrite à la main'
        post.save()
        post.content = '<p>Nouveau texte</p>'
        post.save()
        self.assertEqual(post.meta_description, 'Ma description écrite à la main')

    def test_seo_score_is_recomputed_on_edit(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Court', content='<p>x</p>')
        old_score = post.seo_score
        post.title = 'Un titre nettement plus long et descriptif'
        post.save()
        self.assertGreater(post.seo_score, old_score)

    def test_open_graph_tags(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Titre', content='<p>Un contenu</p>')
        response = self.client.get(post.get_absolute_url())
        self.assertContains(response, '<meta property="og:description" content="Un contenu">', html=True)
        self.assertContains(response, f'<meta property="og:url" content="https://cookcodechange.com{post.get_absolute_url()}">', html=True)


class PageStructureTests(TestCase):
    """Regole SEO valide per tutte le pagine pubbliche."""

    def setUp(self):
        self.post = Post.objects.create(status=Post.PUBLISHED, title='Un article', content='<p>Contenu</p>', category='CODE')
        self.urls = ['/', '/blog/', self.post.get_absolute_url(), '/cook/', '/code/', '/change/',
                     '/le-developpeur/', '/l-explorateur/', '/chef/', '/chef/about/', '/chef/gallery/']

    def test_one_h1_canonical_and_description(self):
        for url in self.urls:
            with self.subTest(url=url):
                html = self.client.get(url).content.decode()
                self.assertEqual(html.count('<h1'), 1, 'un solo <h1> per pagina')
                self.assertIn(f'<link rel="canonical" href="https://cookcodechange.com{url}">', html)
                self.assertIn('<meta name="description" content="', html)
                self.assertIn('<meta property="og:title"', html)
                self.assertEqual(html.count('<title>'), 1)

    def test_no_instagram_left(self):
        for url in self.urls:
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), 'instagram', status_code=200)

    def test_post_has_article_og_type_and_image(self):
        post = Post.objects.create(status=Post.PUBLISHED, title='Avec image', content='<p>x</p>', image='posts/test.jpg')
        response = self.client.get(post.get_absolute_url())
        self.assertContains(response, '<meta property="og:type" content="article">', html=True)
        self.assertContains(response, 'content="https://cookcodechange.com/media/posts/test.jpg"')


class DraftTests(TestCase):
    """Le bozze non devono mai comparire al pubblico."""

    def setUp(self):
        self.draft = Post.objects.create(title='Brouillon secret', content='<p>x</p>', category='COOK')
        self.published = Post.objects.create(status=Post.PUBLISHED, title='Article public',
                                             content='<p>x</p>', category='COOK')

    def test_new_posts_are_drafts_by_default(self):
        self.assertEqual(self.draft.status, Post.DRAFT)
        self.assertIsNone(self.draft.published_at)
        self.assertFalse(self.draft.is_public)

    def test_publishing_sets_the_date(self):
        self.assertIsNotNone(self.published.published_at)
        self.assertTrue(self.published.is_public)

    def test_drafts_hidden_everywhere(self):
        for url in ['/', '/blog/', '/cook/', '/sitemap.xml', self.published.get_absolute_url()]:
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertNotContains(response, 'Brouillon secret')
                self.assertNotContains(response, self.draft.slug)
        self.assertEqual(self.client.get(self.draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.get(f'/post/{self.draft.pk}/').status_code, 404)

    def test_staff_can_preview_drafts_not_indexed(self):
        staff = get_user_model().objects.create_superuser('chef', 'c@c.fr', 'pass')
        self.client.force_login(staff)
        response = self.client.get(self.draft.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'est un brouillon')
        self.assertContains(response, 'noindex, follow')

    def test_scheduled_post_waits_for_its_date(self):
        from datetime import timedelta
        from django.utils import timezone
        future = Post.objects.create(status=Post.PUBLISHED, title='Programmé', content='<p>x</p>',
                                     published_at=timezone.now() + timedelta(days=2))
        self.assertFalse(future.is_public)
        self.assertNotContains(self.client.get('/'), 'Programmé')
        self.assertEqual(self.client.get(future.get_absolute_url()).status_code, 404)

    def test_admin_actions(self):
        staff = get_user_model().objects.create_superuser('chef', 'c@c.fr', 'pass')
        self.client.force_login(staff)
        self.client.post('/admin/blog/post/', {'action': 'publish', '_selected_action': [self.draft.pk]})
        self.draft.refresh_from_db()
        self.assertTrue(self.draft.is_public)
        self.client.post('/admin/blog/post/', {'action': 'unpublish', '_selected_action': [self.draft.pk]})
        self.draft.refresh_from_db()
        self.assertEqual(self.draft.status, Post.DRAFT)

    def test_admin_add_form_defaults_to_draft(self):
        staff = get_user_model().objects.create_superuser('chef', 'c@c.fr', 'pass')
        self.client.force_login(staff)
        response = self.client.get('/admin/blog/post/add/')
        self.assertContains(response, '<option value="DRAFT" selected>Brouillon</option>', html=True)


class HistoryTests(TestCase):
    """Ogni modifica conserva la versione precedente, ripristinabile dall'admin."""

    def setUp(self):
        self.chef = get_user_model().objects.create_superuser('chef', 'c@c.fr', 'pass')
        self.client.force_login(self.chef)
        self.post = Post.objects.create(status=Post.PUBLISHED, title='Article',
                                        content='<p>Version originale</p>', category='COOK')

    def test_each_save_keeps_a_version(self):
        self.post.content = '<p>Version abîmée</p>'
        self.post.save()
        versions = self.post.history.order_by('history_date')
        self.assertEqual(versions.count(), 2)
        self.assertIn('originale', versions.first().content)

    def test_restore_previous_version(self):
        self.post.content = '<p>Version abîmée</p>'
        self.post.save()
        self.post.history.order_by('history_date').first().instance.save()
        self.post.refresh_from_db()
        self.assertIn('originale', self.post.content)
        self.assertEqual(self.post.history.count(), 3)  # le retour en arrière est aussi tracé

    def test_unpublish_action_is_recorded(self):
        self.client.post(reverse('admin:blog_post_changelist'),
                         {'action': 'unpublish', '_selected_action': [self.post.pk]})
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, Post.DRAFT)
        self.assertEqual(self.post.history.latest().status, Post.DRAFT)

    def test_admin_history_pages(self):
        self.post.content = '<p>Version abîmée</p>'
        self.post.save()
        old = self.post.history.order_by('history_date').first()
        history_url = reverse('admin:blog_post_history', args=[self.post.pk])
        self.assertEqual(self.client.get(history_url).status_code, 200)
        restore_url = reverse('admin:blog_post_simple_history', args=[self.post.pk, old.history_id])
        response = self.client.get(restore_url)
        self.assertContains(response, 'Version originale')

    def test_static_pages_are_versioned(self):
        page = StaticPage.objects.get(page_type='COOK')  # créée par les migrations
        before = page.history.count()
        page.content = '<p>b</p>'
        page.save()
        self.assertEqual(page.history.count(), before + 1)
        self.assertGreaterEqual(before, 1)  # état initial photographié par la migration 0016
