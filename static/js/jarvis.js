'use strict';
const $ = selector => document.querySelector(selector);
const main = $('main');
const thread = $('#thread');
const promptBox = $('#prompt');
const notice = $('#notice');
const language = $('#language');
const audioButton = $('#audio');
const mic = $('#voice');
const wikiQuestions = $('#wikiQuestions');
let chatId = main.dataset.id || null;
let busy = false;
let listening = false;
let loaded = !chatId;

function element(tag, text, className) {
    const node = document.createElement(tag);
    if (text) node.textContent = text;
    if (className) node.className = className;
    return node;
}

function icon(name) {
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    const use = document.createElementNS(svg.namespaceURI, 'use');
    use.setAttribute('href', '#' + name);
    svg.append(use);
    return svg;
}

function iconButton(label, name) {
    const button = element('button', '', 'icon');
    button.title = label;
    button.setAttribute('aria-label', label);
    button.append(icon(name));
    return button;
}

async function api(path, method = 'GET', body) {
    const response = await fetch(path, {
        method, mode: 'same-origin',
        headers: {'Content-Type': 'application/json', 'X-CSRFToken': $('#ask input').value},
        body: body ? JSON.stringify(body) : undefined,
        signal: AbortSignal.timeout(200000),
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || 'Request failed. Refresh the page and try again.');
    return data;
}

function safeLink(label, address) {
    try {
        const url = new URL(address);
        if (['https:', 'http:'].includes(url.protocol)) {
            const link = element('a', label);
            link.href = url.href;
            link.target = '_blank';
            link.rel = 'noopener noreferrer';
            return link;
        }
    } catch { /* Render invalid links as text. */ }
    return document.createTextNode(label);
}

// Build text nodes even for code samples, persisted replies and provider citations.
function formatReply(parent, text) {
    const tokens = /\x60\x60\x60[^\n\x60]*\n([\s\S]*?)\x60\x60\x60|\x60([^\x60\n]+)\x60|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g;
    let pos = 0;
    for (const match of text.matchAll(tokens)) {
        parent.append(text.slice(pos, match.index));
        if (match[1] !== undefined) parent.append(element('pre', match[1]));
        else if (match[2]) parent.append(element('code', match[2]));
        else if (match[3]) parent.append(element('strong', match[3]));
        else parent.append(safeLink(match[4], match[5]));
        pos = match.index + match[0].length;
    }
    parent.append(text.slice(pos));
}

function addMessage({content, is_user, timestamp, sources = []}) {
    const item = element('article');
    if (is_user) {
        item.className = 'mine';
        item.textContent = content;
    } else {
        const author = element('div', '', 'author');
        const time = new Date(timestamp).toLocaleTimeString([], {hour:'2-digit', minute:'2-digit'});
        const copy = iconButton('Copy reply', 'copy');
        copy.onclick = async () => {
            try {
                await navigator.clipboard.writeText(content);
                copy.replaceChildren(icon('check'));
                setTimeout(() => copy.replaceChildren(icon('copy')), 1500);
            } catch { notice.textContent = 'Select the reply to copy it manually.'; }
        };
        author.append($('.brand img').cloneNode(), 'Jarvis', element('time', time), copy);
        item.append(author);
        formatReply(item, content);
        if (sources.length) {
            const links = element('div', '', 'sources');
            for (const source of sources) links.append(safeLink(source.title, source.url));
            item.append(links);
        }
    }
    thread.append(item);
    return item;
}

function updateComposer() {
    promptBox.style.height = 'auto';
    promptBox.style.height = Math.min(150, promptBox.scrollHeight) + 'px';
    $('#send').disabled = !loaded || busy || listening || !promptBox.value.trim();
    $('#delete').disabled = busy;
    mic.disabled = !recognition || busy || !loaded;
}

function recent(title) {
    const url = '/chat/' + chatId + '/';
    history.replaceState(null, '', url);
    $('#empty')?.remove();
    $('#history [aria-current]')?.remove();
    const link = element('a', '', 'row');
    link.href = url;
    link.setAttribute('aria-current', 'page');
    link.append(icon('chat'), element('span', title));
    $('#history').prepend(link);
}

async function loadChat() {
    if (!chatId) return;
    notice.textContent = 'Loading chat…';
    try {
        const data = await api('/api/conversation/' + chatId + '/');
        for (const message of data.conversation.messages) addMessage(message);
        loaded = true;
        thread.scrollTop = thread.scrollHeight;
        notice.textContent = '';
    } catch { notice.textContent = 'Could not load this chat. Refresh or start a new chat.'; }
    updateComposer();
}

$('#ask').onsubmit = async event => {
    event.preventDefault();
    const message = promptBox.value.trim();
    if (!message || busy || listening || !loaded) return;
    busy = true;
    main.classList.remove('fresh');
    const item = addMessage({content:message, is_user:true});
    thread.scrollTop = thread.scrollHeight;
    promptBox.value = '';
    promptBox.readOnly = true;
    notice.textContent = 'Jarvis is thinking…';
    updateComposer();
    try {
        const timezone = Intl.DateTimeFormat().resolvedOptions().timeZone || 'UTC';
        const data = await api('/api/response/', 'POST', {
            message, conversation_id:chatId, timezone, wiki_questions:wikiQuestions?.checked,
        });
        chatId = data.conversation_id;
        recent(data.title);
        const reply = addMessage({...data, content:data.response});
        reply.scrollIntoView({block:reply.offsetHeight > thread.clientHeight ? 'start' : 'nearest'});
        notice.textContent = '';
        if (data.tasks_changed) refreshTasks();
        if ($('#localMode')) checkModel();
        if (audioButton.ariaPressed === 'true') speak(data.response);
    } catch (error) {
        item.remove();
        if (!chatId) main.classList.add('fresh');
        promptBox.value = message;
        notice.textContent = error.message + ' Your message is back in the editor.';
    } finally {
        busy = false;
        promptBox.readOnly = false;
        updateComposer();
        promptBox.focus({preventScroll:true});
    }
};
promptBox.oninput = updateComposer;
promptBox.onkeydown = event => {
    if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
        event.preventDefault();
        $('#ask').requestSubmit();
    }
};
for (const button of document.querySelectorAll('[data-prompt]')) {
    button.onclick = () => {
        promptBox.value = button.dataset.prompt;
        updateComposer();
        promptBox.focus();
    };
}
$('#delete').onclick = async () => {
    if (!chatId || busy || !confirm('Delete this chat and all its messages? Your tasks will stay.')) return;
    try {
        await api('/api/conversation/' + chatId + '/', 'DELETE');
        location.replace('/chat/');
    } catch (error) { notice.textContent = error.message; }
};

