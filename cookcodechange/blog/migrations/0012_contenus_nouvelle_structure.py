"""Migrazione dei dati per la nuova struttura del sito.

- rubriche: Ventre/Tête/Cœur → Cook/Code/Change, articolo per articolo
  (la vecchia classificazione era incoerente: tre articoli sulla
  ristorazione erano in « La Tête »)
- refusi nei titoli
- slug per ogni articolo
- meta description riscritte (quelle vecchie contenevano HTML, &nbsp;
  o « Lorem ipsum »)
- testi introduttivi della home e delle rubriche (modificabili dall'admin)

Ogni modifica è legata all'inizio del titolo dell'articolo: se un articolo
non esiste o è stato rinominato, viene semplicemente saltato.
"""
import re

from django.db import migrations
from django.utils.text import slugify

# inizio del titolo → (rubrica, meta description)
ARTICLES = {
    "Cinq raisons pour": ("CHANGE",
        "Cinq bonnes raisons (ironiques) de ne jamais ouvrir un blog : l'ego, les statistiques, l'inspiration qui s'enfuit… et pourquoi on le fait quand même."),
    "Change ta vie": ("CHANGE",
        "Bukowski, Hrabal, Hašek, Stryjkowski, Mutis : cinq « mauvais maîtres » de la littérature pour dire non aux gourous du changement personnel."),
    "Saisir le Vide": ("CHANGE",
        "La leçon du boucher Ting de Tchouang-tseu : un couteau qui ne s'use pas parce qu'il suit le vide. Une histoire taoïste qui m'accompagne en cuisine."),
    "L'IA : ma machine": ("CODE",
        "ChatGPT, Claude, Gemini… et un souvenir d'Asimov réinventé par une IA. Pourquoi comprendre la programmation reste essentiel à l'ère de l'IA."),
    "L'Intelligence Détournée: la face cachée": ("CODE",
        "Écrire un livre en une journée avec Claude : récit d'une expérience d'écriture assistée par l'IA et naissance de « L'Intelligence Détournée »."),
    "L'Intelligence Détournée - Introduction": ("CODE",
        "Introduction de « L'Intelligence Détournée » : d'un enfant qui détourne ses jouets aux enfants de Merzouga, l'usage impropre comme source de créativité."),
    "L'Intelligence Détournée - I": ("CODE",
        "Chapitre 1 : l'usage impropre des outils comme phénomène humain, du bricolage de Lévi-Strauss aux IA capables de se répliquer seules."),
    "L'Intélligence Détournée - II": ("CODE",
        "Chapitre 2 : l'enfance comme laboratoire de l'usage impropre, de Calvin et Hobbes à Francisco Ferrer, Piaget et Vygotsky. Éduquer à l'ère de l'IA."),
    "L'Intelligence Détournée - II": ("CODE",
        "Chapitre 2 : l'enfance comme laboratoire de l'usage impropre, de Calvin et Hobbes à Francisco Ferrer, Piaget et Vygotsky. Éduquer à l'ère de l'IA."),
    "Rentabilité en Cuisine": ("COOK",
        "Safran ou pommes de terre : ce qui pèse vraiment sur le food cost. Pourquoi suivre le coût de chaque plat, et des outils simples pour y arriver."),
    "Cuisine et Code": ("COOK",
        "Extraire automatiquement les données des factures fournisseurs avec Python, invoice2data et l'IA, pour suivre le coût réel des plats."),
    "Simplifier la gestion comptable": ("COOK",
        "Factures, rapprochement bancaire, tableau de bord en temps réel : comment Pennylane simplifie la gestion comptable d'un restaurant au quotidien."),
    "Gèrer un restaurant": ("COOK",
        "Ouvrir un restaurant : le rêve et la réalité. Charges, marges, pression : trente ans de cuisine relus à la lumière de Kitchen Confidential."),
    "Gérer un restaurant": ("COOK",
        "Ouvrir un restaurant : le rêve et la réalité. Charges, marges, pression : trente ans de cuisine relus à la lumière de Kitchen Confidential."),
    "Une Conversation sur la Nature Fractale": ("CODE",
        "Dialogue avec une IA sur la conscience : fractales, vide, mémoire, Dante et l'Arcadie. Une intelligence artificielle peut-elle savoir qu'elle existe ?"),
    "Le Restaurant de l'Amour Retrouvé": ("COOK",
        "Du roman d'Ito Ogawa à la cuisine d'aujourd'hui : choisir les outils numériques d'un restaurant sans en perdre l'âme. Les pièges à éviter."),
}

