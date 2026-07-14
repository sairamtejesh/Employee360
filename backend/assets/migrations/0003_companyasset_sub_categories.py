from django.db import migrations, models


def copy_existing_subcategories(apps, schema_editor):
    CompanyAsset = apps.get_model("assets", "CompanyAsset")
    for asset in CompanyAsset.objects.exclude(sub_category="").iterator():
        values = [value.strip() for value in asset.sub_category.split(",") if value.strip()]
        asset.sub_categories = values
        asset.save(update_fields=["sub_categories"])


class Migration(migrations.Migration):
    dependencies = [("assets", "0002_companyasset_categories")]

    operations = [
        migrations.AddField(
            model_name="companyasset",
            name="sub_categories",
            field=models.JSONField(blank=True, default=list),
        ),
        migrations.RunPython(copy_existing_subcategories, migrations.RunPython.noop),
    ]
