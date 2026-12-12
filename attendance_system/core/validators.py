import os
from django.conf import settings
from django.core.exceptions import ValidationError


def validate_image_upload(uploaded_file):
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in settings.ALLOWED_IMAGE_EXTENSIONS:
        raise ValidationError("Unsupported image format. Allowed: JPG, JPEG, PNG, WEBP.")
    if uploaded_file.size > settings.MAX_UPLOAD_FILE_BYTES:
        raise ValidationError("Image exceeds maximum file size of 5 MB.")


def validate_document_upload(uploaded_file):
    ext = os.path.splitext(uploaded_file.name)[1].lower()
    if ext not in settings.ALLOWED_DOCUMENT_EXTENSIONS:
        raise ValidationError("Unsupported document format. Allowed: PDF, JPG, PNG, DOC, DOCX.")
    if uploaded_file.size > settings.MAX_UPLOAD_FILE_BYTES:
        raise ValidationError("Supporting document exceeds maximum file size of 5 MB.")
