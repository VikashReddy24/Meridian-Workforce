from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count
from django.shortcuts import get_object_or_404, redirect, render
from rest_framework import generics, permissions
from accounts.models import CustomUser
from core.permissions import IsAdmin, IsAdminOrHR, role_required
from core.services import record_audit_log
from employees.models import Employee
from .forms import DepartmentForm
from .models import Department
from .serializers import DepartmentSerializer


@role_required(CustomUser.Role.ADMIN, CustomUser.Role.HR_MANAGER)
def department_list_view(request):
    departments = Department.objects.annotate(employee_count=Count("employees")).order_by("name")
    selected_dept = None
    dept_employees = []

    dept_id = request.GET.get("dept")
    if dept_id:
        selected_dept = get_object_or_404(Department, pk=dept_id)
        dept_employees = selected_dept.employees.all().order_by("employee_id")

    edit_id = request.GET.get("edit")
    edit_instance = get_object_or_404(Department, pk=edit_id) if edit_id else None
    form = DepartmentForm(instance=edit_instance)

    if request.method == "POST":
        if not request.user.is_admin_role:
            raise PermissionDenied("Only administrators can create or edit departments.")
        post_id = request.POST.get("department_id")
        instance = get_object_or_404(Department, pk=post_id) if post_id else None
        form = DepartmentForm(request.POST, instance=instance)
        if form.is_valid():
            dept = form.save()
            record_audit_log(
                actor=request.user,
                action="DEPARTMENT_SAVED",
                target_model="Department",
                target_id=dept.pk,
                description=f"Saved department {dept.name} ({dept.code}).",
                request=request,
            )
            messages.success(request, f"Department '{dept.name}' saved.")
            return redirect("department-list")
        messages.error(request, "Please fix the department form errors.")

    return render(
        request,
        "departments/department_list.html",
        {
            "departments": departments,
            "form": form,
            "edit_instance": edit_instance,
            "selected_dept": selected_dept,
            "dept_employees": dept_employees,
        },
    )


class DepartmentListCreateAPI(generics.ListCreateAPIView):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAdminOrHR()]
        return [IsAdmin()]

    def perform_create(self, serializer):
        dept = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="DEPARTMENT_CREATED_API",
            target_model="Department",
            target_id=dept.pk,
            description=f"Created department {dept.name} ({dept.code}).",
            request=self.request,
        )


class DepartmentDetailAPI(generics.RetrieveUpdateAPIView):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer

    def get_permissions(self):
        if self.request.method in permissions.SAFE_METHODS:
            return [IsAdminOrHR()]
        return [IsAdmin()]

    def perform_update(self, serializer):
        dept = serializer.save()
        record_audit_log(
            actor=self.request.user,
            action="DEPARTMENT_UPDATED_API",
            target_model="Department",
            target_id=dept.pk,
            description=f"Updated department {dept.name} ({dept.code}).",
            request=self.request,
        )

