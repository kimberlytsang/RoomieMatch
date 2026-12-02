from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("messaging", "0003_conversationvisibility_is_pinned"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="conversationvisibility",
            name="hidden_through_id",
        ),
    ]
