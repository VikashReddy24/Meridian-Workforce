from django.urls import path
from . import views

urlpatterns = [
    path("", views.dashboard_view, name="dashboard"),
    path("holidays/", views.holiday_list_view, name="holidays"),
    path("holidays/<int:pk>/delete/", views.holiday_delete_view, name="holiday-delete"),
    path("audit-logs/", views.audit_log_list_view, name="audit-logs"),
    # API endpoints
    path("api/dashboard/", views.DashboardAPI.as_view(), name="api-dashboard"),
    path("api/holidays/", views.HolidayListCreateAPI.as_view(), name="api-holiday-list"),
    path("api/holidays/<int:pk>/", views.HolidayDetailAPI.as_view(), name="api-holiday-detail"),
    path("api/audit-logs/", views.AuditLogListAPI.as_view(), name="api-audit-log-list"),
    path("api/seed-demo/", views.SeedDemoDataAPI.as_view(), name="api-seed-demo"),
    path("api/seed-demo/status/", views.SeedDemoStatusAPI.as_view(), name="api-seed-demo-status"),
]

