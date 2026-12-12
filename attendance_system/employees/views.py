from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.views import APIView
from accounts.models import CustomUser
from attendance.models import Attendance
from core.permissions import IsAdmin, IsAdminOrHR, IsAuthenticatedAndPasswordChanged, role_required
from core.services import record_audit_log
from departments.models import Department
from leave_management.models import LeaveBalance, LeaveRequest
from leave_management.services import ensure_employee_leave_balances
from shifts.models import EmployeeShift
from shifts.services import get_effective_shift
from .forms import EmployeeCreateForm, EmployeeUpdateForm
from .models import Employee, generate_next_employee_id, preview_next_employee_id
from .serializers import EmployeeSelfUpdateSerializer, EmployeeSerializer

ALLOWED_SORTS = {
    "employee_id": "employee_id",
    "-employee_id": "-employee_id",
    "name": "first_name",
    "-name": "-first_name",
    "joining": "date_of_joining",
    "-joining": "-date_of_joining",
}


@role_required(CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER)
def employee_list_view(request):
    qs = Employee.objects.select_related("department", "user")

    search = request.GET.get("q", "").strip()
    dept_id = request.GET.get("department", "").strip()
    emp_status = request.GET.get("status", "").strip()
    sort_key = request.GET.get("sort", "employee_id")

    if search:
        qs = qs.filter(
            Q(employee_id__icontains=search)
            | Q(first_name__icontains=search)
            | Q(last_name__icontains=search)
            | Q(email__icontains=search)
            | Q(designation__icontains=search)
        )
    if dept_id:
        qs = qs.filter(department_id=dept_id)
    if emp_status:
        qs = qs.filter(employment_status=emp_status)

    qs = qs.order_by(ALLOWED_SORTS.get(sort_key, "employee_id"))
    paginator = Paginator(qs, 12)
    page_obj = paginator.get_page(request.GET.get("page"))

    return render(
        request,
        "employees/employee_list.html",
        {
            "page_obj": page_obj,
            "departments": Department.objects.all(),
            "status_choices": Employee.EmploymentStatus.choices,
            "search": search,
            "selected_dept": dept_id,
            "selected_status": emp_status,
            "selected_sort": sort_key,
        },
    )


@role_required(CustomUser.Role.ADMIN)
@transaction.atomic
def employee_create_view(request):
    form = EmployeeCreateForm(request.POST or None, request.FILES or None)
    if request.method == "POST" and form.is_valid():
        role = form.cleaned_data["assigned_role"]
        if role not in (CustomUser.Role.EMPLOYEE, CustomUser.Role.HR_MANAGER):
            form.add_error("assigned_role", "Only Employee or HR Manager accounts can be created here.")
        else:
            generated_id = generate_next_employee_id()
            user = CustomUser.objects.create_user(
                email=form.cleaned_data["email"],
                password=form.cleaned_data["password"],
                first_name=form.cleaned_data["first_name"],
                last_name=form.cleaned_data["last_name"],
                role=role,
                phone_number=form.cleaned_data.get("phone_number", ""),
                is_active=form.cleaned_data["employment_status"]
                not in (Employee.EmploymentStatus.INACTIVE, Employee.EmploymentStatus.TERMINATED),
                is_staff=False,
                is_superuser=False,
                must_change_password=True,
            )
            employee = form.save(commit=False)
            employee.user = user
            employee.employee_id = generated_id
            employee.save()
            ensure_employee_leave_balances(employee)
            record_audit_log(
                actor=request.user,
                action="EMPLOYEE_CREATED",
                target_model="Employee",
                target_id=employee.pk,
                description=f"Created employee {employee.employee_id} ({employee.full_name}).",
                request=request,
            )
            messages.success(
                request,
                f"Employee {employee.full_name} ({employee.employee_id}) created. Initial password must be changed at first login.",
            )
            return redirect("employee-profile", pk=employee.pk)

    return render(
        request,
        "employees/employee_form.html",
        {
            "form": form,
            "is_edit": False,
            "next_employee_id": preview_next_employee_id(),
        },
    )


