from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import User
from apps.projects.models import GroupMember, ProjectGroup
from apps.tasks.models import Task


@pytest.fixture
def advisor(db):
    return User.objects.create_advisor("danisman@edu.tr", "Ayşe Danışman", "Guclu-Sifre-123")


@pytest.fixture
def student(db):
    return User.objects.create_student("ogrenci1@st.edu.tr", "Ali Öğrenci", "Guclu-Sifre-123")


@pytest.fixture
def student2(db):
    return User.objects.create_student("ogrenci2@st.edu.tr", "Veli Öğrenci", "Guclu-Sifre-123")


@pytest.fixture
def group(advisor, student):
    g = ProjectGroup.objects.create(name="Grup 1", advisor=advisor, created_by=student)
    GroupMember.objects.create(group=g, student=student)
    return g


@pytest.fixture
def task(group, advisor):
    return Task.objects.create(
        group=group,
        assigned_by=advisor,
        title="Gereksinim dokümanı",
        due_at=timezone.now() + timedelta(days=7),
    )
