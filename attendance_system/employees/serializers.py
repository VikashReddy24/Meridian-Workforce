from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from rest_framework import serializers
from accounts.models import CustomUser
from .models import Employee, generate_next_employee_id


class EmployeeSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)
    department_code = serializers.CharField(source="department.code", read_only=True)
    must_change_password = serializers.BooleanField(source="user.must_change_password", read_only=True)
    password = serializers.CharField(write_only=True, required=False, style={"input_type": "password"})

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_id",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "phone_number",
            "profile_photo",
            "department",
            "department_name",
            "department_code",
            "designation",
            "address",
            "date_of_joining",
            "employment_status",
            "assigned_role",
            "emergency_contact",
            "must_change_password",
            "password",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "employee_id", "must_change_password", "created_at", "updated_at"]

    def validate_email(self, value):
        normalized = value.strip().lower()
        user_qs = CustomUser.objects.filter(email__iexact=normalized)
        emp_qs = Employee.objects.filter(email__iexact=normalized)
        if self.instance is not None:
            user_qs = user_qs.exclude(pk=self.instance.user_id)
            emp_qs = emp_qs.exclude(pk=self.instance.pk)
        if user_qs.exists() or emp_qs.exists():
            raise serializers.ValidationError("An account with this email address already exists.")
        return normalized

    def validate(self, attrs):
        request = self.context.get("request")
        role = attrs.get("assigned_role")

        if self.instance is None:
            if not attrs.get("password"):
                raise serializers.ValidationError({"password": "Initial password is required when creating an employee."})
            validate_password(attrs["password"])
            if role == CustomUser.Role.ADMIN:
                raise serializers.ValidationError(
                    {"assigned_role": "Additional Administrator accounts cannot be created via employee onboarding."}
                )
        else:
            if role is not None and role != self.instance.assigned_role:
                if request and not request.user.is_admin_role:
                    raise serializers.ValidationError(
                        {"assigned_role": "Only Administrators can modify an employee's system role."}
                    )
                if role == CustomUser.Role.ADMIN:
                    raise serializers.ValidationError(
                        {"assigned_role": "Administrator role cannot be assigned via the employee form."}
                    )
            if attrs.get("password"):
                validate_password(attrs["password"], user=self.instance.user)
        return attrs

    @transaction.atomic
    def create(self, validated_data):
        password = validated_data.pop("password")
        role = validated_data.get("assigned_role", CustomUser.Role.EMPLOYEE)
        if role not in (CustomUser.Role.EMPLOYEE, CustomUser.Role.HR_MANAGER):
            role = CustomUser.Role.EMPLOYEE
            validated_data["assigned_role"] = role

        generated_id = generate_next_employee_id()
        is_active = validated_data.get("employment_status", Employee.EmploymentStatus.ACTIVE) not in (
            Employee.EmploymentStatus.INACTIVE,
            Employee.EmploymentStatus.TERMINATED,
        )
        user = CustomUser.objects.create_user(
            email=validated_data["email"],
            password=password,
            first_name=validated_data["first_name"],
            last_name=validated_data["last_name"],
            role=role,
            phone_number=validated_data.get("phone_number", ""),
            is_active=is_active,
            is_staff=False,
            is_superuser=False,
            must_change_password=True,
        )
        employee = Employee.objects.create(user=user, employee_id=generated_id, **validated_data)
        return employee

    @transaction.atomic
    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        employee = super().update(instance, validated_data)
        user = employee.user
        user.first_name = employee.first_name
        user.last_name = employee.last_name
        user.email = employee.email
        user.username = employee.email
        user.phone_number = employee.phone_number
        user.role = employee.assigned_role
        user.is_active = employee.employment_status not in (
            Employee.EmploymentStatus.INACTIVE,
            Employee.EmploymentStatus.TERMINATED,
        )
        if password:
            validate_password(password, user=user)
            user.set_password(password)
            user.must_change_password = True
        user.save()
        return employee


class EmployeeSelfUpdateSerializer(serializers.ModelSerializer):
    full_name = serializers.CharField(read_only=True)
    department_name = serializers.CharField(source="department.name", read_only=True)

    class Meta:
        model = Employee
        fields = [
            "id",
            "employee_id",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "department_name",
            "designation",
            "date_of_joining",
            "employment_status",
            "assigned_role",
            "phone_number",
            "address",
            "emergency_contact",
            "profile_photo",
        ]
        read_only_fields = [
            "id",
            "employee_id",
            "first_name",
            "last_name",
            "full_name",
            "email",
            "department_name",
            "designation",
            "date_of_joining",
            "employment_status",
            "assigned_role",
        ]

