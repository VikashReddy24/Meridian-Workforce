from django.urls import path
from . import views

urlpatterns = [
    path("", views.attendance_reports_view, name="attendance-reports"),
    path("export/pdf/", views.export_pdf_view, name="report-export-pdf"),
    path("export/excel/", views.export_excel_view, name="report-export-excel"),
    path("api/summary/", views.AttendanceReportSummaryAPI.as_view(), name="api-report-summary"),
]
