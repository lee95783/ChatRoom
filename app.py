import os
import json
import random
import urllib.request
import urllib.parse
import xml.etree.ElementTree as ET
from flask import Flask, render_template, request, redirect, url_for, Response
from flask_sock import Sock
import requests

app = Flask(__name__)
sock = Sock(app)

clients = set()
nicknames = {}


def config_path():
    return os.path.join(os.path.dirname(__file__), 'config', 'config.json')


def load_servers():
    try:
        with open(config_path(), 'r', encoding='utf-8') as f:
            data = json.load(f)
        import socket
        ip = '127.0.0.1'
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(('8.8.8.8', 80))
            ip = s.getsockname()[0]
            s.close()
        except Exception:
            pass
        lan_ws = f"ws://{ip}:5000/ws/chat"
        pub_http = (data.get('public_http') or '').strip()
        pub_ws = ''
        if pub_http:
            if pub_http.startswith('https://'):
                host = pub_http[8:].rstrip('/')
                pub_ws = f"wss://{host}/ws/chat"
            elif pub_http.startswith('http://'):
                host = pub_http[7:].rstrip('/')
                pub_ws = f"ws://{host}/ws/chat"
        servers = [
            {"name": "本地局域网", "url": lan_ws},
            {"name": "公开网", "url": pub_ws or lan_ws}
        ]
        return servers
    except Exception:
        return [{"name": "本地局域网", "url": "ws://127.0.0.1:5000/ws/chat"}]


def extract_city_for_weather(text: str):
    try:
        t = (text or '').strip()
        idx = t.find('天气')
        if idx == -1:
            return ''
        window = t[max(0, idx - 10): idx + 10]
        import re
        m = re.search(r'([\u4e00-\u9fa5]{2,6})(?:市|区|县)?', window)
        return (m.group(1) if m else '').strip()
    except Exception:
        return ''

def load_ai_config():
    try:
        with open(config_path(), 'r', encoding='utf-8') as f:
            data = json.load(f)
        ai = data.get('ai', {})
        api_url = str(ai.get('api_url', 'https://api.siliconflow.cn/v1/')).strip().strip('`')
        model = ai.get('model', 'Qwen/Qwen2.5-7B-Instruct')
        api_key = (ai.get('api_key') or '').strip()
        return {"api_url": api_url, "model": model, "api_key": api_key}
    except Exception:
        return {"api_url": 'https://api.siliconflow.cn/v1/', "model": 'Qwen/Qwen2.5-7B-Instruct', "api_key": ''}


def broadcast(payload):
    dead = []
    for c in list(clients):
        try:
            c.send(json.dumps(payload, ensure_ascii=False))
        except Exception:
            dead.append(c)
    for d in dead:
        clients.discard(d)
        n = nicknames.pop(d, None)
        if n:
            broadcast({"type": "system", "text": f"{n} 离开了房间"})
            broadcast_users()


def broadcast_users():
    users = list(nicknames.values())
    broadcast({"type": "users", "users": users})


def handle_command(text):
    if text.startswith("@成小理"):
        return None
    aliases = ["@音乐一下", "@电影", "@天气", "@新闻", "@小视频"]
    for a in aliases:
        if text.startswith(a):
            rest = text[len(a):].strip()
            if a == "@音乐一下":
                return music_suggest(rest)
            if a == "@电影":
                return movie_suggest(rest)
            if a == "@天气":
                return weather_info(rest)
            if a == "@新闻":
                return news_brief(rest)
            if a == "@小视频":
                return video_suggest(rest)
    if text.startswith("@"):
        return f"收到指令：{text}"
    return None


def music_suggest(keyword: str):
    try:
        q = keyword.strip() if keyword else ''
        if not q:
            q = random.choice(["pop","love","rock","ballad","mandarin","kpop","jpop","folk","jazz","rap"]) 
        url = "https://itunes.apple.com/search?" + urllib.parse.urlencode({
            "term": q,
            "media": "music",
            "entity": "musicTrack",
            "limit": 25,
            "country": "CN"
        })
        with urllib.request.urlopen(url, timeout=6) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        items = [r for r in data.get('results', []) if r.get('previewUrl')]
        if not items:
            raise Exception('no preview')
        it = random.choice(items)
        title = f"{it.get('trackName','未知')} - {it.get('artistName','')}"
        return {"type": "embed", "kind": "audio", "title": title, "src": it.get('previewUrl')}
    except Exception:
        fallback = [
            {"title": "示例音乐1", "src": "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3"},
            {"title": "示例音乐2", "src": "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-2.mp3"},
            {"title": "示例音乐3", "src": "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-3.mp3"},
        ]
        it = random.choice(fallback)
        return {"type": "embed", "kind": "audio", "title": it["title"], "src": it["src"]}


