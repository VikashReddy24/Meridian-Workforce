from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("", include("core.urls")),
    path("accounts/", include("accounts.urls")),
    path("departments/", include("departments.urls")),
    path("employees/", include("employees.urls")),
    path("shifts/", include("shifts.urls")),
    path("attendance/", include("attendance.urls")),
    path("leaves/", include("leave_management.urls")),
    path("reports/", include("reports.urls")),
    path("notifications/", include("notifications.urls")),
    path("biometrics/", include("biometrics.urls")),
    # REST API v1 namespaces
    path("api/v1/accounts/", include(("accounts.urls", "accounts"), namespace="api-accounts")),
    path("api/v1/departments/", include(("departments.urls", "departments"), namespace="api-departments")),
    path("api/v1/employees/", include(("employees.urls", "employees"), namespace="api-employees")),
    path("api/v1/shifts/", include(("shifts.urls", "shifts"), namespace="api-shifts")),
    path("api/v1/attendance/", include(("attendance.urls", "attendance"), namespace="api-attendance")),
    path("api/v1/leaves/", include(("leave_management.urls", "leave_management"), namespace="api-leaves")),
    path("api/v1/reports/", include(("reports.urls", "reports"), namespace="api-reports")),
    path("api/v1/notifications/", include(("notifications.urls", "notifications"), namespace="api-notifications")),
    path("api/v1/biometrics/", include(("biometrics.urls", "biometrics"), namespace="api-biometrics")),
    path("api/v1/core/", include(("core.urls", "core"), namespace="api-core")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
