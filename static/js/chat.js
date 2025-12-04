var ws;
function connect(){
    ws=new WebSocket(WS_URL);
    ws.onopen=function(){
        ws.send(JSON.stringify({type:'join',nickname:NICKNAME}));
    };
    ws.onmessage=function(evt){
        var data=JSON.parse(evt.data);
        if(data.type==='message'){
            if(data.nickname==='成小理' && data.origin && data.origin===NICKNAME){
                return;
            }
            addMessage(data.nickname,data.text,data.nickname===NICKNAME?'me':'other');
            if(data.nickname===NICKNAME && data.text.indexOf('@成小理')===0){
                var prompt=data.text.replace('@成小理','').trim();
                setTimeout(function(){ startAI(prompt); },50);
            }
        } else if(data.type==='system'){
            addMessage('系统',data.text,'system');
        } else if(data.type==='users'){
            renderUsers(data.users);
        } else if(data.type==='embed'){
            addEmbed(data.nickname||'助手',data);
        }
    };
    ws.onclose=function(){};
}

function addMessage(nick,text,kind){
    var line=document.createElement('div');
    line.className='msg '+kind;
    var av=document.createElement('div');
    av.className='avatar';
    try{if(nick){av.textContent=(nick||'')[0]||'';}}catch(_){}
    var b=document.createElement('div');
    b.className='bubble';
    b.innerText=text;
    line.appendChild(av);
    line.appendChild(b);
    document.getElementById('messages').appendChild(line);
    var box=document.getElementById('messages');
    box.scrollTop=box.scrollHeight;
}

function addEmbed(nick,payload){
    var kind=payload.kind;
    var line=document.createElement('div');
    line.className='msg embed';
    var av=document.createElement('div');
    av.className='avatar';
    try{if(nick){av.textContent=(nick||'')[0]||'';}}catch(_){}
    var b=document.createElement('div');
    b.className='bubble';
    if(kind!=='video'){
        var title=document.createElement('div');
        title.style.fontWeight='600';
        title.style.marginBottom='6px';
        title.innerText=(payload.title||'内容');
        b.appendChild(title);
    }
    var media=document.createElement('div');
    media.className='bubble-media';
    if(kind==='audio'){
        var audio=document.createElement('audio');
        audio.controls=true;
        audio.src=payload.src;
        media.appendChild(audio);
    } else if(kind==='video'){
        var video=document.createElement('video');
        video.controls=true; 
        video.src=payload.src; 
        video.style.maxHeight='240px';
        media.appendChild(video);
    } else if(kind==='news'){
        var ul=document.createElement('ul');
        ul.style.margin='0';
        ul.style.padding='0 0 0 18px';
        (payload.items||[]).forEach(function(it){
            var li=document.createElement('li');
            var a=document.createElement('a');
            a.textContent=it.title;
            if(it.link){a.href=it.link;a.target='_blank';}
            li.appendChild(a);
            ul.appendChild(li);
        });
        media.appendChild(ul);
    } else {
        var span=document.createElement('span');
        span.innerText=payload.text||'';
        media.appendChild(span);
    }
    b.appendChild(media);
    line.appendChild(av);
    line.appendChild(b);
    var box=document.getElementById('messages');
    box.appendChild(line);
    box.scrollTop=box.scrollHeight;
}

function renderUsers(list){
    var box=document.getElementById('users');
    box.innerHTML='';
    try{document.getElementById('user-count').textContent=String(list.length);}catch(_){}
    list.forEach(function(n){
        var item=document.createElement('div');
        item.className='user-item';
        var ua=document.createElement('div');
        ua.className='user-avatar';
        try{ua.textContent=(n||'')[0]||'';}catch(_){}
        var name=document.createElement('div');
        name.textContent=n;
        item.appendChild(ua);
        item.appendChild(name);
        box.appendChild(item);
    });
}

function send(){
    var v=document.getElementById('msg-input').value.trim();
    if(!v||ws.readyState!==1)return;
    ws.send(JSON.stringify({type:'message',text:v}));
    document.getElementById('msg-input').value='';
}

function setupEmoji(){
    var list=['😈','👿','👻','💀','🔥','⚡','🌙','⭐','🎭','🎮','🎧','🍻','🍀','🧠','🚀'];
    var bar=document.getElementById('emoji-bar');
    list.forEach(function(e){
        var s=document.createElement('span');
        s.className='emoji';
        s.textContent=e;
        s.onclick=function(){
            var i=document.getElementById('msg-input');
            i.value+=e;
            i.focus();
        };
        bar.appendChild(s);
    });
}

function setupCommands(){
    var cmds=['@成小理','@音乐一下','@电影','@天气','@新闻','@小视频'];
    var bar=document.getElementById('cmd-bar');
    cmds.forEach(function(t){
        var b=document.createElement('button');
        b.className='cmd';
        b.textContent=t;
        b.onclick=function(){
            var i=document.getElementById('msg-input');
            i.value=t+' ';
            i.focus();
        };
        bar.appendChild(b);
    });
}

document.addEventListener('DOMContentLoaded',function(){
    connect();
    setupEmoji();
    setupCommands();
    document.getElementById('send-btn').addEventListener('click',send);
    document.getElementById('msg-input').addEventListener('keydown',function(e){if(e.key==='Enter'){send();}});
    try{var hb=document.getElementById('history-btn');if(hb){hb.addEventListener('click',function(){alert('历史记录正在建设中');});}}catch(_){}
    document.getElementById('logout-btn').addEventListener('click',function(){location.href='/logout';});
});

function startAI(prompt){
    try{
        var url='/ai/stream?prompt='+encodeURIComponent(prompt||'')+'&_t='+(Date.now());
        var es=new EventSource(url);
        var line=document.createElement('div');
        line.className='msg other';
        var av=document.createElement('div');
        av.className='avatar';
        try{av.textContent='成';}catch(_){}
        var b=document.createElement('div');
        b.className='bubble';
        var content=document.createElement('span');
        b.appendChild(content);
        line.appendChild(av);
        line.appendChild(b);
        var box=document.getElementById('messages');
        box.appendChild(line);
        box.scrollTop=box.scrollHeight;
        var buf='';
        es.onmessage=function(e){
            var chunk=(e.data||'').replace(/\\n/g,'\n');
            buf+=chunk;
            content.textContent=buf;
            box.scrollTop=box.scrollHeight;
        };
        es.addEventListener('done',function(){
            es.close();
            try{
                if(ws && ws.readyState===1 && buf){
                    ws.send(JSON.stringify({type:'ai_broadcast',text:buf}));
                }
            }catch(_){
            }
        });
        es.onerror=function(){
            try{es.close();}catch(_){}
        };
    }catch(_){
    }
}
