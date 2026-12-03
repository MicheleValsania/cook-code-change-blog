import html
import logging
import math
import re

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.html import strip_tags
from django.utils.text import slugify
from django.utils import timezone
from django_ckeditor_5.fields import CKEditor5Field
from simple_history.models import HistoricalRecords

logger = logging.getLogger(__name__)

class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)  # Nome univoco del tag
    
    def __str__(self) -> str:
        return str(self.name)

class PublishedManager(models.Manager):
    """Solo gli articoli visibili al pubblico: pubblicati e con data già passata."""

    def get_queryset(self):
        return super().get_queryset().filter(
            status=Post.PUBLISHED, published_at__lte=timezone.now()
        ).order_by('-published_at', '-pk')


class Post(models.Model):

    DRAFT, PUBLISHED = 'DRAFT', 'PUBLISHED'
    STATUS_CHOICES = [(DRAFT, 'Brouillon'), (PUBLISHED, 'Publié')]

    COOK, CODE, CHANGE = 'COOK', 'CODE', 'CHANGE'
    CATEGORY_CHOICES = [
        (COOK, 'Cook — La restauration'),
        (CODE, 'Code — IA et écriture numérique'),
        (CHANGE, 'Change — Parcours, philosophie et littérature'),
    ]
    # Rubrica → indirizzo della sua pagina (/cook/, /code/, /change/)
    CATEGORY_SLUGS = {COOK: 'cook', CODE: 'code', CHANGE: 'change'}

    title = models.CharField(max_length=200)  # Titolo del post
    slug = models.SlugField(
        max_length=220, unique=True, blank=True,
        help_text="Indirizzo dell'articolo (/blog/<slug>/). Generato dal titolo se vuoto. "
                  "Non cambiarlo dopo la pubblicazione: i link esistenti si romperebbero.")
    content = CKEditor5Field('Content', config_name='default')  # Contenuto del post
    created_at = models.DateTimeField(default=timezone.now)  # Data di creazione
    updated_at = models.DateTimeField(auto_now=True)  # Data di aggiornamento
    status = models.CharField(
        'Statut', max_length=10, choices=STATUS_CHOICES, default=DRAFT, db_index=True,
        help_text="Un brouillon n'apparaît ni sur le site ni dans la sitemap.")
    published_at = models.DateTimeField(
        'Date de publication', null=True, blank=True, db_index=True,
        help_text="Remplie automatiquement à la publication. Une date future programme la publication.")
    tags = models.ManyToManyField(Tag, related_name='posts', blank=True)  # Relazione con i tag
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default=COOK)
    image = models.ImageField(upload_to='posts/', null=True, blank=True)
    # Campi SEO
    seo_title = models.CharField(max_length=60, blank=True, help_text="Titolo ottimizzato per i motori di ricerca (max 60 caratteri)")
    meta_description = models.CharField(max_length=160, blank=True, help_text="Descrizione che apparirà nei risultati di ricerca (max 160 caratteri)")
    keywords = models.CharField(max_length=200, blank=True, help_text="Parole chiave separate da virgole")
    seo_score = models.IntegerField(default=0, help_text="Punteggio SEO da 0 a 100")
    
    def __str__(self) -> str:
        return str(self.title)

    objects = models.Manager()
    published = PublishedManager()
    # Cronologia: ogni salvataggio conserva una copia completa (admin → « Historique »)
    history = HistoricalRecords()

    class Meta:
        ordering = ['-created_at']

    @property
    def is_public(self):
        return (self.status == self.PUBLISHED and self.published_at is not None
                and self.published_at <= timezone.now())

    @property
    def display_date(self):
        """Data mostrata ai lettori: quella di pubblicazione, altrimenti di creazione."""
        return self.published_at or self.created_at

    def get_absolute_url(self):
        return reverse('post_detail', args=[self.slug])

    @property
    def category_slug(self):
        return self.CATEGORY_SLUGS.get(self.category, 'cook')

    @property
    def rubric_url(self):
        return reverse(f'rubric_{self.category_slug}')

    @property
    def category_name(self):
        """Nome breve della rubrica: Cook, Code o Change."""
        return self.get_category_display().split(' — ')[0]

    @property
    def cover_url(self):
        """Immagine di copertina: il campo image, altrimenti la prima immagine del testo."""
        if self.image:
            return self.image.url
        match = re.search(r'<img[^>]+src="([^"]+)"', self.content or '')
        return match.group(1) if match else ''

    @property
    def cover_absolute_url(self):
        url = self.cover_url
        return url if not url or url.startswith('http') else settings.SITE_URL + url

    @property
    def reading_time(self):
        """Minuti di lettura stimati (200 parole al minuto)."""
        return max(1, math.ceil(len(self.plain_text().split()) / 200))

    def _unique_slug(self):
        # « L'Escargot » → l-escargot (e non lescargot)
        base = slugify(re.sub(r"[’']", '-', self.title))[:200].strip('-') or 'article'
        slug, n = base, 2
        while Post.objects.filter(slug=slug).exclude(pk=self.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        return slug

    def plain_text(self):
        """Testo del contenuto senza HTML né entità (&nbsp;, &eacute;...)."""
        return " ".join(html.unescape(strip_tags(self.content or "")).split())

    @staticmethod
    def _auto_meta_description(text):
        return text[:157].rstrip() + "..." if len(text) > 160 else text

    def _meta_description_is_auto(self):
        """True se la meta description attuale è quella generata dal contenuto salvato.

        Così, quando il contenuto cambia, una descrizione automatica viene
        aggiornata, mentre una scritta a mano nell'admin viene mantenuta.
        """
        if not self.pk:
            return False
        previous = Post.objects.filter(pk=self.pk).only('content').first()
        if previous is None:
            return False
        return self.meta_description == self._auto_meta_description(previous.plain_text())

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self._unique_slug()
        if self.status == self.PUBLISHED and not self.published_at:
            self.published_at = timezone.now()
        text = self.plain_text()

        if not self.meta_description or self._meta_description_is_auto():
            self.meta_description = self._auto_meta_description(text)

        if not self.keywords:
            words = [w.strip('.,!?()[]{}«»:;"\'').lower() for w in text.split()]
            words = [w for w in words if len(w) > 3 and w.isalnum()]
            word_freq = {}
            for word in words:
                word_freq[word] = word_freq.get(word, 0) + 1
            self.keywords = ', '.join(sorted(word_freq, key=word_freq.get, reverse=True)[:5])

        self.seo_score = self._calculate_seo_score(text)
        logger.debug("Post '%s': SEO score %s", self.title, self.seo_score)

        super().save(*args, **kwargs)

    def _calculate_seo_score(self, text):
        score = 70

        if 20 <= len(self.title) <= 60:
            score += 10

        keywords = [k.strip() for k in self.keywords.split(',') if k.strip()]
        if any(keyword in self.title.lower() for keyword in keywords):
            score += 5

        if len(text.split()) > 300:
            score += 10

        if self.meta_description and 50 <= len(self.meta_description) <= 160:
            score += 5

        return min(100, score)


class Resource(models.Model):
    """I progetti mostrati in home (« Mes projets »)."""
    title = models.CharField(max_length=100)
    url = models.URLField()
    description = models.TextField(blank=True)
    objects = models.Manager()
    history = HistoricalRecords()

    def __str__(self) -> str:
        return self.title

    class Meta:
        verbose_name = "Projet"
        verbose_name_plural = "Mes projets"


class StaticPage(models.Model):
    """Testi introduttivi modificabili dall'admin: home e pagine delle rubriche."""
    PAGE_CHOICES = [
        ('ACCUEIL', 'Accueil (présentation)'),
        ('COOK', 'Rubrique Cook'),
        ('CODE', 'Rubrique Code'),
        ('CHANGE', 'Rubrique Change'),
        # menu « Mes casquettes »
        ('DEVELOPPEUR', 'Mes casquettes — Le développeur'),
        ('L_EXPLORATEUR', "Mes casquettes — L'explorateur"),
        # vecchie pagine, non più pubblicate: restano solo come archivio
        ('CODEUR', 'Archive — ancienne page « Le Codeur »'),
        ('EXPLORATEUR', "Archive — ancienne page « L'Explorateur »"),
    ]
    
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=200, blank=True)
    content = CKEditor5Field('Content', config_name='default')
    page_type = models.CharField(max_length=20, choices=PAGE_CHOICES, unique=True)
    updated_at = models.DateTimeField(auto_now=True)
    history = HistoricalRecords()

    def __str__(self):
        return f"{self.get_page_type_display()}"

    class Meta:
        verbose_name = "Page statique"
        verbose_name_plural = "Pages statiques"