TITLE_FIXES = [
    ("Gèrer un restaurant", "Gérer un restaurant"),
    ("L'Intélligence Détournée", "L'Intelligence Détournée"),
    ("Cinq raisons pour jamais", "Cinq raisons pour ne jamais"),
]

OLD_TO_NEW = {'VENTRE': 'COOK', 'TETE': 'CODE', 'COEUR': 'CHANGE'}

PAGES = {
    'ACCUEIL': ("Cook Code Change", "Les carnets de Michele Valsania, chef",
        "<p>Chef depuis plus de trente ans, entre l'Italie, Londres, Copenhague et la Provence, "
        "j'écris sur la restauration, sur l'écriture à l'ère de l'intelligence artificielle "
        "et sur les chemins qui nous font changer — avec un faible pour la philosophie et la littérature.</p>"),
    'COOK': ("Cook", "La restauration",
        "<p>Le métier de chef vu de l'intérieur : la cuisine, la gestion et les coûts, "
        "les outils numériques, et les livres qui parlent de restaurants.</p>"),
    'CODE': ("Code", "IA et écriture numérique",
        "<p>Écrire avec les machines, et à leur sujet : expériences d'écriture assistée par l'IA, "
        "réflexions sur la technologie et les projets que je construis.</p>"),
    'CHANGE': ("Change", "Parcours, philosophie et littérature",
        "<p>Changer de vie (ou pas), apprendre à tout âge, et les lectures qui accompagnent le chemin : "
        "des taoïstes à Bukowski.</p>"),
}


def forwards(apps, schema_editor):
    Post = apps.get_model('blog', 'Post')
    StaticPage = apps.get_model('blog', 'StaticPage')

    for post in Post.objects.all():
        original_title = post.title
        for wrong, right in TITLE_FIXES:
            if post.title.startswith(wrong):
                post.title = right + post.title[len(wrong):]

        match = next((v for k, v in ARTICLES.items() if original_title.startswith(k)), None)
        if match:
            post.category, post.meta_description = match
        else:
            post.category = OLD_TO_NEW.get(post.category, post.category)

        base = slugify(re.sub(r"[’']", '-', post.title))[:200].strip('-') or 'article'
        slug, n = base, 2
        while Post.objects.filter(slug=slug).exclude(pk=post.pk).exists():
            slug, n = f'{base}-{n}', n + 1
        post.slug = slug
        # update() non tocca updated_at né rilancia save(): i dati restano esattamente questi
        Post.objects.filter(pk=post.pk).update(
            title=post.title, category=post.category,
            meta_description=post.meta_description, slug=post.slug)

    for page_type, (title, subtitle, content) in PAGES.items():
        StaticPage.objects.get_or_create(
            page_type=page_type,
            defaults={'title': title, 'subtitle': subtitle, 'content': content})


def backwards(apps, schema_editor):
    Post = apps.get_model('blog', 'Post')
    reverse_map = {v: k for k, v in OLD_TO_NEW.items()}
    for post in Post.objects.all():
        Post.objects.filter(pk=post.pk).update(category=reverse_map.get(post.category, post.category))


class Migration(migrations.Migration):
    dependencies = [('blog', '0011_nouvelle_structure')]
    operations = [migrations.RunPython(forwards, backwards)]
