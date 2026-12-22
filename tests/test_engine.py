"""모델 없이 가짜 답으로 규칙과 비밀 새기를 두 언어로 시험한다.   python tests/test_engine.py [판 수] [첫 번호]"""
import json, random, re, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine, models, novel
from engine import KNIGHT, MADMAN, SEER, WOLF, Game

PLAY = json.loads((ROOT / 'plays' / '저택.json').read_text(encoding='utf-8'))
ENGLISH = json.loads((ROOT / 'plays' / 'invitation.en.json').read_text(encoding='utf-8'))
MODS = [{'name': f'MODELNAME{i}', 'kind': 'mock', 'strength': '강' if i < 4 else '약'} for i in range(7)]
MARK = r'SECRET<(\S+?)>'      # 속마음마다 누구 것인지 적어 두고 어디로 새는지 본다
WORDS = {      # 언어마다 다른 찾을 글
    'ko': {'host': ('점친', '귓속말'), 'me': r'참가자 (\S+?)이다', 'over': '게임이 끝났다', 'wolf': ('동료 인랑', '귓속말'), 'seer': '점친 결과', 'card': '[당신의 카드]',
           'choose': r'고를 수 있는 사람: (.+)', 'night': ('점쳤다', '지킨다'), 'keys': ('속마음', '말', '대상')},
    'en': {'host': ('Vision:', 'whisper from'), 'me': r'You are (\S+), a player', 'over': 'The game is over', 'wolf': ('Your packmates', 'whisper from'), 'seer': 'Vision:', 'card': '[Your card]',
           'choose': r'You may choose: (.+)', 'night': ('Looked into', 'Stands guard'), 'keys': ('thought', 'say', 'target')},
}
HANGUL = re.compile('[가-힣]')


