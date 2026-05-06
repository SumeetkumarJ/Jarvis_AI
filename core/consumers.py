import json
from channels.generic.websocket import AsyncWebsocketConsumer
from .ai_service import JarvisAI

class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.conversation_id = self.scope['url_route']['kwargs']['conversation_id']
        self.ai_service = JarvisAI()
        await self.accept()

    async def disconnect(self, close_code):
        pass

    async def receive(self, text_data):
        data = json.loads(text_data)
        message = data['message']
        
        response = self.ai_service.process_command(message)
        
        await self.send(text_data=json.dumps({
            'message': response,
            'is_user': False
        }))