from django.urls import path
from . import views

urlpatterns = [
    path("", views.shift_list_view, name="shift-list"),
    path("assignments/", views.shift_assignments_view, name="shift-assignments"),
    path("assignments/<int:pk>/deactivate/", views.shift_assignment_deactivate_view, name="shift-assignment-deactivate"),
    path("api/", views.ShiftListCreateAPI.as_view(), name="api-shift-list"),
    path("api/<int:pk>/", views.ShiftDetailAPI.as_view(), name="api-shift-detail"),
    path("api/assignments/", views.EmployeeShiftListCreateAPI.as_view(), name="api-shift-assignment-list"),
    path(
        "api/assignments/<int:pk>/deactivate/",
        views.EmployeeShiftDeactivateAPI.as_view(),
        name="api-shift-assignment-deactivate",
    ),
]

