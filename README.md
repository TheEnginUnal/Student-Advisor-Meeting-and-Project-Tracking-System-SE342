# Öğrenci–Danışman Görüşme ve Proje Takip Sistemi

SE342 dersi projesi. Öğrenci proje grupları ile danışman öğretim üyeleri arasındaki
görüşmeleri, görevleri, dosya teslimlerini ve geri bildirimleri tek bir ortamda yönetir.

Gereksinimler, görevler ve sprintler Jira'da **OGVPTSS** alanında takip edilir. Branch
adlarında, commit mesajlarında ve PR başlıklarında Jira anahtarını kullanın
(ör. `OGVPTSS-36 User modeli eklendi`); kayıtlar Jira'daki ilgili işe otomatik bağlanır.

## Teknolojiler

- Python 3.12+ ve Django 5.2
- PostgreSQL (yerel deneme için SQLite da desteklenir)
- Django ORM
- pytest ve pytest-django

## Klasör yapısı

```
config/            Django proje ayarları (settings, urls)
apps/
  accounts/        users
  projects/        project_groups, group_members, projects
  meetings/        consultant_meeting_times, consultant_meetings
  tasks/           tasks, submissions, feedback
templates/         Ortak HTML şablonları
static/            CSS, JS ve görseller
media/             Teslim edilen dosyalar (repoya eklenmez)
```

## Kurulum

```powershell
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
```

`.env` dosyasında `SECRET_KEY` için uzun, rastgele bir değer yazın ve PostgreSQL bilgilerini
düzenleyin. `DB_NAME` boş bırakılırsa SQLite kullanılır.

## Çalıştırma

```powershell
python manage.py migrate
python manage.py runserver
```

Tarayıcıda `http://127.0.0.1:8000/admin/` adresini açın.

## Testler

```powershell
pytest
```
