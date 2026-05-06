from django.shortcuts import render, get_object_or_404, redirect
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods
from django.contrib.auth.decorators import login_required
import json
from .models import Conversation, Message
from .ai_service import JarvisAI

def home(request):
    return render(request, 'index.html')

def chat_view(request, conversation_id=None):
    if conversation_id:
        try:
            conversation = get_object_or_404(Conversation, id=conversation_id)
        except:
            conversation = Conversation.objects.create(title="New Conversation")
    else:
        # Always create new conversation for /chat/
        conversation = Conversation.objects.create(title=f"Chat #{Conversation.objects.count() + 1}")
    
    return render(request, 'chat.html', {'conversation': conversation})

@csrf_exempt
@require_http_methods(["POST"])
def get_ai_response(request):
    try:
        data = json.loads(request.body)
        user_message = data.get('message', '').strip()
        
        if not user_message:
            return JsonResponse({'error': 'No message provided'}, status=400)
        
        ai_service = JarvisAI()
        ai_response = ai_service.process_command(user_message)
        
        # Save to database
        conversation_id = data.get('conversation_id')
        if conversation_id:
            conversation = Conversation.objects.get(id=conversation_id)
            Message.objects.create(
                conversation=conversation,
                user="User",
                content=user_message,
                is_user=True
            )
            Message.objects.create(
                conversation=conversation,
                user="J.A.R.V.I.S.",
                content=ai_response,
                is_user=False
            )
        
        return JsonResponse({
            'response': ai_response,
            'timestamp': str(ai_response)
        })
    except Exception as e:
        return JsonResponse({'error': str(e)}, status=500)

def get_conversation(request, conversation_id):
    try:
        conversation = get_object_or_404(Conversation, id=conversation_id)
        messages = conversation.messages.all()
        messages_data = [{
            'user': msg.user,
            'content': msg.content,
            'is_user': msg.is_user,
            'timestamp': msg.timestamp.isoformat()
        } for msg in messages]
        
        return JsonResponse({
            'conversation': {
                'id': conversation.id,
                'title': conversation.title,
                'messages': messages_data
            }
        })
    except:
        return JsonResponse({'error': 'Conversation not found'}, status=404)