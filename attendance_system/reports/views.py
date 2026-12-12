import json
from datetime import date
from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import render
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from attendance.serializers import AttendanceSerializer
from core.permissions import IsAuthenticatedAndPasswordChanged
from core.services import record_audit_log
from departments.models import Department
from employees.models import Employee
from .models import AttendanceReport
from .services import build_attendance_report_data, generate_excel_report, generate_pdf_report


def _parse_date(val: str | None) -> date | None:
    if not val:
        return None
    try:
        return date.fromisoformat(val)
    except ValueError:
        return None


def _extract_report_params(request):
    report_type = request.GET.get("report_type", "MONTHLY").upper()
    if report_type not in ("DAILY", "WEEKLY", "MONTHLY", "CUSTOM"):
        report_type = "MONTHLY"
    start_date = _parse_date(request.GET.get("start_date"))
    end_date = _parse_date(request.GET.get("end_date"))
    department_id = request.GET.get("department") or None
    employee_id = request.GET.get("employee") or None
    return report_type, start_date, end_date, department_id, employee_id


@login_required
def attendance_reports_view(request):
    report_type, start_date, end_date, department_id, employee_id = _extract_report_params(request)
    report_data = build_attendance_report_data(
        user=request.user,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        department_id=department_id,
        employee_id=employee_id,
    )

    chart_data = {
        "labels": [item["attendance_date"].isoformat() for item in report_data["daily_stats"]],
        "present": [item["present"] for item in report_data["daily_stats"]],
        "late": [item["late"] for item in report_data["daily_stats"]],
        "on_leave": [item["on_leave"] for item in report_data["daily_stats"]],
    }

    return render(
        request,
        "reports/attendance_reports.html",
        {
            "report_data": report_data,
            "chart_data_json": json.dumps(chart_data),
            "departments": Department.objects.all() if request.user.is_management else [],
            "employees": Employee.objects.all() if request.user.is_management else [],
            "selected_type": report_type,
            "selected_department": department_id or "",
            "selected_employee": employee_id or "",
        },
    )


@login_required
def export_pdf_view(request):
    report_type, start_date, end_date, department_id, employee_id = _extract_report_params(request)
    report_data = build_attendance_report_data(
        user=request.user,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        department_id=department_id,
        employee_id=employee_id,
    )
    pdf_bytes = generate_pdf_report(report_data)

    AttendanceReport.objects.create(
        title=f"{report_type} Attendance PDF",
        report_type=report_type,
        start_date=report_data["start_date"],
        end_date=report_data["end_date"],
        department_id=department_id if (request.user.is_management and department_id) else None,
        generated_by=request.user,
        total_records=report_data["records"].count(),
    )
    record_audit_log(
        actor=request.user,
        action="REPORT_EXPORT_PDF",
        target_model="AttendanceReport",
        description=f"Exported PDF attendance report ({report_data['start_date']} to {report_data['end_date']}).",
        request=request,
    )

    response = HttpResponse(pdf_bytes, content_type="application/pdf")
    response["Content-Disposition"] = f'attachment; filename="attendance_report_{report_data["start_date"]}_{report_data["end_date"]}.pdf"'
    return response


@login_required
def export_excel_view(request):
    report_type, start_date, end_date, department_id, employee_id = _extract_report_params(request)
    report_data = build_attendance_report_data(
        user=request.user,
        report_type=report_type,
        start_date=start_date,
        end_date=end_date,
        department_id=department_id,
        employee_id=employee_id,
    )
    xlsx_bytes = generate_excel_report(report_data)

    AttendanceReport.objects.create(
        title=f"{report_type} Attendance Excel",
        report_type=report_type,
        start_date=report_data["start_date"],
        end_date=report_data["end_date"],
        department_id=department_id if (request.user.is_management and department_id) else None,
        generated_by=request.user,
        total_records=report_data["records"].count(),
    )
    record_audit_log(
        actor=request.user,
        action="REPORT_EXPORT_EXCEL",
        target_model="AttendanceReport",
        description=f"Exported Excel attendance report ({report_data['start_date']} to {report_data['end_date']}).",
        request=request,
    )

    response = HttpResponse(
        xlsx_bytes,
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    response["Content-Disposition"] = f'attachment; filename="attendance_report_{report_data["start_date"]}_{report_data["end_date"]}.xlsx"'
    return response


class AttendanceReportSummaryAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get(self, request):
        report_type, start_date, end_date, department_id, employee_id = _extract_report_params(request)
        report_data = build_attendance_report_data(
            user=request.user,
            report_type=report_type,
            start_date=start_date,
            end_date=end_date,
            department_id=department_id,
            employee_id=employee_id,
        )
        return Response({
            "report_type": report_data["report_type"],
            "start_date": report_data["start_date"].isoformat(),
            "end_date": report_data["end_date"].isoformat(),
            "summary": report_data["summary"],
            "daily_stats": [
                {
                    "attendance_date": item["attendance_date"].isoformat(),
                    "present": item["present"],
                    "late": item["late"],
                    "on_leave": item["on_leave"],
                }
                for item in report_data["daily_stats"]
            ],
            "records": AttendanceSerializer(report_data["records"][:200], many=True).data,
        })