def one(seed):
    rng, box = random.Random(seed), {}
    play = ENGLISH if seed % 2 else PLAY
    W, en = WORDS[play['lang']], play['lang'] == 'en'
    n, humans = rng.randint(5, 9), rng.randint(0, 3)
    people = [{'nick': f'NICK{i}', 'token': f't{i}'} for i in range(humans)]
    drama, anon = rng.random() < .7, rng.random() < .7
    text_of = lambda c: [c['secret'], c['want'], c['knows']['text']]

    def ask(m, system, user, *_):
        g = box['g']
        assert not en or not HANGUL.search(system + user), '영어판 지시에 한글: ' + str(HANGUL.search(system + user))
        if f'"{W["keys"][0]}"' not in system:      # 진행자
            assert 'SECRET<' not in user and not any(x in user for x in W['host']), '진행자에게 샘'
            assert not any(t in user for p in g.players for t in text_of(p.char)), '진행자에게 카드가 샘'
            return 'host line'
        me, end = re.search(W['me'], system).group(1), W['over'] in user
        p = next(x for x in g.players if x.name == me)
        assert p.alive or end, '죽은 자리에 물음'
        assert all(o == me for o in re.findall(MARK, system + user)), '속마음이 샘'
        assert p.role == WOLF or not any(x in user for x in W['wolf']), '인랑끼리의 말이 샘'
        assert p.role == SEER or W['seer'] not in user, '점괘가 샘'
        for x in g.players:
            assert x is p or not any(t in system + user for t in text_of(x.char)), f'{x.name}의 카드가 {me}에게 샘'
            assert end or not x.person or x.person['nick'] not in system + user, '사람인 것이 샘'
        assert end or 'MODELNAME' not in system + user, '모델 이름이 샘'
        assert drama == (W['card'] in system)
        c = re.search(W['choose'], user)
        if rng.random() < .05:
            return 'broken'
        if rng.random() < .02:
            raise models.ModelError('fake error')
        return 'hm ' + json.dumps(dict(zip(W['keys'], (f'SECRET<{me}>', f'{me} speaks', rng.choice(c.group(1).split(', ')) if c else ''))), ensure_ascii=False)

    class Watched(Game):
        def ask_person(self, p, task, choices, speak):
            if rng.random() < .15:
                p.missed += 1
                return None
            return f'SECRET<{p.name}>', f'{p.name} speaks' if speak else '', rng.choice(choices) if choices else None

        def emit(self, *a, **k):
            super().emit(*a, **k)
            v = self.public_view()
            s = json.dumps(v, ensure_ascii=False)
            out = [e['who'] for e in self.events if e.get('final')]
            assert 'SECRET<' not in s and not any(x in s for x in W['night']), '손님 화면에 샘'
            assert not en or not HANGUL.search(v['status'] + self.status + ''.join(e['text'] for e in self.events)), '영어판 화면에 한글'
            for p, q in zip(self.players, v['players']):
                assert ('role' in q) == (p.name in out) and ('model' in q) == (p.name in out), '정체가 먼저 샘'
                assert p.name in out or p.char['secret'] not in s, '카드가 먼저 샘'
                assert p.name in out or not anon or 'person' not in q, '사람인 것이 먼저 샘'
                assert p.name in out or not p.person or p.person['nick'] not in s, '별명이 먼저 샘'
                if p.person and not p.alive and not self.done:
                    assert (self.person_view(p)['ghost'] is not None) == self.o['ghost']
                elif p.person:
                    mine = json.dumps(self.person_view(p), ensure_ascii=False)
                    assert all(o == p.name for o in re.findall(MARK, mine)) and not self.person_view(p)['ghost'], '남의 비밀이 샘'
            if self.stage == self.asleep:
                assert not any(p.name in v['status'] for p in self.players), '밤에 누구 차례인지 샘'
    g = box['g'] = Watched(play, {'count': n, 'names': rng.choice(['', *engine.NAMES]),'drama': drama, 'anonymous': anon, 'ghost': rng.random() < .5, 'laps': rng.randint(1, 2)}, MODS, people, MODS[0], ask, rng)
    assert len(g.players) == n and sorted(p.role for p in g.players) == sorted(engine.roles_for(n)) and len({p.name for p in g.players}) == n
    assert sum(bool(p.person) for p in g.players) == humans
    if not humans:
        by = {r: [p.model['strength'] for p in g.players if p.role == r] for r in (WOLF, MADMAN, SEER)}
        assert by[WOLF][0] != by[WOLF][-1] or len(by[WOLF]) == 1, by
    g.play()
    assert g.winner, g.events[-1]
    assert sum(bool(e.get('final')) for e in g.events) == n
    v = g.public_view()
    assert v['open'] and 'SECRET<' in json.dumps(v, ensure_ascii=False) and ('truth' in [e['kind'] for e in v['events']]) == drama
    w, a = sum(p.alive and p.role == WOLF for p in g.players), sum(p.alive for p in g.players)
    assert (w == 0) if g.winner == '마을' else (w > 0 and w >= a - w), '승패 판정이 틀림'
    guards = [(e['day'], e['target']) for e in g.events if e['kind'] == 'secret' and e['role'] == KNIGHT]
    assert all(not (y[0] == x[0] + 1 and x[1] == y[1]) for x, y in zip(guards, guards[1:])), '같은 사람을 이어 지킴'
    assert not any(e['kind'] == 'secret' and e['role'] == WOLF and e['day'] == 0 for e in g.events), '첫날 밤 습격'
    assert len(novel.chapters(g.events)) == g.day + 1, '소설 장 나누기'
    story = novel.lines(g.events, (), g.t)
    assert not en or not HANGUL.search(story), '영어 소설 재료에 한글'
    return g.winner


def names():
    """이름 바꾸기: 옛 이름이 어디에도 남지 않고, 정해 둔 인물이 그대로 이어지고, 조사가 맞는지."""
    for play in (PLAY, ENGLISH):
        old = [c['name'] for c in play['characters']]
        for style in engine.NAMES:
            new = engine.rename(play, style, random.Random(1))
            got = [c.pop('name') for c in new['characters']]
            assert [c.pop('key') for c in new['characters']] == old and len(set(got)) == 9
            text = json.dumps(new, ensure_ascii=False)
            assert not any(re.search(rf'\b{x}\b', text) for x in old), '옛 이름이 남음'
            assert all(c['knows']['about'] in got and c['knows']['about'] in c['knows']['text'] for c in new['characters'])
            for x in got if play is PLAY else ():
                last = (ord(x[-1]) - 0xAC00) % 28 > 0
                assert not re.search(x + ('[가는를와]' if last else '[은을과]') + '(?![가-힣])', text), f'조사가 틀림: {x}'
    g = Game(ENGLISH, {'count': 5, 'names': 'japan'}, [{**MODS[0], 'character': 'Silas', 'max_seats': 1}, *MODS[1:]], rng=random.Random(3))
    assert next(p for p in g.players if p.model.get('character')).char['key'] == 'Silas'
    assert re.findall(r"(\S+): '(\S+)'", re.search(r'ROLE_EN = \{(.+?)\}', (ROOT / 'web' / 'common.js').read_text(encoding='utf-8'))[1].replace("'마을 사람'", '마을_사람')) == [(k.replace(' ', '_'), v) for k, v in engine.ENGLISH.items()], '화면의 역할 이름이 다름'


