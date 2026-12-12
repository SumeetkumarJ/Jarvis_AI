from django.conf import settings
from django.db import models


class Owned(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, null=True, blank=True
    )
    guest = models.UUIDField(null=True, blank=True, db_index=True)

    class Meta:
        abstract = True


class Conversation(Owned):
    title = models.CharField(max_length=200, default="New Conversation")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        db_table = "core_conversation"

    def __str__(self):
        return self.title


class Message(models.Model):
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE, related_name="messages"
    )
    user = models.CharField(max_length=100, default="User")
    content = models.TextField()
    is_user = models.BooleanField(default=True)
    timestamp = models.DateTimeField(auto_now_add=True)
    voice_data = models.TextField(blank=True, null=True)
    sources = models.JSONField(default=list, blank=True)
    include_in_context = models.BooleanField(default=False)

    class Meta:
        ordering = ["timestamp", "id"]
        db_table = "core_message"

    def __str__(self):
        return f"{self.user}: {self.content[:50]}"


class Task(Owned):
    title = models.CharField(max_length=300)
    completed = models.BooleanField(default=False)

    class Meta:
        ordering = ["completed", "id"]
