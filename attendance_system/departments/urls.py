from django.urls import path
from . import views

urlpatterns = [
    path("", views.department_list_view, name="department-list"),
    path("api/", views.DepartmentListCreateAPI.as_view(), name="api-department-list"),
    path("api/<int:pk>/", views.DepartmentDetailAPI.as_view(), name="api-department-detail"),
]
