"""
Kurumlar veritabanına taşınır.

1. institutions ve institution_email_domains tabloları oluşturulur.
2. users tablosuna institution_id kolonu (önce boş bırakılabilir) eklenir.
3. Maltepe ve Marmara üniversiteleri ile e-posta alan adları eklenir; mevcut kullanıcılar
   e-posta alan adlarına göre kurumlarına bağlanır.
4. institution_id zorunlu (NOT NULL) yapılır.
"""

import django.db.models.deletion
import django.db.models.functions.datetime
from django.db import migrations, models

import apps.common.fields

INSTITUTIONS = [
    {
        "code": "maltepe",
        "name": "Maltepe Üniversitesi",
        "primary_color": "#a0197d",
        "primary_dark_color": "#7a1260",
        "accent_color": "#e30613",
        "logo_path": "institutions/maltepe/logo.png",
        "show_name": False,
        "domains": [("st.edu.tr", "student"), ("edu.tr", "advisor")],
    },
    {
        "code": "marmara",
        "name": "Marmara Üniversitesi",
        "primary_color": "#042e58",
        "primary_dark_color": "#021d3a",
        "accent_color": "#4a90d9",
        "logo_path": "institutions/marmara/logo.png",
        "show_name": True,
        "domains": [("marun.edu.tr", "student"), ("marmara.edu.tr", "advisor")],
    },
]


def seed_institutions(apps, schema_editor):
    Institution = apps.get_model("accounts", "Institution")
    Domain = apps.get_model("accounts", "InstitutionEmailDomain")
    User = apps.get_model("accounts", "User")

    domain_to_institution = {}
    for data in INSTITUTIONS:
        data = dict(data)
        domains = data.pop("domains")
        inst = Institution.objects.create(**data)
        for domain, role in domains:
            Domain.objects.create(institution=inst, domain=domain, role=role)
            domain_to_institution[domain] = inst

    unmatched = []
    for user in User.objects.all():
        domain = user.email.rsplit("@", 1)[-1].lower()
        inst = domain_to_institution.get(domain)
        if inst is None:
            unmatched.append(user.email)
            continue
        user.institution = inst
        user.save(update_fields=["institution"])
    if unmatched:
        raise RuntimeError(
            "Şu kullanıcıların e-posta alan adı hiçbir kuruma ait değil: " + ", ".join(unmatched)
        )


def unseed_institutions(apps, schema_editor):
    apps.get_model("accounts", "User").objects.update(institution=None)
    apps.get_model("accounts", "Institution").objects.filter(
        code__in=[i["code"] for i in INSTITUTIONS]
    ).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0001_initial"),
    ]

    operations = [
        migrations.CreateModel(
            name="Institution",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("code", models.SlugField(unique=True, verbose_name="kod")),
                ("name", models.CharField(max_length=150, verbose_name="ad")),
                ("primary_color", models.CharField(default="#2f3e56", max_length=7, verbose_name="ana renk")),
                ("primary_dark_color", models.CharField(default="#1f2a3b", max_length=7, verbose_name="koyu renk")),
                ("accent_color", models.CharField(default="#e2a33b", max_length=7, verbose_name="vurgu rengi")),
                ("logo_path", models.CharField(blank=True, max_length=255, null=True, verbose_name="logo yolu")),
                ("show_name", models.BooleanField(db_default=False, default=False, verbose_name="logonun yanında adı göster")),
                ("is_active", models.BooleanField(db_default=True, default=True, verbose_name="aktif")),
                ("created_at", models.DateTimeField(db_default=django.db.models.functions.datetime.Now(), verbose_name="oluşturulma")),
            ],
            options={
                "verbose_name": "kurum",
                "verbose_name_plural": "kurumlar",
                "db_table": "institutions",
                "ordering": ["name"],
            },
        ),
        migrations.CreateModel(
            name="InstitutionEmailDomain",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("domain", models.CharField(max_length=255, unique=True, verbose_name="alan adı")),
                ("role", apps.common.fields.PgEnumField(choices=[("student", "Öğrenci"), ("advisor", "Danışman")], enum_name="user_role", verbose_name="rol")),
                ("institution", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="email_domains", to="accounts.institution", verbose_name="kurum")),
            ],
            options={
                "verbose_name": "kurum e-posta alan adı",
                "verbose_name_plural": "kurum e-posta alan adları",
                "db_table": "institution_email_domains",
                "ordering": ["institution", "role", "domain"],
            },
        ),
        migrations.AddField(
            model_name="user",
            name="institution",
            field=models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, related_name="users", to="accounts.institution", verbose_name="kurum"),
        ),
        migrations.RunPython(seed_institutions, unseed_institutions),
        migrations.AlterField(
            model_name="user",
            name="institution",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="users", to="accounts.institution", verbose_name="kurum"),
        ),
    ]