@role_required(CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER)
@transaction.atomic
def employee_edit_view(request, pk):
    employee = get_object_or_404(Employee.objects.select_related("user"), pk=pk)
    form = EmployeeUpdateForm(request.POST or None, request.FILES or None, instance=employee)
    if request.method == "POST" and form.is_valid():
        role = form.cleaned_data["assigned_role"]
        if role != employee.assigned_role and not request.user.is_admin_role:
            form.add_error("assigned_role", "Only Administrators can modify an employee's role.")
        elif role == CustomUser.Role.ADMIN:
            form.add_error("assigned_role", "Administrator role cannot be assigned via this form.")
        else:
            updated_emp = form.save()
            user = updated_emp.user
            user.first_name = updated_emp.first_name
            user.last_name = updated_emp.last_name
            user.email = updated_emp.email
            user.username = updated_emp.email
            user.phone_number = updated_emp.phone_number
            user.role = updated_emp.assigned_role
            user.is_active = updated_emp.employment_status not in (
                Employee.EmploymentStatus.INACTIVE,
                Employee.EmploymentStatus.TERMINATED,
            )
            user.save()
            record_audit_log(
                actor=request.user,
                action="EMPLOYEE_UPDATED",
                target_model="Employee",
                target_id=updated_emp.pk,
                description=f"Updated employee {updated_emp.employee_id}.",
                request=request,
            )
            messages.success(request, f"Employee {updated_emp.full_name} updated.")
            return redirect("employee-profile", pk=updated_emp.pk)

    return render(request, "employees/employee_form.html", {"form": form, "employee": employee, "is_edit": True})


@login_required
def employee_profile_view(request, pk):
    employee = get_object_or_404(Employee.objects.select_related("department", "user"), pk=pk)
    if not request.user.is_management and employee.user_id != request.user.id:
        raise PermissionDenied("You are not authorized to view another employee's profile.")

    today = timezone.localdate()
    ensure_employee_leave_balances(employee, today.year)
    effective_shift = get_effective_shift(employee, today)
    shift_history = EmployeeShift.objects.select_related("shift").filter(employee=employee)
    recent_attendance = Attendance.objects.select_related("shift").filter(employee=employee).order_by("-attendance_date")[:15]
    leave_balances = LeaveBalance.objects.select_related("leave_type").filter(employee=employee, year=today.year)
    leave_requests = LeaveRequest.objects.select_related("leave_type").filter(employee=employee)[:10]

    return render(
        request,
        "employees/employee_profile.html",
        {
            "employee": employee,
            "effective_shift": effective_shift,
            "shift_history": shift_history,
            "recent_attendance": recent_attendance,
            "leave_balances": leave_balances,
            "leave_requests": leave_requests,
        },
    )


@role_required(CustomUser.Role.ADMIN)
def employee_deactivate_view(request, pk):
    employee = get_object_or_404(Employee, pk=pk)
    if request.method == "POST":
        if employee.user_id == request.user.id:
            messages.error(request, "You cannot deactivate your own active account.")
            return redirect("employee-profile", pk=pk)
        employee.deactivate()
        record_audit_log(
            actor=request.user,
            action="EMPLOYEE_DEACTIVATED",
            target_model="Employee",
            target_id=employee.pk,
            description=f"Deactivated employee {employee.employee_id} (historical records preserved).",
            request=request,
        )
        messages.success(request, f"Employee {employee.full_name} deactivated. Historical records preserved.")
    return redirect("employee-profile", pk=pk)


class NextEmployeeIDAPI(APIView):
    permission_classes = [IsAdmin]

    def get(self, request):
        return Response({"next_employee_id": preview_next_employee_id()})