def movie_suggest(keyword: str):
    sources = [
        {"title": "Big Buck Bunny", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/BigBuckBunny.mp4"},
        {"title": "Sintel", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/Sintel.mp4"},
        {"title": "Tears of Steel", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/TearsOfSteel.mp4"},
        {"title": "Elephants Dream", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ElephantsDream.mp4"},
        {"title": "For Bigger Blazes", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerBlazes.mp4"}
    ]
    if keyword:
        match = [s for s in sources if keyword.lower() in s["title"].lower()]
        if match:
            it = random.choice(match)
        else:
            it = random.choice(sources)
    else:
        it = random.choice(sources)
    return {"type": "embed", "kind": "video", "title": "", "src": it["src"]}


def weather_info(city: str):
    try:
        q = (city or '').strip()
        url = 'https://wttr.in/' + (urllib.parse.quote(q) if q else '') + '?format=j1'
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = json.loads(resp.read().decode('utf-8'))
        area = data.get('nearest_area', [{}])[0]
        name = (area.get('areaName', [{}])[0].get('value')) or '当前位置'
        current = data.get('current_condition', [{}])[0]
        temp = current.get('temp_C')
        desc = (current.get('weatherDesc', [{}])[0].get('value')) or ''
        d = (desc or '').strip().lower()
        map_zh = {
            'clear': '晴',
            'sunny': '晴',
            'partly cloudy': '多云',
            'cloudy': '多云',
            'overcast': '阴',
            'light rain': '小雨',
            'moderate rain': '中雨',
            'heavy rain': '大雨',
            'rain': '雨',
            'drizzle': '毛毛雨',
            'light snow': '小雪',
            'moderate snow': '中雪',
            'heavy snow': '大雪',
            'snow': '雪',
            'mist': '薄雾',
            'fog': '雾',
            'haze': '霾',
            'sleet': '雨夹雪',
            'thunder': '雷阵雨',
            'thundery outbreaks possible': '可能有雷阵雨'
        }
        zh = map_zh.get(d, desc)
        return f"天气：{name} {temp}℃，{zh}"
    except Exception:
        if city:
            return f"天气：{city} 暂无法获取，稍后再试"
        return "天气：网络繁忙，稍后再试"


def news_brief(keyword: str):
    try:
        feed_url = 'https://news.google.com/rss?hl=zh-CN&gl=CN&ceid=CN:zh-Hans'
        with urllib.request.urlopen(feed_url, timeout=5) as resp:
            xml = resp.read().decode('utf-8')
        root = ET.fromstring(xml)
        items = []
        for item in root.iter('item'):
            title = (item.findtext('title') or '').strip()
            link = (item.findtext('link') or '').strip()
            if title:
                items.append({"title": title, "link": link})
            if len(items) >= 5:
                break
        if keyword:
            items = [x for x in items if keyword in x['title']][:5]
        if not items:
            raise Exception('no items')
        return {"type": "embed", "kind": "news", "items": items}
    except Exception:
        fallback = [
            {"title": "今日要闻：科技与产业融合加速", "link": ""},
            {"title": "民生关注：寒潮来袭注意保暖", "link": ""},
            {"title": "文体活动：冰雪旅游热度上升", "link": ""},
            {"title": "市场观察：新能源渗透率提升", "link": ""},
            {"title": "教育动态：产教融合示范项目推进", "link": ""},
        ]
        return {"type": "embed", "kind": "news", "items": fallback}


def video_suggest(keyword: str):
    videos = [
        {"title": "短片 A", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerFun.mp4"},
        {"title": "短片 B", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerJoyrides.mp4"},
        {"title": "短片 C", "src": "https://commondatastorage.googleapis.com/gtv-videos-bucket/sample/ForBiggerMeltdowns.mp4"},
        {"title": "短片 D", "src": "https://samplelib.com/lib/preview/mp4/sample-15s.mp4"},
        {"title": "短片 E", "src": "https://samplelib.com/lib/preview/mp4/sample-10s.mp4"}
    ]
    if keyword:
        match = [s for s in videos if keyword.lower() in s["title"].lower()]
        it = random.choice(match) if match else random.choice(videos)
    else:
        it = random.choice(videos)
    return {"type": "embed", "kind": "video", "title": it["title"], "src": it["src"]}


@app.route('/', methods=['GET'])
def login_page():
    servers = load_servers()
    err = request.args.get('err')
    return render_template('login.html', servers=servers, err=err)


@app.route('/login', methods=['POST'])
def do_login():
    nickname = request.form.get('nickname', '').strip()
    password = request.form.get('password', '').strip()
    server = request.form.get('server', '').strip()
    if not nickname:
        return redirect(url_for('login_page', err='请输入昵称'))
    if not password:
        return redirect(url_for('login_page', err='请输入密码'))
    if password != '123456':
        return redirect(url_for('login_page', err='密码错误'))
    if not server:
        return redirect(url_for('login_page', err='请选择服务器'))
    return redirect(url_for('chat_room', nickname=nickname, server=server))


@app.route('/chat', methods=['GET'])
def chat_room():
    nickname = request.args.get('nickname', '').strip()
    server = request.args.get('server', '').strip()
    if not nickname or not server:
        return redirect(url_for('login_page', err='登录参数无效'))
    return render_template('chat.html', nickname=nickname, ws_url=server)


@app.route('/logout', methods=['GET'])
def logout():
    return redirect(url_for('login_page'))


@sock.route('/ws/chat')
def chat(ws):
    joined = False
    try:
        while True:
            data = ws.receive()
            if data is None:
                break
            msg = json.loads(data)
            t = msg.get('type')
            if t == 'join' and not joined:
                n = msg.get('nickname', '匿名')
                clients.add(ws)
                nicknames[ws] = n
                joined = True
                broadcast({"type": "system", "text": f"{n} 进入了房间"})
                broadcast_users()
                continue
            if t == 'message' and joined:
                n = nicknames.get(ws, '匿名')
                text = msg.get('text', '')
                broadcast({"type": "message", "nickname": n, "text": text})
                resp = handle_command(text)
                if resp:
                    if isinstance(resp, dict):
                        resp["nickname"] = "助手"
                        broadcast(resp)
                    else:
                        broadcast({"type": "message", "nickname": "助手", "text": resp})
            if t == 'ai_broadcast' and joined:
                text = msg.get('text', '')
                origin = nicknames.get(ws, '')
                broadcast({"type": "message", "nickname": "成小理", "text": text, "origin": origin})
    except Exception:
        pass
    finally:
        if joined:
            clients.discard(ws)
            n = nicknames.pop(ws, None)
            if n:
                broadcast({"type": "system", "text": f"{n} 离开了房间"})
                broadcast_users()


@app.route('/ai/stream')
def ai_stream():
    prompt = request.args.get('prompt', '').strip()
    api_key = os.environ.get('SILICONFLOW_API_KEY')
    cfg = load_ai_config()
    base = cfg.get('api_url', 'https://api.siliconflow.cn/v1/')
    url = base.rstrip('/') + '/chat/completions'

    def gen_err(msg):
        yield f'data: {msg}\n\n'.encode('utf-8')
        yield b'event: done\ndata: done\n\n'

    if not api_key:
        api_key = cfg.get('api_key', '')
    if not api_key:
        return Response(gen_err('未配置API Key，请设置环境变量 SILICONFLOW_API_KEY 或在配置文件中提供'), content_type='text/event-stream; charset=utf-8')

    messages = [
        {"role": "system", "content": "你是成小理，请用简洁中文回答用户问题。必要时结合提供的实时数据。"},
        {"role": "user", "content": prompt or "随便聊聊"}
    ]
    if '天气' in (prompt or ''):
        city = extract_city_for_weather(prompt)
        info = weather_info(city)
        messages.insert(1, {"role": "system", "content": f"实时数据-天气：{info}"})
    payload = {"model": cfg.get('model', 'Qwen/Qwen2.5-7B-Instruct'), "messages": messages, "stream": True}

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Accept": "text/event-stream, application/json"
    }

    def generate():
        try:
            with requests.post(url, headers=headers, json=payload, stream=True, timeout=(10, 60)) as r:
                ct = (r.headers.get('Content-Type') or '').lower()
                if r.status_code >= 400:
                    try:
                        err_obj = r.json()
                        msg = (err_obj.get('error') or err_obj.get('message') or str(err_obj))
                    except Exception:
                        msg = r.text.strip() or f'HTTP {r.status_code}'
                    for b in gen_err(f'AI接口错误：{msg}'):
                        yield b
                    return
                if 'text/event-stream' in ct:
                    for line in r.iter_lines():
                        if not line:
                            continue
                        try:
                            s = line.decode('utf-8', 'ignore')
                        except Exception:
                            s = str(line)
                        if s.startswith('data: '):
                            data_part = s[6:].strip()
                            if data_part == '[DONE]':
                                yield b'event: done\ndata: done\n\n'
                                break
                            try:
                                obj = json.loads(data_part)
                                ch = (obj.get('choices') or [{}])[0]
                                delta = ch.get('delta') or ch.get('message') or {}
                                piece = delta.get('content') or ''
                                if piece:
                                    yield f'data: {piece}\n\n'.encode('utf-8')
                            except Exception:
                                pass
                else:
                    try:
                        obj = r.json()
                        ch = (obj.get('choices') or [{}])[0]
                        m = ch.get('message') or {}
                        text = m.get('content') or ''
                        if text:
                            yield f'data: {text}\n\n'.encode('utf-8')
                        yield b'event: done\ndata: done\n\n'
                    except Exception:
                        for b in gen_err('AI返回解析失败'):
                            yield b
        except requests.exceptions.Timeout:
            for b in gen_err('网络超时，请稍后重试'):
                yield b
        except requests.exceptions.RequestException as e:
            msg = str(e).strip() or '请求异常'
            for b in gen_err(f'网络异常：{msg}'):
                yield b
        except Exception:
            for b in gen_err('AI接口调用失败'):
                yield b

    resp = Response(generate(), content_type='text/event-stream; charset=utf-8')
    resp.headers['Cache-Control'] = 'no-cache'
    resp.headers['Connection'] = 'keep-alive'
    resp.headers['X-Accel-Buffering'] = 'no'
    return resp

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True)

