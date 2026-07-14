from django.db import migrations, models


def copy_legacy_categories(apps, schema_editor):
    CompanyAsset = apps.get_model("assets", "CompanyAsset")
    for asset in CompanyAsset.objects.select_related("category").filter(category__isnull=False).iterator():
        asset.main_category = asset.category.name
        asset.save(update_fields=["main_category"])


class Migration(migrations.Migration):
    dependencies = [("assets", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="companyasset",
            name="main_category",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.AddField(
            model_name="companyasset",
            name="sub_category",
            field=models.CharField(blank=True, max_length=80),
        ),
        migrations.RunPython(copy_legacy_categories, migrations.RunPython.noop),
    ]
