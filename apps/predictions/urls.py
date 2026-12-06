from django.urls import path

from . import views

urlpatterns = [
    path("dashboard/", views.dashboard, name="dashboard"),
    path("analyses/", views.analysis_list, name="analysis_list"),
    path("analyses/<int:pk>/", views.analysis_detail, name="analysis_detail"),
    path("analyses/<int:pk>/files/<int:file_pk>/", views.file_detail, name="file_detail"),
    path("analyses/<int:pk>/export/<str:fmt>/", views.export_analysis, name="analysis_export"),
]
