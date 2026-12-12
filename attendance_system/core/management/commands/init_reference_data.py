from decimal import Decimal
from django.core.management.base import BaseCommand
from django.db import transaction
from biometrics.models import BiometricDevice
from leave_management.models import LeaveType


class Command(BaseCommand):
    help = "Initializes required system reference data (Leave Types and simulated biometric terminal metadata) without mock employees or attendance."

    @transaction.atomic
    def handle(self, *args, **options):
        leave_types = [
            ("Casual Leave", "CL", Decimal("12.0"), True, False),
            ("Sick Leave", "SL", Decimal("10.0"), True, True),
            ("Earned Leave", "EL", Decimal("15.0"), True, False),
            ("Unpaid Leave", "UL", Decimal("0.0"), False, False),
        ]
        for name, code, days, paid, doc in leave_types:
            LeaveType.objects.get_or_create(
                code=code,
                defaults={
                    "name": name,
                    "default_annual_days": days,
                    "is_paid": paid,
                    "requires_document": doc,
                    "is_active": True,
                },
            )

        BiometricDevice.objects.get_or_create(
            device_id="SIM-FP-01",
            defaults={
                "name": "Development Fingerprint Terminal (Simulated)",
                "modality": BiometricDevice.Modality.FINGERPRINT,
                "provider_name": "SimulatedDevBiometricProvider",
                "external_reference": "DEV-SIM-FP-001",
                "location": "Simulated Terminal",
                "is_simulated": True,
                "is_active": True,
            },
        )

        self.stdout.write(self.style.SUCCESS("Initialized system reference leave types and simulated biometric device metadata."))
