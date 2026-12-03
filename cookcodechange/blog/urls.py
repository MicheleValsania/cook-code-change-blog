from django.urls import path
from django.views.generic.base import RedirectView

from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('blog/', views.all_posts, name='all_posts'),
    path('blog/<slug:slug>/', views.post_detail, name='post_detail'),
    # le tre rubriche (percorsi espliciti: un « <slug>/ » generico catturerebbe anche /chef/)
    path('cook/', views.rubric, {'rubric_slug': 'cook'}, name='rubric_cook'),
    path('code/', views.rubric, {'rubric_slug': 'code'}, name='rubric_code'),
    path('change/', views.rubric, {'rubric_slug': 'change'}, name='rubric_change'),
    # menu « Mes casquettes » (/codeur/ e /explorateur/ restano redirect verso /code/ e /change/)
    path('le-developpeur/', views.about_page, {'page_type': 'DEVELOPPEUR'}, name='about_developpeur'),
    path('l-explorateur/', views.about_page, {'page_type': 'L_EXPLORATEUR'}, name='about_explorateur'),
    path('tag/<str:tag_name>/', views.posts_by_tag, name='posts_by_tag'),

    # Vecchi indirizzi → nuovi (301, così Google e i link condivisi seguono)
    path('post/<int:pk>/', views.old_post_redirect),
    path('category/<str:category>/', views.old_category_redirect),
    path('codeur/', RedirectView.as_view(url='/code/', permanent=True)),
    path('explorateur/', RedirectView.as_view(url='/change/', permanent=True)),
]
