"""Crea le pagine « Le développeur » e « L'explorateur » (poi modificabili dall'admin).

Registra anche la versione iniziale nella cronologia, perché i modelli
« congelati » delle migrazioni non lo fanno da soli.
"""
from django.db import migrations
from django.utils import timezone

PAGES = {
    'DEVELOPPEUR': ("Le développeur", "Du piano de cuisson au clavier",
        "<p>Je suis venu au code par la cuisine : des factures fournisseurs à dépouiller, "
        "des coûts de plats à suivre, et l'envie de confier à Python ce qui pouvait l'être.</p>"
        "<p>Depuis, je construis des outils, j'écris avec les intelligences artificielles "
        "et à leur sujet, et je bricole ce blog.</p>"
        '<p><a href="/code/">Lire les articles de la rubrique Code</a></p>'),
    'L_EXPLORATEUR': ("L'explorateur", "Les chemins de traverse",
        "<p>Des taoïstes à Bukowski, je lis et j'écris sur les chemins qui nous font changer, "
        "sans gourous ni recettes miracles.</p>"
        "<p>On y croise un boucher taoïste dont le couteau ne s'use pas, "
        "quelques « mauvais maîtres » de la littérature et beaucoup de détours.</p>"
        '<p><a href="/change/">Lire les articles de la rubrique Change</a></p>'),
}


def forwards(apps, schema_editor):
    StaticPage = apps.get_model('blog', 'StaticPage')
    History = apps.get_model('blog', 'HistoricalStaticPage')
    for page_type, (title, subtitle, content) in PAGES.items():
        page, created = StaticPage.objects.get_or_create(
            page_type=page_type,
            defaults={'title': title, 'subtitle': subtitle, 'content': content})
        if created:
            History.objects.create(
                **{f.attname: getattr(page, f.attname) for f in StaticPage._meta.concrete_fields},
                history_date=timezone.now(), history_type='+')


class Migration(migrations.Migration):
    dependencies = [('blog', '0017_mes_casquettes')]
    # all'indietro non cancella nulla: i testi potrebbero essere stati modificati
    operations = [migrations.RunPython(forwards, migrations.RunPython.noop)]