def stray():
    """섞인 글자는 지우되 자기 모델 이름은 남기는지."""
    mods = [{'name': '한글 모델', 'kind': 'mock'}]
    for said, want in (('I was played by 한글 모델!', 'I was played by 한글 모델!'), ('Hello 여러분, 한글 모델 here', 'Hello , 한글 모델 here')):
        g = Game(ENGLISH, {'count': 5}, mods, ask=lambda *_: json.dumps({'thought': 'x', 'say': said}))
        assert g.ask(g.players[0], 'speak')[1] == want


def fixed():
    """모델에 정해 둔 인물과 역할이 지켜지는지, 모자라면 알려 주는지."""
    mods = [{**MODS[0], 'character': '최무진', 'role': WOLF, 'max_seats': 1}, *MODS[1:]]
    for s in range(200):
        g = Game(PLAY, {'count': 7}, mods, [{'nick': 'a', 'token': 'b'}], rng=random.Random(s))
        assert next(p for p in g.players if p.name == '최무진').role == WOLF
    for bad in ({'count': 4}, {'count': 10}):
        try:
            Game(PLAY, bad, MODS)
            assert False
        except ValueError:
            pass
    try:
        Game(PLAY, {'count': 7}, [{**MODS[0], 'max_seats': 2}])
        assert False
    except ValueError:
        pass


def person():
    """진짜 기다림: 답, 틀린 답, 시간 지남, AI 대역, 돌아오기, 멈춤."""
    g = Game(PLAY, {'count': 5, 'speak_seconds': 1, 'pick_seconds': 1}, MODS, [{'nick': '손님', 'token': 't'}], ask=lambda m, s, u, *_: '{"속마음":"x","말":"대역의 말","대상":""}')
    p = next(x for x in g.players if x.person)
    got = []
    t = threading.Thread(target=lambda: got.append(g.ask(p, '말하라')))
    t.start()
    time.sleep(.2)
    q = g.person_view(p)['asking']
    assert g.answer(p, {'id': q['id'] + 1, 'said': 'x'}) and g.answer(p, {'id': q['id'], 'said': '  '})
    assert not g.answer(p, {'id': q['id'], 'said': ' 안녕\n하시오 ', 'thought': '속'})
    t.join()
    assert got == [('속', '안녕 하시오', None)]
    assert g.ask(p, '말하라') == ('', '', None) and p.missed == 1
    assert g.ask(p, '말하라')[1] == '대역의 말' and p.missed == 2 and g.ask(p, '말하라')[1] == '대역의 말'
    p.missed = 0
    t = threading.Thread(target=lambda: got.append(g.ask(p, '말하라')))
    t.start()
    time.sleep(.2)
    g.go.clear()
    time.sleep(1.6)
    assert t.is_alive() and p.asking, '멈춘 동안 시간이 감'
    q = g.person_view(p)['asking']
    g.go.set()
    assert not g.answer(p, {'id': q['id'], 'said': '늦지 않았다'})
    t.join()
    assert got[-1][1] == '늦지 않았다'


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    names(), stray(), fixed(), person()
    n, first = (int(sys.argv[i]) if len(sys.argv) > i else d for i, d in ((1, 300), (2, 0)))
    won = [one(s) for s in range(first, first + n)]
    print(f'{n}판 모두 통과 | 마을 {won.count("마을")} 인랑 {won.count("인랑")}')
