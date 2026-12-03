"""Fotografa lo stato attuale di articoli, pagine e progetti come prima versione.

Senza questa versione di partenza, la prima modifica dopo il deploy
registrerebbe solo il nuovo testo e quello precedente andrebbe perso.
Usa i modelli « congelati » della migrazione (non quelli correnti),
così resta valida anche quando i modelli cambieranno in futuro.
"""
from django.db import migrations
from django.utils import timezone

MODELLI = ('Post', 'StaticPage', 'Resource')


def fotografa(apps, schema_editor):
    adesso = timezone.now()
    for nome in MODELLI:
        Modello = apps.get_model('blog', nome)
        Storico = apps.get_model('blog', 'Historical' + nome)
        campi = [f.attname for f in Modello._meta.concrete_fields]
        gia_presenti = set(Storico.objects.values_list('id', flat=True))
        Storico.objects.bulk_create([
            Storico(
                **{c: getattr(obj, c) for c in campi},
                history_date=adesso,
                history_type='+',
                history_change_reason='État initial (avant l’historique)',
            )
            for obj in Modello.objects.all() if obj.pk not in gia_presenti
        ])


def annulla(apps, schema_editor):
    for nome in MODELLI:
        apps.get_model('blog', 'Historical' + nome).objects.filter(
            history_change_reason='État initial (avant l’historique)').delete()


class Migration(migrations.Migration):

    dependencies = [('blog', '0015_cronologia')]

    operations = [migrations.RunPython(fotografa, annulla)]