function sidebar(open) {
    $('#app').classList.toggle('expanded', open);
    $('#app').classList.toggle('collapsed', !open);
}
$('#expand').onclick = () => sidebar(true);
$('#collapse').onclick = $('#shade').onclick = () => sidebar(false);
document.addEventListener('keydown', e => {
    if (e.key === 'Escape' && !$('dialog[open]') && $('#app').classList.contains('expanded')) sidebar(false);
});
for (const button of document.querySelectorAll('.settings')) {
    button.onclick = () => {
        $('#preferences').showModal();
        checkModel();
    };
}

async function checkModel() {
    const button = $('#checkModel');
    if (!button || button.disabled) return;
    button.disabled = true;
    let state;
    try {
        state = (await api('/api/assistant/')).status;
    } catch { state = 'unknown'; }
    const ready = state === 'ready';
    $('#localMode').textContent = ready ? 'Ollama' : 'AI unavailable';
    $('.mode').classList.toggle('unavailable', !ready);
    $('#localStatus').textContent = {
        ready: 'Model installed. The first reply may take longer while it loads.',
        missing: 'Ollama is connected but the configured model is missing.',
        offline: 'Jarvis could not connect to Ollama.',
    }[state] || 'Unable to check the model. Refresh this page.';
    $('#localHelp').hidden = ready;
    button.disabled = false;
}
if ($('#checkModel')) {
    $('#checkModel').onclick = checkModel;
    checkModel();
}

