"""커튼콜 서버. 설치할 것 없이 파이썬 3.10 이상이면 돈다.
  python server.py          주인 화면과 손님 화면을 연다
  python server.py --demo   모델 없이 가짜 답으로 화면만 돌려 본다
주인 화면(admin_port)은 모든 비밀이 보이고 설정을 바꿀 수 있다. 밖에 열지 않는다.
손님 화면(public_port)은 구경하고 참가하는 곳이다. 밖으로 열 때는 이것만 연다.
"""
import hmac, json, secrets, shutil, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import models, novel
from engine import OPTIONS, ROLES, Game

HERE = Path(__file__).resolve().parent
RECORDS, STORIES, CONFIG = HERE / 'records', HERE / 'stories', HERE / 'config.json'
# 주인 화면에서 바꿀 수 있는 모델 칸. 주소, 명령, 키 이름은 config.json 을 직접 고쳐야 한다
MODEL_FIELDS = {'on': bool, 'effort': str, 'temperature': float, 'max_tokens': int, 'strength': str, 'character': str, 'role': str, 'max_seats': int, 'extra': str}


class Bad(Exception):
    """화면에 그대로 보여 줄 잘못."""


class Room:
    lock = threading.RLock()
    game, number, people, start_at, story = None, '', [], 0, ''      # people = [{'nick', 'token'}] 다음 판에 앉을 사람
    conf, demo = {}, False

    @classmethod
    def load(cls):
        if not CONFIG.exists() and not cls.demo:
            shutil.copy(HERE / 'config.example.json', CONFIG)
        cls.conf = json.loads((HERE / 'config.example.json' if cls.demo else CONFIG).read_text(encoding='utf-8'))
        cls.conf['options'] = {**OPTIONS, **cls.conf.get('options', {})}
        if cls.demo:
            cls.conf['models'] = [{'name': f'가짜 {i}호', 'kind': 'mock', 'delay': .4, 'parallel': 9, 'on': True, 'strength': '강' if i < 4 else '약'} for i in range(1, 8)]
            cls.conf['host'] = '가짜 1호'

    @classmethod
    def save(cls):
        if not cls.demo:
            tmp = CONFIG.with_suffix('.tmp')
            tmp.write_text(json.dumps(cls.conf, ensure_ascii=False, indent=2), encoding='utf-8')
            tmp.replace(CONFIG)

    @classmethod
    def play(cls):
        name = Path(cls.conf.get('play') or '저택.json').name
        try:
            return json.loads((HERE / 'plays' / name).read_text(encoding='utf-8'))
        except (OSError, ValueError) as e:
            raise Bad(f'극본 {name} 을 읽지 못했습니다: {e}')

    @classmethod
    def host_model(cls):
        return next((m for m in cls.conf['models'] if m['name'] == cls.conf.get('host')), None)

    @classmethod
    def running(cls):
        return cls.game is not None and not cls.game.done

    @classmethod
    def seat(cls, token):
        """이 열쇠를 가진 사람의 자리."""
        return next((p for p in cls.game.players if p.person and hmac.compare_digest(p.person['token'], token)), None) if cls.game and token else None

    @classmethod
    def start(cls):
        with cls.lock:
            cls.start_at = 0
            if cls.running():
                raise Bad('이미 판이 돌고 있습니다')
            mods = [m for m in cls.conf['models'] if m.get('on')]
            broken = [f'{m["name"]}: {models.ready(m)}' for m in mods if models.ready(m)]
            if broken:
                raise Bad('부를 수 없는 모델이 켜져 있습니다. ' + ' / '.join(broken))
            try:
                cls.game = Game(cls.play(), cls.conf['options'], mods, cls.people, cls.host_model(), record=None if cls.demo else RECORDS)
            except ValueError as e:
                raise Bad(str(e))
            cls.number, cls.people, cls.story = secrets.token_hex(4), [], ''
            threading.Thread(target=cls.game.play, daemon=True).start()

    @classmethod
    def clock(cls):
        while True:
            time.sleep(.5)
            if cls.start_at and time.time() >= cls.start_at:
                try:
                    cls.start()
                except Bad as e:
                    print('예약한 시작을 하지 못함:', e, flush=True)

    @classmethod
    def write_story(cls):
        g = cls.game
        if not g or not g.done or not g.winner:
            raise Bad('끝난 판이 있어야 합니다')
        if not cls.host_model():
            raise Bad('소설을 쓸 진행자 모델이 없습니다')
        if cls.story.startswith('쓰는 중'):
            raise Bad('이미 쓰고 있습니다')
        cls.story = '쓰는 중'

        def work():
            try:
                out = novel.write(g.play_data['title'], [p.full() for p in g.players], g.events, cls.host_model(), lambda i, n: setattr(cls, 'story', f'쓰는 중 {i}/{n}장'))
                STORIES.mkdir(exist_ok=True)
                f = STORIES / time.strftime('%Y%m%d_%H%M%S.md')
                f.write_text(out, encoding='utf-8')
                cls.story = f.name
            except Exception as e:
                cls.story = f'쓰지 못함: {e}'
        threading.Thread(target=work, daemon=True).start()


