from urllib.parse import urljoin

from django.conf import settings
from django.core.files.storage import Storage
from django.utils.deconstruct import deconstructible


@deconstructible
class TaskCommentAttachmentStorage(Storage):
    def __init__(self):
        self.bucket_name = settings.TASK_COMMENT_S3_BUCKET_NAME
        self.region_name = settings.TASK_COMMENT_S3_REGION_NAME
        self.endpoint_url = settings.TASK_COMMENT_S3_ENDPOINT_URL
        self.public_url = settings.TASK_COMMENT_S3_PUBLIC_URL
        self.querystring_expire = settings.TASK_COMMENT_S3_URL_EXPIRE_SECONDS

    def _client(self):
        import boto3

        return boto3.client(
            "s3",
            region_name=self.region_name,
            endpoint_url=self.endpoint_url or None,
            aws_access_key_id=settings.TASK_COMMENT_S3_ACCESS_KEY_ID,
            aws_secret_access_key=settings.TASK_COMMENT_S3_SECRET_ACCESS_KEY,
        )

    def _save(self, name, content):
        client = self._client()
        content_type = getattr(content, "content_type", None) or "application/octet-stream"
        client.upload_fileobj(
            content.file,
            self.bucket_name,
            name,
            ExtraArgs={
                "ContentType": content_type,
                "ContentDisposition": f'attachment; filename="{name.rsplit("/", 1)[-1]}"',
            },
        )
        return name

    def delete(self, name):
        if name:
            self._client().delete_object(Bucket=self.bucket_name, Key=name)

    def exists(self, name):
        if not name:
            return False
        try:
            self._client().head_object(Bucket=self.bucket_name, Key=name)
            return True
        except Exception:
            return False

    def url(self, name):
        if not name:
            return ""
        if self.public_url and not settings.TASK_COMMENT_S3_PRESIGN_URLS:
            return urljoin(f"{self.public_url.rstrip('/')}/", name)
        return self._client().generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket_name, "Key": name},
            ExpiresIn=self.querystring_expire,
        )
