from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('chat/', views.chat_view, name='chat_new'),           # New chat
    path('chat/<int:conversation_id>/', views.chat_view, name='chat'),  # Existing
    path('api/response/', views.get_ai_response, name='get_response'),
    path('api/conversation/<int:conversation_id>/', views.get_conversation, name='get_conversation'),
]