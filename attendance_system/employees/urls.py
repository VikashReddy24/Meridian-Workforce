from django.urls import path
from . import views

urlpatterns = [
    path("", views.employee_list_view, name="employee-list"),
    path("add/", views.employee_create_view, name="employee-add"),
    path("<int:pk>/", views.employee_profile_view, name="employee-profile"),
    path("<int:pk>/edit/", views.employee_edit_view, name="employee-edit"),
    path("<int:pk>/deactivate/", views.employee_deactivate_view, name="employee-deactivate"),
    path("api/", views.EmployeeListCreateAPI.as_view(), name="api-employee-list"),
    path("api/next-id/", views.NextEmployeeIDAPI.as_view(), name="api-employee-next-id"),
    path("api/me/", views.EmployeeSelfProfileAPI.as_view(), name="api-employee-self"),
    path("api/<int:pk>/", views.EmployeeDetailAPI.as_view(), name="api-employee-detail"),
    path("api/<int:pk>/deactivate/", views.EmployeeDeactivateAPI.as_view(), name="api-employee-deactivate"),
]

