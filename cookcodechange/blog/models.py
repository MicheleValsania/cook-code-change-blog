import html
import logging

from django.db import models
from django.utils.html import strip_tags
from django.utils import timezone
from django_ckeditor_5.fields import CKEditor5Field

logger = logging.getLogger(__name__)

class Tag(models.Model):
    name = models.CharField(max_length=50, unique=True)  # Nome univoco del tag
    
    def __str__(self) -> str:
        return str(self.name)

class Post(models.Model):

    CATEGORY_CHOICES = [
        ('VENTRE', 'Ventre'),
        ('TETE', 'Tête'),
        ('COEUR', 'Coeur'),
    ]
    title = models.CharField(max_length=200)  # Titolo del post
    content = CKEditor5Field('Content', config_name='default')  # Contenuto del post
    created_at = models.DateTimeField(default=timezone.now)  # Data di creazione
    updated_at = models.DateTimeField(auto_now=True)  # Data di aggiornamento
    tags = models.ManyToManyField(Tag, related_name='posts', blank=True)  # Relazione con i tag
    category = models.CharField(max_length=50, choices=CATEGORY_CHOICES, default='VENTRE')
    image = models.ImageField(upload_to='posts/', null=True, blank=True)
    objects = models.Manager()
    # Campi SEO
    seo_title = models.CharField(max_length=60, blank=True, help_text="Titolo ottimizzato per i motori di ricerca (max 60 caratteri)")
    meta_description = models.CharField(max_length=160, blank=True, help_text="Descrizione che apparirà nei risultati di ricerca (max 160 caratteri)")
    keywords = models.CharField(max_length=200, blank=True, help_text="Parole chiave separate da virgole")
    seo_score = models.IntegerField(default=0, help_text="Punteggio SEO da 0 a 100")
    
    def __str__(self) -> str:
        return str(self.title)

    class Meta:
        ordering = ['-created_at']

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
    title = models.CharField(max_length=100)
    url = models.URLField()
    description = models.TextField(blank=True)
    objects = models.Manager() 
    def __str__(self) -> str:
        return self.title


class StaticPage(models.Model):
    PAGE_CHOICES = [
        ('CODEUR', 'Le Codeur'),
        ('EXPLORATEUR', 'L\'Explorateur'),
    ]
    
    title = models.CharField(max_length=200)
    subtitle = models.CharField(max_length=200, blank=True)
    content = CKEditor5Field('Content', config_name='default')
    page_type = models.CharField(max_length=20, choices=PAGE_CHOICES, unique=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    def __str__(self):
        return f"{self.get_page_type_display()}"

    class Meta:
        verbose_name = "Page statique"
        verbose_name_plural = "Pages statiques"