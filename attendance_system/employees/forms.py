from django import forms
from django.contrib.auth.password_validation import validate_password
from accounts.models import CustomUser
from .models import Employee


class EmployeeCreateForm(forms.ModelForm):
    password = forms.CharField(
        label="Initial Password",
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Initial secure password"}),
        help_text="Minimum 8 characters. Employee must change this password on first login.",
    )

    class Meta:
        model = Employee
        fields = [
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "profile_photo",
            "department",
            "designation",
            "address",
            "date_of_joining",
            "employment_status",
            "assigned_role",
            "emergency_contact",
        ]
        widgets = {
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control", "placeholder": "employee@company.com"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control"}),
            "profile_photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "designation": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "date_of_joining": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "employment_status": forms.Select(attrs={"class": "form-select"}),
            "assigned_role": forms.Select(attrs={"class": "form-select"}),
            "emergency_contact": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["assigned_role"].choices = [
            (CustomUser.Role.EMPLOYEE, "Employee"),
            (CustomUser.Role.HR_MANAGER, "HR Manager"),
        ]

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()
        if CustomUser.objects.filter(email__iexact=email).exists() or Employee.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError("An account with this email address already exists.")
        return email

    def clean_password(self):
        password = self.cleaned_data["password"]
        validate_password(password)
        return password


class EmployeeUpdateForm(forms.ModelForm):
    class Meta:
        model = Employee
        fields = [
            "employee_id",
            "first_name",
            "last_name",
            "email",
            "phone_number",
            "profile_photo",
            "department",
            "designation",
            "address",
            "date_of_joining",
            "employment_status",
            "assigned_role",
            "emergency_contact",
        ]
        widgets = {
            "employee_id": forms.TextInput(attrs={"class": "form-control", "readonly": "readonly"}),
            "first_name": forms.TextInput(attrs={"class": "form-control"}),
            "last_name": forms.TextInput(attrs={"class": "form-control"}),
            "email": forms.EmailInput(attrs={"class": "form-control"}),
            "phone_number": forms.TextInput(attrs={"class": "form-control"}),
            "profile_photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
            "department": forms.Select(attrs={"class": "form-select"}),
            "designation": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "date_of_joining": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "employment_status": forms.Select(attrs={"class": "form-select"}),
            "assigned_role": forms.Select(attrs={"class": "form-select"}),
            "emergency_contact": forms.TextInput(attrs={"class": "form-control"}),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["employee_id"].disabled = True
        self.fields["assigned_role"].choices = [
            (CustomUser.Role.EMPLOYEE, "Employee"),
            (CustomUser.Role.HR_MANAGER, "HR Manager"),
        ]


class EmployeeSelfUpdateForm(forms.ModelForm):
    """Permitted personal fields an employee may edit."""

    class Meta:
        model = Employee
        fields = ["phone_number", "address", "emergency_contact", "profile_photo"]
        widgets = {
            "phone_number": forms.TextInput(attrs={"class": "form-control"}),
            "address": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
            "emergency_contact": forms.TextInput(attrs={"class": "form-control"}),
            "profile_photo": forms.ClearableFileInput(attrs={"class": "form-control"}),
        }

