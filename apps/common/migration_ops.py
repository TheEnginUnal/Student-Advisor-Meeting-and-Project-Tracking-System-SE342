"""Migration dosyalarında kullanılan yardımcı işlemler."""

from django.db import migrations


def create_enum_type(name: str, values: list[str]) -> migrations.RunPython:
    """
    PostgreSQL'de `CREATE TYPE <name> AS ENUM (...)` çalıştıran migration işlemi.

    Değerler migration dosyasına sabit olarak yazılır; böylece eski migration'lar,
    enum sınıfı sonradan değişse bile aynı şekilde çalışır. PostgreSQL dışındaki
    veritabanlarında hiçbir şey yapmaz.
    """
    literal = ", ".join("'" + v.replace("'", "''") + "'" for v in values)

    def forwards(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(f"CREATE TYPE {name} AS ENUM ({literal})")

    def backwards(apps, schema_editor):
        if schema_editor.connection.vendor == "postgresql":
            schema_editor.execute(f"DROP TYPE IF EXISTS {name}")

    return migrations.RunPython(forwards, backwards, elidable=False)
