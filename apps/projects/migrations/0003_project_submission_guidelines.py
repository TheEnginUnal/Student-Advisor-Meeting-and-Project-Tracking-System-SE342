from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("projects", "0002_gruplar_davetler_proje_istekleri"),
    ]

    operations = [
        migrations.AddField(
            model_name="project",
            name="submission_guidelines",
            field=models.TextField(
                blank=True,
                help_text="Öğrencilerin teslim ederken uyması gereken kurallar: içerik, dosya biçimi, adlandırma vb.",
                null=True,
                verbose_name="teslim yönergesi",
            ),
        ),
    ]