class Web(BaseHTTPRequestHandler):
    timeout = 20
    page = 'show.html'

    def log_message(self, *a):
        pass

    def send(self, body, kind='application/json; charset=utf-8', code=200):
        body = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode()
        self.send_response(code)
        for k, v in (('Content-Type', kind), ('Content-Length', str(len(body))), ('Cache-Control', 'no-store'), ('X-Content-Type-Options', 'nosniff'), ('X-Frame-Options', 'DENY')):
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def body(self):
        n = int(self.headers.get('Content-Length') or 0) if (self.headers.get('Content-Length') or '0').isdigit() else 0
        if self.headers.get('X-Curtain') != '1':      # 다른 웹 페이지가 몰래 보내지 못하게
            raise Bad('이 화면에서 보낸 것이 아닙니다')
        if n > self.limit:
            raise Bad('너무 깁니다')
        try:
            o = json.loads(self.rfile.read(n) or b'{}')
        except ValueError:
            o = None
        if not isinstance(o, dict):
            raise Bad('읽을 수 없는 요청입니다')
        return o

    def handle_with(self, fn):
        try:
            self.send(fn() or {'ok': True})
        except Bad as e:
            self.send({'error': str(e)}, code=400)

    def do_GET(self):
        u = urlparse(self.path)
        if u.path == '/':
            return self.send((HERE / 'web' / self.page).read_bytes(), 'text/html; charset=utf-8')
        if u.path in ('/common.js', '/common.css'):
            return self.send((HERE / 'web' / u.path[1:]).read_bytes(), ('text/javascript' if u.path.endswith('js') else 'text/css') + '; charset=utf-8')
        self.handle_with(lambda: self.get(u.path, {k: v[0] for k, v in parse_qs(u.query).items()}))

    def do_POST(self):
        self.handle_with(lambda: self.post(urlparse(self.path).path, self.body()))

    @staticmethod
    def tail(v, q, number):
        """이미 보낸 줄은 빼고 보낸다."""
        since = q.get('since', '0')
        v['game'] = number
        v['since'] = int(since) if since.isascii() and since.isdigit() and len(since) < 7 and q.get('game') == number else 0
        v['events'] = v['events'][v['since']:]
        return v


class Guest(Web):
    """손님 화면. 구경과 참가만 된다."""
    limit = 4000

    def get(self, path, q):
        if path != '/state':
            raise Bad('없는 주소입니다')
        token, g = self.headers.get('X-Token') or '', Room.game
        o = Room.conf['options']
        lobby = {'open': not Room.running(), 'people': [p['nick'] for p in Room.people], 'count': int(o['count']), 'code': bool(Room.conf.get('join_code')),
                 'mine': any(hmac.compare_digest(p['token'], token) for p in Room.people) if token else False, 'left': max(0, round(Room.start_at - time.time())) if Room.start_at else None}
        if not g:
            return {'game': '', 'lobby': lobby}
        v = g.public_view()
        v = self.tail(v, q, Room.number + ('-open' if v['open'] else ''))
        me = Room.seat(token)
        return {**v, 'lobby': lobby, 'you': g.person_view(me) if me else None}

    def post(self, path, o):
        token = self.headers.get('X-Token') or ''
        with Room.lock:
            if path == '/join':
                if Room.running():
                    raise Bad('판이 이미 시작됐습니다. 끝난 뒤에 들어올 수 있습니다')
                code = str(Room.conf.get('join_code') or '')
                if code and not hmac.compare_digest(code.encode(), str(o.get('code') or '').strip().encode()):
                    time.sleep(1)
                    raise Bad('참가 암호가 다릅니다')
                nick = ' '.join(str(o.get('nick') or '').split())[:12]
                if not nick:
                    raise Bad('별명을 적어 주세요')
                if any(p['nick'] == nick for p in Room.people):
                    raise Bad('이미 있는 별명입니다')
                if len(Room.people) >= int(Room.conf['options']['count']):
                    raise Bad('자리가 다 찼습니다')
                token = secrets.token_urlsafe(24)
                Room.people.append({'nick': nick, 'token': token})
                return {'token': token}
            if path == '/leave':
                Room.people = [p for p in Room.people if not hmac.compare_digest(p['token'], token)]
                return
        me = Room.seat(token)
        if not me:
            raise Bad('참가한 사람만 할 수 있습니다')
        if path == '/answer':
            why = Room.game.answer(me, o)
            if why:
                raise Bad(why)
        elif path == '/back':
            me.missed = 0
        else:
            raise Bad('없는 주소입니다')


