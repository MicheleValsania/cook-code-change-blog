from django.contrib import admin
from django.http import JsonResponse
from django.urls import path
from django.utils.html import format_html
from django.views.decorators.http import require_POST
from .models import Post, Tag, Resource, StaticPage
import json


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ('name', 'get_posts_count')
    search_fields = ('name',)
    list_per_page = 20
    
    def get_posts_count(self, obj):
        return obj.posts.count()
    get_posts_count.short_description = 'Posts'

@admin.register(Resource)
class ResourceAdmin(admin.ModelAdmin):
    list_display = ('title', 'get_url_link', 'description')
    search_fields = ('title', 'description')
    list_per_page = 20
    
    def get_url_link(self, obj):
        return format_html('<a href="{}" target="_blank" rel="noopener">{}</a>', obj.url, obj.url)
    get_url_link.short_description = 'URL'

@admin.register(Post)
class PostAdmin(admin.ModelAdmin):
    list_display = ('title', 'status', 'get_category_display', 'published_at', 'updated_at', 'seo_score', 'get_image_thumbnail')
    list_filter = ('status', 'category', 'tags', 'published_at')
    actions = ['publish', 'unpublish']
    search_fields = ('title', 'content', 'slug')
    filter_horizontal = ('tags',)
    readonly_fields = ('seo_score', 'created_at', 'updated_at', 'get_image_preview')
    ordering = ('-created_at',)
    list_per_page = 20

    fieldsets = (
        ('Contenu', {
            'fields': (
                'title',
                'content',
                ('category', 'tags'),
                ('image', 'get_image_preview'),
                ('created_at', 'updated_at'),
            )
        }),
        ('Publication', {
            'fields': (('status', 'published_at'),),
            'description': "Les brouillons ne sont visibles que par vous (bouton « Voir sur le site » pour l'aperçu). "
                           "Une date de publication future programme la mise en ligne.",
        }),
        ('SEO', {
            'fields': ('slug', 'seo_title', 'meta_description', 'keywords', 'seo_score'),
            'classes': ('collapse',),
            'description': 'Ces champs sont générés automatiquement mais peuvent être modifiés manuellement.'
        }),
    )

    def get_changeform_initial_data(self, request):
        initial = super().get_changeform_initial_data(request)
        initial.setdefault('status', Post.DRAFT)
        return initial

    @admin.action(description='Publier les articles sélectionnés')
    def publish(self, request, queryset):
        count = 0
        for post in queryset.exclude(status=Post.PUBLISHED):
            post.status = Post.PUBLISHED
            post.save()  # save() remplit published_at
            count += 1
        self.message_user(request, f'{count} article(s) publié(s).')

    @admin.action(description='Repasser en brouillon')
    def unpublish(self, request, queryset):
        count = queryset.filter(status=Post.PUBLISHED).update(status=Post.DRAFT)
        self.message_user(request, f'{count} article(s) repassé(s) en brouillon.')

    def get_category_display(self, obj):
        return obj.get_category_display()
    get_category_display.short_description = 'Catégorie'
    get_category_display.admin_order_field = 'category'

    def get_tags_count(self, obj):
        return obj.tags.count()
    get_tags_count.short_description = 'Tags'

    def get_image_thumbnail(self, obj):
        if obj.image:
            return format_html('<img src="{}" width="50" height="50" style="object-fit: cover;" />', obj.image.url)
        return ''
    get_image_thumbnail.short_description = 'Image'

    def get_image_preview(self, obj):
        if obj.image:
            return format_html('<img src="{}" width="200" style="max-height: 200px; object-fit: contain;" />', obj.image.url)
        return ''
    get_image_preview.short_description = 'Image Preview'

    def get_urls(self):
        urls = super().get_urls()
        custom_urls = [
            # admin_view: solo utenti staff autenticati possono chiamarla
            path('analyze-seo/', self.admin_site.admin_view(require_POST(self.analyze_seo_view)), name='analyze-seo'),
        ]
        return custom_urls + urls

    def analyze_seo_view(self, request):
        try:
            data = json.loads(request.body)
        except (ValueError, UnicodeDecodeError):
            return JsonResponse({'success': False, 'error': 'JSON non valido'}, status=400)

        temp_post = Post(title=data.get('title', ''), content=data.get('content', ''))
        text = temp_post.plain_text()
        return JsonResponse({
            'success': True,
            'score': temp_post._calculate_seo_score(text),
            'suggestions': [
                f'Lunghezza titolo: {len(temp_post.title)} caratteri',
                f'Lunghezza contenuto: {len(text.split())} parole',
            ],
        })

@admin.register(StaticPage)
class StaticPageAdmin(admin.ModelAdmin):
    list_display = ('get_page_type_display', 'title', 'updated_at')
    readonly_fields = ('updated_at',)
    fieldsets = (
        (None, {
            'fields': (
                'page_type',
                'title',
                'subtitle',
                'content',
                'updated_at',
            )
        }),
    )

    def has_add_permission(self, request):
        # Controlla se esistono già tutte le pagine statiche
        existing_count = StaticPage.objects.count()
        return existing_count < len(StaticPage.PAGE_CHOICES)

    def has_delete_permission(self, request, obj=None):
        # Impedisce l'eliminazione delle pagine statiche
        return False

    def has_add_permission(self, request):
        # Controlla se esistono già tutte le pagine statiche
        existing_count = StaticPage.objects.count()
        return existing_count < len(StaticPage.PAGE_CHOICES)

    def has_delete_permission(self, request, obj=None):
        # Impedisce l'eliminazione delle pagine statiche
        return False