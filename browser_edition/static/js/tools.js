'use strict';

function storeData() {
    return JSON.parse(localStorage.getItem('jarvis-v1') || '{"chats":[],"tasks":[],"next":1}');
}
function saveData(state) {
    try { localStorage.setItem('jarvis-v1', JSON.stringify(state)); }
    catch { throw new Error('Could not save. Allow site storage or clear space on your device.'); }
}
function task(state, title) {
    if (!title.trim() || title.length > 300) throw new Error('Use a task title of 1 to 300 characters.');
    const item = {id:state.next++, title:title.trim(), completed:false};
    state.tasks.push(item);
    return item;
}
async function api(path, method='GET', data={}) {
    let state = storeData();
    if (path.startsWith('/api/tasks/')) {
        const id = Number(path.split('/')[3]);
        if (method === 'POST') task(state, data.title);
        if (method === 'PATCH') {
            const t = state.tasks.find(t => t.id === id);
            if (t) t.completed = data.completed;
        }
        if (method === 'DELETE') state.tasks = state.tasks.filter(t => t.id !== id);
        if (method !== 'GET') saveData(state);
        return {tasks:state.tasks.sort((a,b) => a.completed - b.completed)};
    }
    if (path.startsWith('/api/conversation/')) {
        const id = path.split('/')[3];
        const conversation = state.chats.find(c => c.id === id);
        if (!conversation) throw new Error('This chat no longer exists.');
        if (method === 'DELETE') {
            state.chats = state.chats.filter(c => c.id !== id);
            saveData(state);
        }
        return {conversation};
    }
    const previous = state.chats.find(c => c.id === data.conversation_id);
    const message = data.message.trim();
    const chat = previous || {id:crypto.randomUUID(), title:message.slice(0,70), messages:[]};
    const spoken = {content:message,is_user:true,timestamp:new Date().toISOString()};
    const reply = await answer(message, chat, state, data.wiki_questions);
    if (!reply.tasks_changed) state = storeData();
    const latest = state.chats.find(c => c.id === chat.id);
    if (previous && !latest) throw new Error('This chat was deleted in another tab.');
    const entry = latest || chat;
    const timestamp = new Date().toISOString();
    spoken.task = !!reply.tasks_changed;
    entry.messages.push(spoken,{content:reply.response,is_user:false,sources:reply.sources || [],timestamp,task:spoken.task});
    state.chats = [entry, ...state.chats.filter(c => c.id !== chat.id)];
    saveData(state);
    return {...reply,timestamp,conversation_id:chat.id,title:chat.title};
}

