"""서버를 --demo 로 띄우고 사람 둘이 참가해 한 판을 끝까지 치른다. 막아야 할 요청이 막히는지도 본다.   python tests/test_server.py"""
import http.client, json, re, subprocess, sys, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ADMIN, GUEST = 8910, 8911


def call(port, method, path, body=None, token='', host=None, mark=True):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=20)
    h = {'X-Token': token, **({'X-Curtain': '1'} if mark else {}), **({'Host': host} if host else {})}
    c.request(method, path, None if body is None else json.dumps(body), h)
    r = c.getresponse()
    raw = r.read()
    c.close()
    return r.status, json.loads(raw) if 'json' in r.getheader('Content-Type') else raw.decode()


def main():
    s, v = call(ADMIN, 'GET', '/config')
    assert s == 200 and len(v['models']) == 7 and 'base_url' not in json.dumps(v)
    assert call(ADMIN, 'GET', '/config', host='evil.example')[0] == 403, '다른 이름으로 들어옴'
    assert call(ADMIN, 'POST', '/start', {}, mark=False)[0] == 400, '다른 페이지가 보낸 시작이 먹힘'
    for p in ('/config', '/story/x.md', '/../config.json', '/config.json', '/engine.py'):
        assert call(GUEST, 'GET', p)[0] == 400, p
    for p in ('/start', '/config', '/stop', '/kick'):
        assert call(GUEST, 'POST', p, {})[0] == 400, p
    assert all(call(p, 'GET', x)[0] == 200 for p in (ADMIN, GUEST) for x in ('/', '/common.js', '/common.css'))
    assert call(ADMIN, 'POST', '/config', {'options': {'count': 30}})[0] == 400 and call(ADMIN, 'POST', '/config', {'options': {'count': 'x'}})[0] == 400
    assert call(ADMIN, 'POST', '/config', {'options': {'count': 6, 'laps': 1, 'speak_seconds': 15, 'pick_seconds': 15}, 'join_code': '달밤', 'models': [{'name': '가짜 2호', 'temperature': '0.7', 'extra': '짧게', 'kind': 'command'}]})[0] == 200
    m = next(x for x in call(ADMIN, 'GET', '/config')[1]['models'] if x['name'] == '가짜 2호')
    assert m['temperature'] == .7 and m['extra'] == '짧게' and m['kind'] == 'mock', '화면에서 바꾸면 안 되는 칸이 바뀜'
    assert call(GUEST, 'POST', '/join', {'nick': '갑', 'code': '틀림'})[0] == 400
    one, two = (call(GUEST, 'POST', '/join', {'nick': n, 'code': '달밤'})[1]['token'] for n in ('  갑  돌이 ', '을순이'))
    assert call(GUEST, 'POST', '/join', {'nick': '을순이', 'code': '달밤'})[0] == 400
    assert call(GUEST, 'GET', '/state', token=one)[1]['lobby'] | {'left': 0} == {'open': True, 'people': ['갑 돌이', '을순이'], 'count': 6, 'code': True, 'mine': True, 'left': 0}
    assert call(ADMIN, 'POST', '/start', {})[0] == 200 and call(ADMIN, 'POST', '/start', {})[0] == 400
    assert call(GUEST, 'POST', '/join', {'nick': '병', 'code': '달밤'})[0] == 400
    answered, t0 = 0, time.time()
    while time.time() - t0 < 90:
        s, pub = call(GUEST, 'GET', '/state')
        if pub['open']:
            break
        assert not pub['you'] and '이 속셈은' not in json.dumps(pub, ensure_ascii=False)
        assert '갑 돌이' not in json.dumps(pub['players'], ensure_ascii=False) or pub['events'][-1].get('final') or any(e.get('final') for e in pub['events'])
        for token in (one, two):
            q = call(GUEST, 'GET', '/state', token=token)[1]['you']['asking']
            if q:
                assert call(GUEST, 'POST', '/answer', {'id': q['id'], 'said': 'x', 'target': '없는 사람'}, 'wrong')[0] == 400
                s, r = call(GUEST, 'POST', '/answer', {'id': q['id'], 'said': '<b>사람의 말</b>', 'thought': '사람 속마음', 'target': (q['choices'] or [''])[0]}, token)
                answered += s == 200
        time.sleep(.1)
    assert pub['open'], '시간 안에 끝나지 않음'
    s = json.dumps(pub, ensure_ascii=False)
    assert answered >= 4 and '사람 (갑 돌이)' in s and '사람 속마음' in s, answered
    n = len(pub['events'])
    assert len(call(GUEST, 'GET', f'/state?game={pub["game"]}&since={n - 2}')[1]['events']) == 2
    assert call(ADMIN, 'POST', '/story', {})[0] == 200
    for _ in range(50):
        v = call(ADMIN, 'GET', '/state')[1]
        if v['story'].endswith('.md'):
            break
        time.sleep(.2)
    text = call(ADMIN, 'GET', '/story/' + v['story'])[1]['text']
    (ROOT / 'stories' / v['story']).unlink()
    assert re.search(r'## 1장', text), text
    # 언어 바꾸기: 극본을 영어로 바꾸면 알림과 다음 판이 영어가 된다
    assert call(ADMIN, 'POST', '/config', {'play': 'invitation.en.json', 'options': {'names': 'japan'}})[0] == 200
    v = call(ADMIN, 'GET', '/config')[1]
    assert v['lang'] == 'en' and {p['lang'] for p in v['plays']} == {'ko', 'en'}
    assert call(ADMIN, 'POST', '/config', {'options': {'names': 'nowhere'}}) == (400, {'error': 'No such name list'})
    assert call(GUEST, 'POST', '/join', {'nick': 'a', 'code': 'x'}) == (400, {'error': 'Wrong join code'})
    assert call(ADMIN, 'POST', '/start', {})[0] == 200
    time.sleep(1)
    v = call(GUEST, 'GET', '/state')[1]
    assert v['lang'] == 'en' and not re.search('[가-힣]', json.dumps(v, ensure_ascii=False)), v
    call(ADMIN, 'POST', '/stop', {})
    print(f'통과 | 사람 답 {answered}번, {n}줄, {time.time() - t0:.0f}초')


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    p = subprocess.Popen([sys.executable, '-u', str(ROOT / 'server.py'), '--demo'])
    try:
        time.sleep(1.5)
        assert p.poll() is None, '서버가 뜨지 않음'
        main()
    finally:
        p.kill()
