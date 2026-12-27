from django.db import migrations, models

PLACEHOLDER = "https://example.com/mezun-e-bulten"
BULLETIN = "https://kariyermezun.cankaya.edu.tr/box/e-bulten/"


def replace_placeholder(apps, schema_editor):
    """Yalnızca eski örnek adresi değiştirir. Birimin kendi girdiği adrese dokunmaz."""
    apps.get_model("catalogue", "PortalSettings").objects.filter(newsletter_url=PLACEHOLDER).update(newsletter_url=BULLETIN)


class Migration(migrations.Migration):

    dependencies = [
        ("catalogue", "0002_anlasmali_kurumlar_baglantisi"),
    ]

    operations = [
        migrations.AlterField(
            model_name="portalsettings",
            name="newsletter_url",
            field=models.URLField(blank=True, default=BULLETIN, verbose_name="e-bülten bağlantısı"),
        ),
        migrations.RunPython(replace_placeholder, migrations.RunPython.noop),
    ]
