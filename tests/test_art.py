"""가짜 그림 서버로 초상화 길을 시험한다. 진짜 그림은 만들지 않는다.   python tests/test_art.py"""
import base64, json, sys, tempfile, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import art, engine

PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')
got = []


class Fake(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def out(self, body):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(body if isinstance(body, bytes) else json.dumps(body).encode())

    def do_POST(self):
        got.append(json.loads(self.rfile.read(int(self.headers['Content-Length']))))
        self.out({'prompt_id': 'j1'} if self.path == '/prompt' else {'data': [{'b64_json': base64.b64encode(PNG).decode()}]})

    def do_GET(self):
        self.out(PNG if self.path.startswith('/view?filename=a.png') else {'j1': {'outputs': {'9': {'images': [{'filename': 'a.png', 'subfolder': '', 'type': 'output'}]}}}})


s = ThreadingHTTPServer(('127.0.0.1', 0), Fake)
threading.Thread(target=s.serve_forever, daemon=True).start()
base = f'http://127.0.0.1:{s.server_port}'
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    art.HERE, art.FOLDER = d, d / 'portraits'
    (d / 'flow.json').write_text('{"3": {"inputs": {"seed": "%seed%", "text": "%prompt%"}}}', encoding='utf-8')
    play = ROOT / 'plays' / 'invitation.en.json'
    (d / 'portraits' / play.stem).mkdir(parents=True)
    (d / 'portraits' / play.stem / 'Marlowe.webp').write_bytes(b'mine')
    for conf in ({'kind': 'comfy', 'base_url': base, 'workflow': 'flow.json', 'style': 'ink "noir"'}, {'kind': 'openai', 'base_url': base, 'model': 'm', 'body': {'size': '1x1'}}):
        (d / 'config.json').write_text(json.dumps({'art': conf}), encoding='utf-8')
        got.clear()
        art.main(play)
        assert len(got) == 8, '직접 넣은 그림까지 다시 만듦'
        assert art.find(play.stem, 'Marlowe').endswith('Marlowe.webp') and art.read(art.find(play.stem, 'Vesper')) == (PNG, 'image/png')
        if conf['kind'] == 'comfy':
            x = got[0]['prompt']['3']['inputs']
            assert x['text'].startswith('ink "noir", 29 year old woman') and isinstance(x['seed'], int), x
        else:
            assert got[0]['size'] == '1x1' and got[0]['prompt'].startswith('29 year')
        for f in (d / 'portraits' / play.stem).glob('*.png'):
            f.unlink() if conf['kind'] == 'comfy' else None
    for bad in ('../config.json', 'x/../../config.json', '../../x.png', f'{play.stem}/none.png', str(d / 'config.json'), '', play.stem):
        assert art.read(bad) is None, bad
    mods = [{'name': 'm', 'kind': 'mock'}]
    data = {**json.loads(play.read_text(encoding='utf-8')), 'file': play.stem}
    for names in ('', 'japan'):      # 이름을 새로 뽑아도 그 인물의 그림이 따라간다
        g = engine.Game(data, {'count': 9, 'names': names}, mods)
        assert all(p.face.split('/')[1].split('.')[0] == (p.char.get('key') or p.name) for p in g.players)
    assert not engine.Game({**data, 'file': 'none'}, {'count': 5}, mods).players[0].face
print('초상화 길 통과')