// Arithmetic grammar only. Never evaluate a chat message as JavaScript.
function math(text) {
    let s = text.toLowerCase().replace(/^(calculate|compute|what is|what's)\s+/,'')
        .replace(/(\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+/g,'($1/100)*')
        .replace(/[×x]/g,'*').replaceAll('÷','/').replaceAll('−','-').replaceAll('**','^');
    if (s.length>160 || !/^[\d.() */^+-]+$/.test(s) || !/[*/^+-]/.test(s) || !/\d/.test(s)) return null;
    const tokens = s.match(/\d+(?:\.\d*)?|\.\d+|[^\s]/g);
    let i = 0;
    const take = t => tokens[i] === t && !!(++i);
    const invalid = () => { throw new Error('Check the expression and avoid division by zero.'); };
    function factor() {
        if (take('-')) return -factor();
        if (take('+')) return factor();
        let n;
        if (take('(')) {
            n = sum();
            if (!take(')')) invalid();
        } else n = Number(tokens[i++]);
        if (take('^')) n = Math.pow(n,factor());
        if (!Number.isFinite(n)) invalid();
        return n;
    }
    function product() {
        let n = factor();
        while (true) {
            if (take('*')) n *= factor();
            else if (take('/')) n /= factor();
            else return n;
        }
    }
    function sum() {
        let n = product();
        while (true) {
            if (take('+')) n += product();
            else if (take('-')) n -= product();
            else return n;
        }
    }
    const n = sum();
    if (i !== tokens.length || !Number.isFinite(n)) invalid();
    return String(Number(n.toPrecision(14)));
}

async function getJSON(url, params) {
    try {
        const r = await fetch(url+'?'+new URLSearchParams(params),{signal:AbortSignal.timeout(14000),referrerPolicy:'no-referrer'});
        if (!r.ok) throw new Error();
        return await r.json();
    } catch { throw new Error('The lookup service is unavailable. Check your connection and try again.'); }
}

async function weather(city) {
    const place = (await getJSON('https://geocoding-api.open-meteo.com/v1/search',{name:city,count:1})).results?.[0];
    if (!place) throw new Error('City not found. Try another spelling.');
    const {latitude,longitude} = place;
    const {current:c} = await getJSON('https://api.open-meteo.com/v1/forecast',{latitude,longitude,timezone:'auto',current:'temperature_2m,apparent_temperature,relative_humidity_2m,wind_speed_10m'});
    return {response:[place.name,place.admin1,place.country].filter(Boolean).join(', ')+ ' · '+c.time.replace('T',' ')+' local time\n'+
        c.temperature_2m+'°C, feels like '+c.apparent_temperature+'°C. Humidity '+c.relative_humidity_2m+'%, wind '+c.wind_speed_10m+' km/h.',
        sources:[{title:'Open-Meteo',url:'https://open-meteo.com/'}]};
}

async function wiki(topic) {
    const r = await getJSON('https://en.wikipedia.org/w/api.php',{action:'query',origin:'*',format:'json',formatversion:2,
        generator:'search',gsrsearch:topic,gsrlimit:1,prop:'extracts',exintro:1,explaintext:1,exchars:850});
    const page = r.query?.pages?.[0];
    if (!page?.extract) throw new Error('No Wikipedia summary found. Try a more specific topic.');
    return {response:page.extract.trim(),sources:[{title:'Wikipedia · '+page.title,url:'https://en.wikipedia.org/?curid='+page.pageid},
        {title:'CC BY-SA 4.0',url:'https://creativecommons.org/licenses/by-sa/4.0/'}]};
}

async function answer(message, chat, state, useWiki) {
    const text = message.replace(/^(?:hey )?jarvis[,!:]?\s+/i,'').trim();
    const phrase = text.replace(/[?!. ]+$/,'').replaceAll('’',"'");
    const result = response => ({response});
    const taskResult = response => ({response,tasks_changed:true});
    let match;
    if ((match = /^(?:add (?:a )?task|new task|todo)(?:\s*:\s*|\s+)(.+)$/i.exec(text))) {
        const created = task(state,match[1]);
        return taskResult('Added task #'+created.id+': '+created.title);
    }
    if (/^(?:(?:show|list|view)(?: me)? )?(?:my )?(?:tasks|to-do list)$/i.test(phrase)) {
        return taskResult(state.tasks.filter(t=>!t.completed).map(t=>'#'+t.id+'  '+t.title).join('\n') || 'You have no open tasks.');
    }
    if ((match=/^(?:complete|finish|done) task #?(\d+)$/i.exec(phrase))) {
        const item = state.tasks.find(t => t.id === Number(match[1]) && !t.completed);
        if (!item) return taskResult('I couldn’t find that open task.');
        item.completed = true;
        return taskResult('Completed task #'+item.id+'.');
    }
    if (/^(?:hi|hello|hey|jarvis|hey jarvis|hello jarvis)$/i.test(phrase)) return result('Hi, I’m Jarvis. What can I help you with?');
    if (/^(?:help|what can you do|who are you)$/i.test(phrase)) return result('I’m Jarvis. Try one of these:\n• Add task: Review my notes\n• Show my tasks\n• What is 18% of 1250?\n• Weather in Bengaluru\n• Look up machine learning\n\nOpen Settings to choose a model for other questions.');
    if (/^(?:time|current time|what time is it|what(?: is|\x27s) the (?:current )?time|tell me the time)$/i.test(phrase)) return result(new Date().toLocaleTimeString([],{hour:'numeric',minute:'2-digit',timeZoneName:'short'}));
    if (/^(?:date|(?:what(?: is|\x27s) )?(?:today\x27s |the )date|what day is it(?: today)?)$/i.test(phrase)) return result(new Date().toLocaleDateString([],{dateStyle:'full'}));
    if (/^(?:joke|tell me a joke|make me laugh)$/i.test(phrase)) return result('Why do programmers prefer dark mode? Light attracts bugs.');
    if (/^(?:weather|weather today|what(?: is|\x27s) the weather)$/i.test(phrase)) return result('Try “Weather in Kalaburagi”.');
    if ((match=/^(?:(?:what|how)(?: is|\x27s) (?:the )?)?(?:current )?weather(?: like)? (?:in|for) (.{2,80}?)(?: today| right now)?$/i.exec(phrase)) && !/\b(tomorrow|next|yesterday|forecast)\b/i.test(phrase)) return weather(match[1]);
    if ((match=/^(?:look up|wiki|wikipedia) (.{1,200})$/i.exec(phrase))) return wiki(match[1]);
    const value = math(phrase);
    if (value !== null) return result(value);
    if (useWiki && (match=/^(?:(?:what|who)(?: is| are| was| were|\x27s)|define|explain|tell me about) (.{2,150})$/i.exec(phrase)) && !/\b(my|your|our|me|we|you)\b/i.test(phrase)) return wiki(match[1]);
    return result(await generate(message,chat));
}

let activeMode = localStorage.getItem('jarvis-mode') || 'tools';
let engine, loading;
const endpoint = 'http://127.0.0.1:11434/api/';

function modeLabel() {
    const tools = activeMode === 'tools';
    $('#localMode').textContent = tools ? 'Built-in tools' : activeMode === 'ollama' ? 'Ollama' : activeMode === 'cpu' ? 'Qwen 2.5' : 'Qwen 3.5 '+activeMode;
    $('.mode').classList.toggle('pending',tools);
    $('#engineNote').textContent = tools ? 'Set up on-device AI' : 'AI settings';
}
function setupMode() {
    modeLabel();
    const menu = $('#engine');
    const enable = $('#enable');
    const status = $('#status');
    menu.value = localStorage.getItem('jarvis-mode') || '4B';
    if (!localStorage.getItem('jarvis-mode')) {
        if (!navigator.gpu) menu.value = 'cpu';
        else navigator.gpu.requestAdapter().then(adapter=>{
            if (!adapter && !$('#preferences').open) {
                menu.value='cpu';
                menu.onchange();
            }
        }).catch(()=>{});
    }
    $('#origin').textContent = 'launchctl setenv OLLAMA_ORIGINS ' + location.origin;
    menu.onchange = () => {
        const mode = menu.value;
        $('#mac').hidden = mode !== 'ollama';
        status.textContent = '';
        enable.textContent = mode === 'tools' ? 'Use built-in tools' : mode === 'ollama' ? 'Connect to Ollama' : 'Load browser AI';
        $('#explanation').textContent = mode === 'tools' ? 'Tasks, arithmetic, time, weather and Wikipedia work without a model.' :
            mode === 'ollama' ? 'Use Qwen 3.5 4B through Ollama on this computer. Allow local network access when prompted.' :
            mode === 'cpu' ? 'Run a small model on your CPU without WebGPU. Downloads about 500 MB from Hugging Face. Answers can be slow and less accurate.' :
            'Use WebGPU to run Qwen locally. The first load downloads '+(mode === '4B' ? 'several GB' : 'roughly 1 GB')+
            ' of model files from Hugging Face and GitHub. Use Wi-Fi and keep this tab open.';
    };
    menu.onchange();
    enable.onclick = async () => {
        const mode = menu.value;
        enable.disabled = menu.disabled = true;
        try {
            if (engine && activeMode !== mode) {
                await engine.unload();
                engine = null;
            }
            if (mode === 'ollama') {
                status.textContent = 'Connecting…';
                let models;
                try {
                    const r = await fetch(endpoint+'tags',{signal:AbortSignal.timeout(4500)});
                    models = (await r.json()).models;
                } catch { throw new Error('Cannot connect. Check that Ollama is open and this site has permission.'); }
                if (!models?.some(m=>m.name === 'qwen3.5:4b')) throw new Error('Run ollama pull qwen3.5:4b and connect again.');
            } else if (mode !== 'tools') {
                await loadEngine(mode);
            }
            activeMode = mode;
            localStorage.setItem('jarvis-mode',mode);
            modeLabel();
            status.textContent = 'Ready';
            $('#preferences').close();
            notice.textContent = promptBox.value ? 'Ready. Send your question.' : '';
            promptBox.focus();
        } catch (error) { status.textContent = error.message; }
        finally { menu.disabled = enable.disabled = false; }
    };
}
async function loadEngine(mode) {
    if (engine && activeMode === mode) return engine;
    if (loading) return loading;
    loading = (async () => {
        if (mode === 'cpu') {
            const {Wllama} = await import('/static/js/wllama.js');
            const cpu = new Wllama({default:location.origin+'/static/js/wllama.wasm'});
            $('#status').textContent = 'Loading the CPU model…';
            try {
                const url = 'https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf';
                const cache = await caches.open('jarvis-weights-v1').catch(()=>null);
                let weights = await cache?.match(url).then(r=>r?.blob()).catch(()=>null);
                const size = 491400032;
                if (weights?.size !== size) {
                    const r = await fetch(url, {referrerPolicy:'no-referrer',cache:'force-cache'});
                    if (!r.ok) throw new Error('Model fetch failed');
                    const reader = r.body.getReader();
                    const chunks = [];
                    let bytes = 0;
                    while (true) {
                        const {done,value} = await reader.read();
                        if (done) break;
                        chunks.push(value);
                        bytes += value.length;
                        const label = 'Loading Qwen · '+Math.round(bytes / size * 100)+'%';
                        $('#status').textContent = label;
                        if (busy) notice.textContent = label;
                    }
                    if (bytes !== size) throw new Error('Incomplete model');
                    weights = new Blob(chunks);
                    chunks.length = 0;
                    cache?.put(url,new Response(weights)).catch(()=>{});
                }
                $('#status').textContent = 'Starting the model…';
                await cpu.loadModel([weights],{n_ctx:4096,n_threads:1,n_gpu_layers:0});
            } catch(error) {
                console.warn(error.message);
                throw new Error('Could not load the CPU model. Check available storage and access to Hugging Face.');
            }
            engine = {unload:()=>cpu.exit(),chat:{completions:{create:({messages})=>cpu.createChatCompletion({messages,max_tokens:256,temperature:0.4})}}};
            return engine;
        }
        const adapter = await navigator.gpu?.requestAdapter();
        if (!adapter) throw new Error('WebGPU is unavailable here. Choose Qwen 2.5 0.5B · CPU or connect Ollama.');
        try {
            const {CreateMLCEngine} = await import('/static/js/webllm.js');
            const model = 'Qwen3.5-'+mode+(adapter.features.has('shader-f16') ? '-q4f16_1-MLC' : '-q4f32_1-MLC');
            engine = await CreateMLCEngine(model, {initProgressCallback: progress => {
                const label = 'Loading Qwen · '+Math.round(progress.progress * 100)+'%';
                $('#status').textContent = label;
                if (busy) notice.textContent = label;
            }});
            return engine;
        } catch {
            throw new Error('Could not load the model. Check network access to Hugging Face and GitHub, or try the smaller model.');
        }
    })();
    try { return await loading; } finally { loading = null; }
}

async function generate(message, chat) {
    if (activeMode === 'tools') {
        if (!$('#preferences').open) $('#preferences').showModal();
        throw new Error('Choose an AI model in Settings for this question, or try “Look up” followed by a topic.');
    }
    const context = chat.messages.filter(m=>!m.task).slice(-10).map(m=>({role:m.is_user?'user':'assistant',content:m.content.slice(0,1500)}));
    const limit = activeMode === 'ollama' ? 10000 : 5200;
    while (context.length && context.reduce((s,m)=>s+m.content.length,message.length)>limit) context.splice(0,2);
    const messages = [{role:'system',content:"You are Jarvis, a personal assistant. Be concise, accurate and helpful. Use the user's language and the previous conversation. Use fenced Markdown for code. Admit uncertainty. You have no live web or device access. Never claim to perform actions. Today's date is "+new Date().toLocaleDateString()}, ...context,{role:'user',content:message}];
    let reply;
    if (activeMode === 'ollama') {
        try {
            const r = await fetch(endpoint+'chat',{method:'POST',headers:{'Content-Type':'application/json'},
                body:JSON.stringify({model:'qwen3.5:4b',messages,think:false,stream:false,options:{num_ctx:8192,num_predict:1024,temperature:0.4}}),
                signal:AbortSignal.timeout(180000)});
            if (!r.ok) throw new Error();
            reply = (await r.json()).message.content;
        } catch { throw new Error('Ollama did not respond. Check the connection in Settings or choose browser AI.'); }
    } else {
        const model = await loadEngine(activeMode);
        notice.textContent = 'Jarvis is thinking…';
        try {
            const result = await model.chat.completions.create({messages,temperature:0.4,max_tokens:768,extra_body:{enable_thinking:false}});
            reply = result.choices[0]?.message?.content;
        } catch { throw new Error('Could not generate an answer. Try a shorter question or start a new chat.'); }
    }
    reply = reply?.replace(/<think>[\s\S]*?<\/think>/gi,'').trim();
    if (!reply) throw new Error('The model returned no answer. Try a shorter question.');
    return reply;
}
