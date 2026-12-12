from django.urls import path, register_converter
from django.urls.converters import IntConverter

from . import views


class ObjectId(IntConverter):
    regex = "[0-9]{1,18}"


register_converter(ObjectId, "object_id")

urlpatterns = [
    path("", views.chat_view, name="home"),
    path("chat/", views.chat_view, name="chat_new"),
    path("chat/<object_id:conversation_id>/", views.chat_view, name="chat"),
    path("api/assistant/", views.assistant_status, name="assistant_status"),
    path("api/response/", views.get_ai_response, name="get_response"),
    path(
        "api/conversation/<object_id:conversation_id>/",
        views.get_conversation,
        name="get_conversation",
    ),
    path("api/tasks/", views.tasks, name="tasks"),
    path("api/tasks/<object_id:task_id>/", views.task_detail, name="task_detail"),
]
