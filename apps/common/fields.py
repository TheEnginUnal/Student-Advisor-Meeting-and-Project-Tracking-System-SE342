from django.db import models


class PgEnumField(models.CharField):
    """
    PostgreSQL'de yerel enum tipiyle (ör. `user_role`) saklanan alan.

    Django enum tiplerini kendisi oluşturmaz; tip, ilgili uygulamanın ilk migration'ında
    `apps.common.migration_ops.create_enum_type` ile oluşturulur. PostgreSQL dışındaki
    veritabanlarında (yerel SQLite denemesi) alan normal bir metin kolonu olur.

    Kullanım: role = PgEnumField(UserRole, default=UserRole.STUDENT)
    """

    def __init__(self, enum=None, *args, enum_name=None, **kwargs):
        if enum is not None:
            enum_name = enum.DB_TYPE
            kwargs["choices"] = enum.choices
        if not enum_name:
            raise ValueError("PgEnumField için bir enum sınıfı ya da enum_name verilmelidir.")
        self.enum_name = enum_name
        kwargs.setdefault("max_length", 32)
        super().__init__(*args, **kwargs)

    def deconstruct(self):
        name, path, args, kwargs = super().deconstruct()
        kwargs["enum_name"] = self.enum_name
        kwargs.pop("max_length", None)
        return name, path, args, kwargs

    def db_type(self, connection):
        if connection.vendor == "postgresql":
            return self.enum_name
        return super().db_type(connection)

    def rel_db_type(self, connection):
        return self.db_type(connection)
