from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [('blog', '0012_contenus_nouvelle_structure')]
    operations = [
        migrations.AlterField(
            model_name='post',
            name='slug',
            field=models.SlugField(
                blank=True,
                help_text="Indirizzo dell'articolo (/blog/<slug>/). Generato dal titolo se vuoto. Non cambiarlo dopo la pubblicazione: i link esistenti si romperebbero.",
                max_length=220,
                unique=True,
            ),
        ),
    ]
