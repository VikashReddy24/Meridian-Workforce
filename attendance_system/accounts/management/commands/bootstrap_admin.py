import getpass
import os
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from accounts.models import CustomUser


class Command(BaseCommand):
    help = "Creates the single initial Administrator account securely via environment variables or interactive prompt."

    def add_arguments(self, parser):
        parser.add_argument("--email", type=str, help="Administrator email address (or set INITIAL_ADMIN_EMAIL).")
        parser.add_argument("--first-name", type=str, default="System")
        parser.add_argument("--last-name", type=str, default="Administrator")
        parser.add_argument(
            "--from-env-if-set",
            action="store_true",
            help="Create initial admin non-interactively only if INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD are set.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        if CustomUser.objects.filter(role=CustomUser.Role.ADMIN).exists() or CustomUser.objects.filter(is_superuser=True).exists():
            self.stdout.write(self.style.WARNING("An initial administrator account already exists. No duplicate admin was created."))
            return

        from_env_only = bool(options.get("from_env_if_set"))
        email = (options.get("email") or os.environ.get("INITIAL_ADMIN_EMAIL") or "").strip().lower()
        password = os.environ.get("INITIAL_ADMIN_PASSWORD") or ""

        if from_env_only:
            if not email or not password:
                self.stdout.write(
                    self.style.WARNING(
                        "Skipping automatic admin bootstrap: set INITIAL_ADMIN_EMAIL and INITIAL_ADMIN_PASSWORD or run `python manage.py bootstrap_admin`."
                    )
                )
                return
        else:
            if not email:
                email = input("Initial Administrator Email: ").strip().lower()
            if not email:
                raise CommandError("Administrator email is required.")

            if not password:
                password = getpass.getpass("Initial Administrator Password: ")
                confirm = getpass.getpass("Confirm Password: ")
                if password != confirm:
                    raise CommandError("Passwords do not match.")

            if not password:
                raise CommandError("Administrator password cannot be empty.")

        try:
            validate_password(password)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc

        admin_user = CustomUser.objects.create_superuser(
            email=email,
            password=password,
            first_name=options.get("first_name", "System"),
            last_name=options.get("last_name", "Administrator"),
            role=CustomUser.Role.ADMIN,
            must_change_password=False,
        )
        self.stdout.write(self.style.SUCCESS(f"Created initial administrator account: {admin_user.email}"))
