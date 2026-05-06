class JarvisAI {
    constructor() {
        this.conversationId = document.getElementById('conversationId')?.value || null;
        this.chatMessages = document.getElementById('chatMessages');
        this.messageInput = document.getElementById('messageInput');
        this.sendBtn = document.getElementById('sendBtn');
        this.voiceBtn = document.getElementById('voiceBtn');
        this.voiceStatus = document.getElementById('voiceStatus');
        this.newChatBtn = document.getElementById('newChat');
        
        this.recognition = null;
        this.synth = window.speechSynthesis;
        this.isListening = false;
        
        this.init();
    }
    
    init() {
        this.loadConversation();
        this.bindEvents();
        this.initSpeechRecognition();
        this.initSpeechSynthesis();
        this.typewriterEffect();
        
        // Welcome message
        setTimeout(() => {
            this.speak("J.A.R.V.I.S. online and ready, sir.");
        }, 1000);
    }
    
    bindEvents() {
        if (this.sendBtn) this.sendBtn.addEventListener('click', () => this.sendMessage());
        if (this.messageInput) {
            this.messageInput.addEventListener('keypress', (e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault();
                    this.sendMessage();
                }
            });
        }
        if (this.voiceBtn) this.voiceBtn.addEventListener('click', () => this.toggleVoice());
        if (this.newChatBtn) this.newChatBtn.addEventListener('click', () => this.newConversation());
        
        // Auto-focus input
        if (this.messageInput) this.messageInput.focus();
    }
    
    async loadConversation() {
        if (!this.conversationId) return;
        
        try {
            const response = await fetch(`/api/conversation/${this.conversationId}/`);
            if (response.ok) {
                const data = await response.json();
                this.displayMessages(data.conversation.messages);
            }
        } catch (error) {
            console.log('New conversation');
        }
    }
    
    displayMessages(messages) {
        if (!this.chatMessages) return;
        this.chatMessages.innerHTML = '';
        messages.forEach(msg => {
            this.addMessage(msg.content, msg.is_user, msg.timestamp);
        });
        this.scrollToBottom();
    }
    
    async sendMessage() {
        const message = this.messageInput?.value?.trim();
        if (!message || !this.conversationId) return;
        
        // Add user message immediately
        this.addMessage(message, true);
        this.messageInput.value = '';
        
        // Disable input during AI response
        if (this.messageInput) this.messageInput.disabled = true;
        
        try {
            const response = await fetch('/api/response/', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({
                    message: message,
                    conversation_id: this.conversationId
                })
            });
            
            const data = await response.json();
            if (data.response) {
                this.addMessage(data.response, false);
                this.speak(data.response);
            } else {
                this.addMessage("Sir, I apologize. Please try again.", false);
            }
        } catch (error) {
            console.error('AI Error:', error);
            this.addMessage("Sir, connectivity issue. Please check your internet.", false);
        } finally {
            // Re-enable input
            if (this.messageInput) this.messageInput.disabled = false;
            if (this.messageInput) this.messageInput.focus();
        }
    }
    
    addMessage(content, isUser, timestamp = new Date().toISOString()) {
        if (!this.chatMessages) return;
        
        const messageDiv = document.createElement('div');
        messageDiv.className = `message ${isUser ? 'user-message' : 'ai-message'}`;
        
        const time = new Date(timestamp).toLocaleTimeString([], {hour: '2-digit', minute:'2-digit'});
        
        messageDiv.innerHTML = `
            <div class="message-content">
                <div class="message-bubble">${this.formatMessage(content)}</div>
                <span class="message-time">${time}</span>
            </div>
        `;
        
        this.chatMessages.appendChild(messageDiv);
        this.scrollToBottom();
    }
    
    formatMessage(content) {
        return content
            .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
            .replace(/\*(.*?)\*/g, '<em>$1</em>')
            .replace(/`(.*?)`/g, '<code>$1</code>')
            .replace(/\n/g, '<br>')
            .replace(/https?:\/\/[^\s]+/g, '<a href="$&" target="_blank" style="color:#00d4ff;">$&</a>');
    }
    
    scrollToBottom() {
        if (this.chatMessages) {
            this.chatMessages.scrollTop = this.chatMessages.scrollHeight;
        }
    }
    
    // ✅ FIXED VOICE RECOGNITION (Complete)
    initSpeechRecognition() {
        if (!this.voiceBtn) return;
        
        const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
        if (!SpeechRecognition) {
            console.log('❌ Speech recognition not supported');
            this.voiceBtn.style.opacity = '0.5';
            this.voiceBtn.title = 'Voice not supported';
            return;
        }
        
        this.recognition = new SpeechRecognition();
        this.recognition.continuous = false;
        this.recognition.interimResults = false;
        this.recognition.lang = 'en-US';
        
        this.recognition.onstart = () => {
            this.isListening = true;
            this.voiceBtn.innerHTML = '<i class="fas fa-stop"></i>';
            this.voiceBtn.classList.add('listening');
            if (this.voiceStatus) {
                this.voiceStatus.textContent = '🎤 Listening... Speak now!';
                this.voiceStatus.className = 'voice-status listening';
            }
        };
        
        this.recognition.onresult = (event) => {
            const transcript = event.results[0][0].transcript;
            console.log('🎤 Heard:', transcript);
            if (this.messageInput) {
                this.messageInput.value = transcript;
                this.messageInput.focus();
                // Auto-send
                setTimeout(() => this.sendMessage(), 800);
            }
        };
        
        this.recognition.onerror = (event) => {
            console.error('Voice error:', event.error);
            this.stopListening();
            let errorMsg = 'Voice error occurred';
            if (event.error === 'not-allowed') errorMsg = 'Microphone blocked';
            if (event.error === 'no-speech') errorMsg = 'No speech detected';
            if (event.error === 'network') errorMsg = 'Network error';
            
            if (this.voiceStatus) {
                this.voiceStatus.textContent = `❌ ${errorMsg}`;
                this.voiceStatus.className = 'voice-status error';
                setTimeout(() => {
                    this.voiceStatus.textContent = 'Click mic to speak';
                    this.voiceStatus.className = 'voice-status';
                }, 4000);
            }
        };
        
        this.recognition.onend = () => {
            this.stopListening();
        };
        
        console.log('✅ Voice recognition ready');
    }
    
    toggleVoice() {
        if (!this.recognition) {
            alert('Voice not supported in this browser');
            return;
        }
        
        if (this.isListening) {
            this.recognition.stop();
        } else {
            // Request mic permission
            navigator.mediaDevices.getUserMedia({ audio: true })
                .then(stream => {
                    stream.getTracks().forEach(track => track.stop()); // Stop immediately
                    this.recognition.start();
                })
                .catch(err => {
                    console.error('Mic permission denied:', err);
                    if (this.voiceStatus) {
                        this.voiceStatus.textContent = '❌ Please allow microphone access';
                        this.voiceStatus.className = 'voice-status error';
                    }
                });
        }
    }
    
    stopListening() {
        if (this.recognition && this.isListening) {
            this.recognition.stop();
        }
        this.isListening = false;
        if (this.voiceBtn) {
            this.voiceBtn.innerHTML = '<i class="fas fa-microphone"></i>';
            this.voiceBtn.classList.remove('listening');
        }
        if (this.voiceStatus) {
            this.voiceStatus.textContent = 'Click & speak';
            this.voiceStatus.className = 'voice-status';
        }
    }
    
    // ✅ FIXED SPEECH SYNTHESIS
    initSpeechSynthesis() {
        if (!this.synth) {
            console.log('Speech synthesis not supported');
            return;
        }
        
        // Pre-load voices
        this.synth.onvoiceschanged = () => {
            console.log('Voices loaded:', this.synth.getVoices().length);
        };
    }
    
    speak(text) {
        if (!this.synth) return;
        
        // Cancel previous speech
        this.synth.cancel();
        
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.rate = 0.95;      // Natural speed
        utterance.pitch = 1.05;      // Slightly higher (British)
        utterance.volume = 0.9;
        
        // Prefer British voices
        const voices = this.synth.getVoices();
        const britishVoice = voices.find(voice => 
            voice.lang.startsWith('en-GB') || 
            voice.name.toLowerCase().includes('uk') ||
            voice.name.toLowerCase().includes('british')
        ) || voices.find(voice => voice.lang.startsWith('en'));
        
        if (britishVoice) {
            utterance.voice = britishVoice;
        }
        
        utterance.onend = () => {
            console.log('Speech finished');
        };
        
        utterance.onerror = (e) => {
            console.error('Speech error:', e);
        };
        
        this.synth.speak(utterance);
        console.log('🔊 Speaking:', text.substring(0, 50) + '...');
    }
    
    typewriterEffect() {
        if (!this.chatMessages) return;
        
        const observer = new MutationObserver((mutations) => {
            mutations.forEach((mutation) => {
                if (mutation.type === 'childList') {
                    const aiMessages = this.chatMessages.querySelectorAll('.ai-message:not(.typed)');
                    aiMessages.forEach(msg => {
                        const bubble = msg.querySelector('.message-bubble');
                        if (bubble && !msg.classList.contains('typed')) {
                            this.typeWriter(bubble, bubble.textContent);
                            msg.classList.add('typed');
                        }
                    });
                }
            });
        });
        
        observer.observe(this.chatMessages, { childList: true, subtree: true });
    }
    
    typeWriter(element, text) {
        element.innerHTML = '';
        let i = 0;
        
        const type = () => {
            if (i < text.length) {
                element.innerHTML += text.charAt(i);
                i++;
                setTimeout(type, 25 + Math.random() * 15); // Natural typing
            }
        };
        type();
    }
    
    newConversation() {
        if (confirm('Start new conversation? Unsaved chat will be lost.')) {
            window.location.href = '/chat/';
        }
    }
    
    // Cleanup
    destroy() {
        if (this.recognition) this.recognition.stop();
        if (this.synth) this.synth.cancel();
    }
}

// ✅ GLOBAL INITIALIZATION
let jarvis = null;

document.addEventListener('DOMContentLoaded', () => {
    jarvis = new JarvisAI();
    
    // Cleanup on page unload
    window.addEventListener('beforeunload', () => {
        if (jarvis) jarvis.destroy();
    });
});

// PWA Service Worker
if ('serviceWorker' in navigator) {
    navigator.serviceWorker.register('/sw.js')
        .catch(err => console.log('SW registration failed'));
}