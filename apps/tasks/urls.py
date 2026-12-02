from django.urls import path

from apps.tasks import views

app_name = "tasks"

urlpatterns = [
    path("projelerim/", views.StudentProjectListView.as_view(), name="student_projects"),
    path("projelerim/<int:group_id>/", views.StudentProjectView.as_view(), name="student_project"),
    path("projelerim/<int:group_id>/teslim/", views.SubmitView.as_view(), name="submit"),
    path("teslimler/<int:pk>/indir/", views.SubmissionDownloadView.as_view(), name="download"),
    path("ogretim-uyesi/teslimler/", views.AdvisorInboxView.as_view(), name="advisor_inbox"),
    path(
        "ogretim-uyesi/gruplar/<int:group_id>/teslimler/",
        views.GroupSubmissionsView.as_view(),
        name="group_submissions",
    ),
]