class EmployeeListCreateAPI(generics.ListCreateAPIView):
    serializer_class = EmployeeSerializer
    search_fields = ["employee_id", "first_name", "last_name", "email", "designation"]
    filterset_fields = ["department", "employment_status", "assigned_role"]
    ordering_fields = ["employee_id", "first_name", "date_of_joining"]

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsAdmin()]
        return [IsAdminOrHR()]

    def get_queryset(self):
        return Employee.objects.select_related("department", "user").all()

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        raw_password = request.data.get("password")
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        emp = serializer.save()
        ensure_employee_leave_balances(emp)
        record_audit_log(
            actor=request.user,
            action="EMPLOYEE_CREATED_API",
            target_model="Employee",
            target_id=emp.pk,
            description=f"Created employee {emp.employee_id} ({emp.email}) with role {emp.assigned_role}.",
            request=request,
        )
        data = self.get_serializer(emp).data
        data["one_time_credentials"] = {
            "employee_id": emp.employee_id,
            "email": emp.email,
            "initial_password": raw_password,
            "role": emp.assigned_role,
            "must_change_password": True,
        }
        headers = self.get_success_headers(data)
        return Response(data, status=status.HTTP_201_CREATED, headers=headers)


class EmployeeDetailAPI(generics.RetrieveUpdateDestroyAPIView):
    queryset = Employee.objects.select_related("department", "user").all()
    serializer_class = EmployeeSerializer

    def get_permissions(self):
        if self.request.method == "DELETE":
            return [IsAdmin()]
        return [IsAdminOrHR()]

    def perform_update(self, serializer):
        emp = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="EMPLOYEE_UPDATED_API",
            target_model="Employee",
            target_id=emp.pk,
            description=f"Updated employee {emp.employee_id}.",
            request=self.request,
        )

    def destroy(self, request, *args, **kwargs):
        employee = self.get_object()
        if employee.user_id == request.user.id:
            return Response({"detail": "You cannot deactivate or delete your own account."}, status=status.HTTP_400_BAD_REQUEST)
        if employee.has_historical_records:
            employee.deactivate()
            record_audit_log(
                actor=request.user,
                action="EMPLOYEE_DEACTIVATED_API",
                target_model="Employee",
                target_id=employee.pk,
                description=f"Deactivated employee {employee.employee_id}.",
                request=request,
            )
            return Response(
                {"detail": "Employee has attendance/leave history and was deactivated instead of permanently deleted."},
                status=status.HTTP_200_OK,
            )
        return super().destroy(request, *args, **kwargs)


class EmployeeDeactivateAPI(APIView):
    permission_classes = [IsAdmin]

    def post(self, request, pk):
        employee = get_object_or_404(Employee.objects.select_related("user"), pk=pk)
        if employee.user_id == request.user.id:
            return Response({"detail": "You cannot deactivate your own active account."}, status=status.HTTP_400_BAD_REQUEST)
        employee.deactivate()
        record_audit_log(
            actor=request.user,
            action="EMPLOYEE_DEACTIVATED_API",
            target_model="Employee",
            target_id=employee.pk,
            description=f"Deactivated employee {employee.employee_id}.",
            request=request,
        )
        return Response(EmployeeSerializer(employee, context={"request": request}).data)


class EmployeeSelfProfileAPI(APIView):
    permission_classes = [IsAuthenticatedAndPasswordChanged]

    def get(self, request):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "No linked employee profile for this account."}, status=status.HTTP_404_NOT_FOUND)
        return Response(EmployeeSelfUpdateSerializer(employee, context={"request": request}).data)

    def patch(self, request):
        employee = getattr(request.user, "employee_profile", None)
        if not employee:
            return Response({"detail": "No linked employee profile for this account."}, status=status.HTTP_404_NOT_FOUND)
        serializer = EmployeeSelfUpdateSerializer(
            employee,
            data=request.data,
            partial=True,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        updated = serializer.save()
        if "phone_number" in serializer.validated_data:
            request.user.phone_number = updated.phone_number
            request.user.save(update_fields=["phone_number", "updated_at"])
        record_audit_log(
            actor=request.user,
            action="EMPLOYEE_SELF_PROFILE_UPDATED",
            target_model="Employee",
            target_id=updated.pk,
            description=f"Employee {updated.employee_id} updated permitted personal contact details.",
            request=request,
        )
        return Response(serializer.data)