class Admin(Web):
    """주인 화면."""
    page, limit = 'admin.html', 200000

    def parse_request(self):
        ok = super().parse_request()
        host = (self.headers.get('Host') or '').rsplit(':', 1)[0] if ok else ''
        if ok and host not in ('localhost', *Room.conf['admin_addresses'], *Room.conf.get('admin_names', [])):      # 다른 이름으로 돌려 들어오는 것을 막는다
            self.send({'error': f'허락하지 않은 주소입니다: {host}'}, code=403)
            return False
        return ok

    def get(self, path, q):
        if path == '/state':
            g = Room.game
            v = {'lobby': [p['nick'] for p in Room.people], 'left': max(0, round(Room.start_at - time.time())) if Room.start_at else None, 'story': Room.story}
            if not g:
                return {**v, 'game': ''}
            return {**v, **self.tail({'events': g.events[:], 'players': [p.full() for p in g.players], 'status': '멈춤' if not g.go.is_set() and not g.done else g.status,
                                      'paused': not g.go.is_set(), 'done': g.done, 'won': bool(g.winner)}, q, Room.number)}
        if path == '/config':
            play = Room.play()
            return {'options': Room.conf['options'], 'host': Room.conf.get('host', ''), 'join_code': Room.conf.get('join_code', ''), 'play': Room.conf.get('play', '저택.json'),
                    'plays': sorted(p.name for p in (HERE / 'plays').glob('*.json')), 'characters': [c['name'] for c in play['characters']], 'roles': ROLES, 'public_port': Room.conf['public_port'],
                    'models': [{**{k: m.get(k) for k in ('name', 'kind', 'model', *MODEL_FIELDS)}, 'problem': models.ready(m)} for m in Room.conf['models']]}
        if path.startswith('/story/'):
            f = STORIES / Path(unquote(path[7:])).name
            if f.suffix != '.md' or not f.exists():
                raise Bad('없는 소설입니다')
            return {'text': f.read_text(encoding='utf-8')}
        raise Bad('없는 주소입니다')

    def post(self, path, o):
        g = Room.game
        if path == '/config':
            return self.configure(o)
        if path == '/check':
            m = next((m for m in Room.conf['models'] if m['name'] == o.get('name')), None)
            if not m:
                raise Bad('없는 모델입니다')
            t = time.time()
            try:
                text = models.ask(m, '짧은 한국어 한 문장으로만 답하라.', '무대에 오르기 전의 각오를 말해 보라.')
            except models.ModelError as e:
                raise Bad(str(e))
            return {'text': text[:200], 'seconds': round(time.time() - t, 1)}
        with Room.lock:
            if path == '/start':
                wait = int(o.get('after') or 0)
                if wait > 0:
                    Room.start_at = time.time() + min(wait, 86400)
                else:
                    Room.start()
            elif path == '/cancel':
                Room.start_at = 0
            elif path == '/kick':
                Room.people = [p for p in Room.people if p['nick'] != o.get('nick')]
            elif path == '/pause' and Room.running():
                g.go.clear() if g.go.is_set() else g.go.set()
            elif path == '/stop' and Room.running():
                g.stop()
            elif path == '/story':
                Room.write_story()
            else:
                raise Bad('지금은 할 수 없습니다')

    @staticmethod
    def configure(o):
        with Room.lock:
            conf = json.loads(json.dumps(Room.conf))
            try:
                for k, v in (o.get('options') or {}).items():
                    if k in OPTIONS:
                        conf['options'][k] = type(OPTIONS[k])(v)
                for got in o.get('models') or []:
                    m = next((m for m in conf['models'] if m['name'] == got.get('name')), None)
                    for k, kind in MODEL_FIELDS.items():
                        if m is not None and k in got:
                            if got[k] in ('', None):
                                m.pop(k, None)
                            else:
                                m[k] = kind(got[k])
            except (TypeError, ValueError):
                raise Bad('숫자 칸에 숫자가 아닌 것이 있습니다')
            for k in ('host', 'join_code', 'play'):
                if k in o:
                    conf[k] = str(o[k])[:80]
            op, most = conf['options'], 0
            before, Room.conf = Room.conf, conf
            try:
                most = len(Room.play()['characters'])
                if not 5 <= op['count'] <= most:
                    raise Bad(f'인원은 5명부터 {most}명까지입니다')
                if not (1 <= op['laps'] <= 5 and 15 <= op['speak_seconds'] <= 900 and 15 <= op['pick_seconds'] <= 900):
                    raise Bad('토론은 1~5바퀴, 제한 시간은 15~900초로 적어 주세요')
            except Bad:
                Room.conf = before
                raise
            Room.save()


def serve():
    Room.demo = '--demo' in sys.argv
    Room.load()
    c = Room.conf
    c.setdefault('admin_addresses', ['127.0.0.1'])
    ports = (8910, 8911) if Room.demo else (c.get('admin_port', 8900), c.get('public_port', 8901))
    c['public_port'] = ports[1]
    for h, port, web, name in [(h, ports[0], Admin, '주인 화면') for h in c['admin_addresses']] + [(c.get('public_address', '127.0.0.1'), ports[1], Guest, '손님 화면')]:
        s = ThreadingHTTPServer((h, port), web)
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()
        print(f'{name}  http://{h}:{port}', flush=True)
    Room.clock()


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:
        serve()
    except KeyboardInterrupt:
        pass
