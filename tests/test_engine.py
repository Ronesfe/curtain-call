"""모델 없이 가짜 답으로 규칙과 비밀 새기를 시험한다.   python tests/test_engine.py [판 수]"""
import json, random, re, sys, threading, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import engine, models
from engine import KNIGHT, MADMAN, SEER, WOLF, Game

PLAY = json.loads((ROOT / 'plays' / '저택.json').read_text(encoding='utf-8'))
MODS = [{'name': f'모델이름{i}', 'kind': 'mock', 'strength': '강' if i < 4 else '약'} for i in range(7)]


def one(seed):
    rng, box = random.Random(seed), {}
    n, humans = rng.randint(5, 9), rng.randint(0, 3)
    people = [{'nick': f'별명{i}', 'token': f't{i}'} for i in range(humans)]
    drama, anon = rng.random() < .7, rng.random() < .7
    text_of = lambda c: [c['secret'], c['want'], c['knows']['text']]

    def ask(m, system, user, *_):
        g = box['g']
        if '"속마음"' not in system:      # 진행자
            assert '비밀표시' not in user and '점친' not in user and '귓속말' not in user, '진행자에게 샘'
            assert not any(t in user for p in g.players for t in text_of(p.char)), '진행자에게 카드가 샘'
            return '진행'
        me, end = re.search(r'참가자 (\S+?)이다', system).group(1), '게임이 끝났다' in user
        p = next(x for x in g.players if x.name == me)
        assert p.alive or end, '죽은 자리에 물음'
        assert all(o == me for o in re.findall(r'비밀표시(\S+?)끝', system + user)), '속마음이 샘'
        assert p.role == WOLF or ('동료 인랑' not in user and '귓속말' not in user), '인랑끼리의 말이 샘'
        assert p.role == SEER or '점친 결과' not in user, '점괘가 샘'
        for x in g.players:
            assert x is p or not any(t in system + user for t in text_of(x.char)), f'{x.name}의 카드가 {me}에게 샘'
            assert end or not x.person or x.person['nick'] not in system + user, '사람인 것이 샘'
        assert end or '모델이름' not in system + user, '모델 이름이 샘'
        assert drama or '카드' not in system
        c = re.search(r'고를 수 있는 사람: (.+)', user)
        if rng.random() < .05:
            return '깨진 답'
        if rng.random() < .02:
            raise models.ModelError('가짜 오류')
        return '음 ' + json.dumps({'속마음': f'비밀표시{me}끝', '말': f'{me}의 말', '대상': rng.choice(c.group(1).split(', ')) if c else ''}, ensure_ascii=False)

    class Watched(Game):
        def ask_person(self, p, task, choices, speak):
            if rng.random() < .15:
                p.missed += 1
                return None
            return f'비밀표시{p.name}끝', f'{p.name}의 말' if speak else '', rng.choice(choices) if choices else None

        def emit(self, *a, **k):
            super().emit(*a, **k)
            v = self.public_view()
            s = json.dumps(v, ensure_ascii=False)
            out = [e['who'] for e in self.events if e.get('final')]
            assert '비밀표시' not in s and '점쳤다' not in s and '지킨다' not in s, '손님 화면에 샘'
            for p, q in zip(self.players, v['players']):
                assert ('role' in q) == (p.name in out) and ('model' in q) == (p.name in out), '정체가 먼저 샘'
                assert p.name in out or p.char['secret'] not in s, '카드가 먼저 샘'
                assert p.name in out or not anon or 'person' not in q, '사람인 것이 먼저 샘'
                assert p.name in out or not p.person or p.person['nick'] not in s, '별명이 먼저 샘'
                if p.person and not p.alive and not self.done:
                    assert (self.person_view(p)['ghost'] is not None) == self.o['ghost']
                elif p.person:
                    mine = json.dumps(self.person_view(p), ensure_ascii=False)
                    assert all(o == p.name for o in re.findall(r'비밀표시(\S+?)끝', mine)) and not self.person_view(p)['ghost'], '남의 비밀이 샘'
            if self.stage == engine.NIGHT:
                assert not any(p.name in v['status'] for p in self.players), '밤에 누구 차례인지 샘'
    g = box['g'] = Watched(PLAY, {'count': n, 'drama': drama, 'anonymous': anon, 'ghost': rng.random() < .5, 'laps': rng.randint(1, 2)}, MODS, people, MODS[0], ask, rng)
    assert len(g.players) == n and sorted(p.role for p in g.players) == sorted(engine.roles_for(n)) and len({p.name for p in g.players}) == n
    assert sum(bool(p.person) for p in g.players) == humans
    if not humans:
        by = {r: [p.model['strength'] for p in g.players if p.role == r] for r in (WOLF, MADMAN, SEER)}
        assert by[WOLF][0] != by[WOLF][-1] or len(by[WOLF]) == 1, by
    g.play()
    assert g.winner, g.events[-1]
    assert sum(bool(e.get('final')) for e in g.events) == n
    v = g.public_view()
    assert v['open'] and '비밀표시' in json.dumps(v, ensure_ascii=False) and ('truth' in [e['kind'] for e in v['events']]) == drama
    w, a = sum(p.alive and p.role == WOLF for p in g.players), sum(p.alive for p in g.players)
    assert (w == 0) if g.winner == '마을' else (w > 0 and w >= a - w), '승패 판정이 틀림'
    guards = [(e['day'], e['target']) for e in g.events if e['kind'] == 'secret' and e['role'] == KNIGHT]
    assert all(not (y[0] == x[0] + 1 and x[1] == y[1]) for x, y in zip(guards, guards[1:])), '같은 사람을 이어 지킴'
    assert not any(e['kind'] == 'secret' and e['role'] == WOLF and e['day'] == 0 for e in g.events), '첫날 밤 습격'
    return g.winner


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
    fixed(), person()
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 300
    won = [one(s) for s in range(n)]
    print(f'{n}판 모두 통과 | 마을 {won.count("마을")} 인랑 {won.count("인랑")}')
