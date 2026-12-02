"""
Teslimler projeye (gruba) bağlanır; görev bağlantısı isteğe bağlı olur.
Değerlendirmeye "son değerlendirme" (is_final) eklenir.
"""

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("tasks", "0001_initial"),
        ("projects", "0003_project_submission_guidelines"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="submission",
            name="uq_submission_version",
        ),
        migrations.AlterModelOptions(
            name="submission",
            options={
                "ordering": ["group", "-version_no"],
                "verbose_name": "teslim",
                "verbose_name_plural": "teslimler",
            },
        ),
        # Tablo boş olduğu için zorunlu kolon varsayılan değer gerekmeden eklenebilir.
        migrations.AddField(
            model_name="submission",
            name="group",
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.PROTECT,
                related_name="submissions",
                to="projects.projectgroup",
                verbose_name="grup",
            ),
            preserve_default=False,
        ),
        migrations.AlterField(
            model_name="submission",
            name="task",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="submissions",
                to="tasks.task",
                verbose_name="görev",
            ),
        ),
        migrations.AddField(
            model_name="submission",
            name="note",
            field=models.TextField(blank=True, null=True, verbose_name="öğrenci notu"),
        ),
        migrations.AddField(
            model_name="feedback",
            name="is_final",
            field=models.BooleanField(db_default=False, default=False, verbose_name="son değerlendirme"),
        ),
        migrations.AddConstraint(
            model_name="submission",
            constraint=models.UniqueConstraint(fields=("group", "version_no"), name="uq_submission_version"),
        ),
    ]
