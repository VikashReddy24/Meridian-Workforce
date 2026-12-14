import os
from django.core.management.base import BaseCommand
from core.demo_seed import seed_demo_workspace


class Command(BaseCommand):
    help = (
        "Safely seeds repeatable, non-destructive demo/test accounts with unique per-account "
        "initial passwords (securely hashed) and realistic enterprise attendance data."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            "--if-env",
            action="store_true",
            help="Run only when ENABLE_DEMO_SEED=true.",
        )
        parser.add_argument(
            "--reset-demo-passwords",
            action="store_true",
            help="Rotate non-admin demo account passwords with fresh unique random passwords.",
        )

    def handle(self, *args, **options):
        if options.get("if_env"):
            enabled = os.environ.get("ENABLE_DEMO_SEED", "").strip().lower() in ("1", "true", "yes", "on")
            if not enabled:
                self.stdout.write("Skipping demo seed (ENABLE_DEMO_SEED is not enabled).")
                return

        result = seed_demo_workspace(
            reset_existing_demo_passwords=bool(options.get("reset_demo_passwords")),
            stdout=self.stdout,
        )

        self.stdout.write(
            self.style.SUCCESS(
                f"Demo dataset synced safely ({result['departments_count']} departments, "
                f"{result['shifts_count']} shifts, {result['employees_count']} employee/HR profiles)."
            )
        )

        creds = result["one_time_credentials"]
        if creds:
            self.stdout.write("One-time initial demo credentials (stored hashed in Django; not saved in plaintext):")
            for item in creds:
                rotate_note = " | must change password on first login" if item["must_change_password"] else ""
                self.stdout.write(
                    f"  - [{item['credential_event']}] [{item['role']}] {item['employee_id']} | "
                    f"{item['email']} | password: {item['initial_password']}{rotate_note}"
                )
        else:
            self.stdout.write("All demo user accounts already existed and were preserved without modification.")
