from django.urls import path

from apps.projects import views

app_name = "projects"

urlpatterns = [
    # Öğrenci
    path("gruplarim/", views.MyGroupsView.as_view(), name="my_groups"),
    path("gruplarim/olustur/", views.GroupCreateView.as_view(), name="group_create"),
    path("gruplarim/<int:group_id>/", views.GroupDetailView.as_view(), name="group_detail"),
    path("gruplarim/<int:group_id>/davet/", views.InviteView.as_view(), name="invite"),
    path("gruplarim/<int:group_id>/ayril/", views.LeaveGroupView.as_view(), name="leave_group"),
    path("davetler/gonderilen/", views.SentInvitationsView.as_view(), name="sent_invitations"),
    path("davetler/gelen/", views.IncomingInvitationsView.as_view(), name="incoming_invitations"),
    path("davetler/<int:pk>/<slug:action>/", views.InvitationActionView.as_view(), name="invitation_action"),
    path("projeler/", views.StudentProjectListView.as_view(), name="student_projects"),
    path("projeler/<int:pk>/istek/", views.ProjectRequestCreateView.as_view(), name="project_request"),
    path("proje-istekleri/<int:pk>/iptal/", views.ProjectRequestCancelView.as_view(), name="project_request_cancel"),
    # Öğretim üyesi
    path("ogretim-uyesi/projelerim/", views.AdvisorProjectListView.as_view(), name="advisor_projects"),
    path("ogretim-uyesi/projelerim/yeni/", views.ProjectCreateView.as_view(), name="project_create"),
    path("ogretim-uyesi/projelerim/<int:pk>/", views.AdvisorProjectDetailView.as_view(), name="advisor_project_detail"),
    path("ogretim-uyesi/projelerim/<int:pk>/duzenle/", views.ProjectUpdateView.as_view(), name="project_update"),
    path("ogretim-uyesi/istekler/", views.AdvisorRequestListView.as_view(), name="advisor_requests"),
    path("ogretim-uyesi/istekler/karar/", views.RequestDecisionView.as_view(), name="request_decision"),
    path("ogretim-uyesi/gruplarim/", views.AdvisorGroupListView.as_view(), name="advisor_groups"),
]
