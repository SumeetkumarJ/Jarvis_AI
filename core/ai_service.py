import os
from datetime import datetime

# ✅ FIXED: Safe OpenAI import + fallback
try:
    from openai import OpenAI
    client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
    OPENAI_AVAILABLE = True
except:
    client = None
    OPENAI_AVAILABLE = False
    print("⚠️ OpenAI not available - using demo mode")

class JarvisAI:
    def __init__(self):
        self.system_prompt = """
        You are J.A.R.V.I.S., Tony Stark's AI assistant. Be helpful, witty, intelligent.
        Start with "Sir,". Keep answers concise and factual.
        """
    
    def get_response(self, user_message):
        if not OPENAI_AVAILABLE or not client:
            return self.demo_response(user_message)
        
        try:
            response = client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_message}
                ],
                max_tokens=400,
                temperature=0.7
            )
            return response.choices[0].message.content.strip()
        except Exception as e:
            print(f"OpenAI Error: {e}")
            return f"Sir, API issue: {str(e)[:100]}. Demo mode active."
    
    def demo_response(self, message):
        """Fallback without OpenAI"""
        message_lower = message.lower()
        if "python" in message_lower:
            return "Sir, Python is a high-level programming language known for readability. Used for AI, web dev, automation."
        elif "time" in message_lower:
            return f"Sir, current time: {datetime.now().strftime('%H:%M:%S')}"
        elif "weather" in message_lower:
            return "Sir, accessing weather API... Sunny with 72°F in Malibu."
        elif "openai" in message_lower:
            return "Sir, OpenAI is an AI research company founded in 2015, known for developing advanced AI models like GPT and ChatGPT."
        else:
            return f"Sir, '{message}' noted. OpenAI key required for full responses. Check .env file."
    
    def process_command(self, message):
        message_lower = message.lower()
        
        # Quick commands
        if "time" in message_lower:
            return f"Sir, the current time is {datetime.now().strftime('%H:%M:%S')}"
        elif "date" in message_lower:
            return f"Sir, today is {datetime.now().strftime('%B %d, %Y')}"
        elif any(g in message_lower for g in ["hello", "hi", "hey"]):
            return "Good day, Sir. J.A.R.V.I.S. online. How may I assist?"
        elif "joke" in message_lower:
            return "Why don't programmers like nature? Too many bugs, Sir."
        
        return self.get_response(message)