async function refreshTasks() {
    try {
        const {tasks} = await api('/api/tasks/');
        $('#count').textContent = tasks.filter(t => !t.completed).length;
        $('#list').replaceChildren();
        if (!tasks.length) $('#list').append(element('p', 'No tasks yet.'));
        for (const task of tasks) {
            const row = element('div', '', 'task');
            const checkbox = element('input');
            checkbox.type = 'checkbox';
            checkbox.checked = task.completed;
            checkbox.id = 'task-' + task.id;
            const label = element('label', task.title);
            label.htmlFor = checkbox.id;
            const remove = iconButton('Delete task', 'trash');
            checkbox.onchange = () => changeTask(task.id, 'PATCH', {completed:checkbox.checked});
            remove.onclick = () => {
                if (confirm('Delete this task?')) changeTask(task.id, 'DELETE');
            };
            row.append(checkbox, label, remove);
            $('#list').append(row);
        }
    } catch { $('#taskError').textContent = 'Could not load tasks.'; }
}
async function changeTask(id, method, data) {
    $('#taskError').textContent = '';
    try {
        await api('/api/tasks/' + (id ? id + '/' : ''), method, data);
        if (!id) $('#taskForm').reset();
    } catch (error) { $('#taskError').textContent = error.message; }
    await refreshTasks();
}
$('#openTasks').onclick = () => {
    $('#tasks').showModal();
    refreshTasks();
};
$('#taskForm').onsubmit = event => {
    event.preventDefault();
    changeTask(null, 'POST', {title:$('#taskForm input').value});
};

// Voice is opt-in. A transcript is always editable before sending.
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
const recognition = Recognition && window.isSecureContext ? new Recognition() : null;
if (!recognition) mic.title = 'Dictation needs a supported browser on localhost or HTTPS.';
else {
    recognition.onresult = event => {
        promptBox.value = (promptBox.value + ' ' + event.results[0][0].transcript).trim();
        notice.textContent = 'Review the transcript, then send.';
        promptBox.focus();
    };
    recognition.onerror = event => {
        notice.textContent = event.error === 'not-allowed' ? 'Allow microphone access to dictate.' :
            'Dictation stopped. Please try again or type your message.';
    };
    recognition.onend = () => {
        listening = false;
        mic.classList.remove('listening');
        mic.setAttribute('aria-label', 'Dictate a message');
        if (notice.textContent === 'Listening…') notice.textContent = '';
        updateComposer();
    };
    mic.onclick = () => {
        if (listening) return recognition.stop();
        window.speechSynthesis?.cancel();
        recognition.lang = language.value;
        try { recognition.start(); }
        catch { notice.textContent = 'Could not start dictation.'; return; }
        listening = true;
        mic.classList.add('listening');
        mic.setAttribute('aria-label', 'Stop dictation');
        notice.textContent = 'Listening…';
        updateComposer();
    };
}
function speak(text) {
    try {
        speechSynthesis.cancel();
        const utterance = new SpeechSynthesisUtterance(text);
        utterance.lang = language.value;
        speechSynthesis.speak(utterance);
    } catch { notice.textContent = 'Voice playback unavailable.'; }
}
audioButton.disabled = !window.speechSynthesis;
audioButton.onclick = () => {
    const enabled = audioButton.ariaPressed !== 'true';
    audioButton.ariaPressed = String(enabled);
    audioButton.title = enabled ? 'Mute replies' : 'Read replies aloud';
    audioButton.replaceChildren(icon(enabled ? 'sound' : 'mute'));
    if (!enabled) speechSynthesis.cancel();
};
try {
    if (wikiQuestions) {
        const syncWiki = () => {
            $('footer button').textContent = wikiQuestions.checked ? 'Wikipedia answers on' : 'Enable Wikipedia answers';
        };
        wikiQuestions.checked = localStorage.getItem('jarvis-wiki') === 'true';
        syncWiki();
        wikiQuestions.onchange = () => {
            syncWiki();
            localStorage.setItem('jarvis-wiki', wikiQuestions.checked);
        };
    }
    language.value = localStorage.getItem('jarvis-language') || 'en-IN';
    language.onchange = () => localStorage.setItem('jarvis-language', language.value);
} catch { /* Storage is optional. */ }
window.addEventListener('pagehide', () => {
    if (listening) recognition.abort();
    window.speechSynthesis?.cancel();
});
updateComposer();
loadChat();
