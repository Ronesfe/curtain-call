"""끝난 판의 기록을 소설로 쓴다. 하루를 한 장으로 나눠 진행자 모델에게 차례로 맡긴다.
  python novel.py records\\파일.jsonl [모델 이름]   -> stories\\파일.md
"""
import json, sys
from pathlib import Path

import models

HERE = Path(__file__).resolve().parent
RULE = ('당신은 추리소설가다. 받은 기록을 한국어 소설의 한 장으로 써라. 3인칭 과거형.\n'
        '- 일어난 일, 순서, 투표 결과, 누가 죽었는지는 기록과 똑같아야 한다. 새 사건이나 새 인물을 만들지 마라.\n'
        '- 말은 인물의 말투를 살려 다듬되 뜻을 바꾸지 마라. 모든 말을 옮기지 말고 긴장이 생기는 대목을 골라 장면으로 써라.\n'
        '- 속마음은 인물 하나를 골라 그 사람의 눈으로 보여 주어라. 누가 인랑인지 기록에 적혀 있지 않으면 짐작해서 밝히지 마라.\n'
        '- 몸짓, 방, 빛, 소리를 넣어 장면을 보이게 하라. "인랑 게임", "투표", "점쟁이" 말고 다른 게임 용어나 기호는 쓰지 마라.\n'
        '- 제목 없이 본문만, 한글 1500~2500자.')


def chapters(events):
    """아침마다 장을 나눈다. 커튼콜은 마지막 장으로."""
    out = [[]]
    for e in events:
        if e['kind'] == 'phase' and (e['text'].endswith('일째 아침') and e['day'] > 1 or e['text'] == '게임 끝'):
            out.append([])
        out[-1].append(e)
    return [c for c in out if any(e['kind'] != 'phase' for e in c)]


def lines(events, wolves=()):
    """wolves 를 주면 정체가 드러나지 않게 적는다. 작가가 모르면 독자에게 미리 말할 수도 없다."""
    out = []
    for e in events:
        k, who = e['kind'], e.get('who', '')
        if wolves and k == 'secret':
            out.append('(아무도 모르게) ' + {'인랑': f'누군가가 어둠 속에서 {e["target"]} 쪽으로 움직인다.', '점쟁이': '누군가가 한 사람의 정체를 알아냈다.'}.get(e.get('role'), '누군가가 한 사람의 방문 앞을 지킨다.'))
            continue
        if wolves and who in wolves:
            e = {**e, 'thought': ''}
        if k == 'votes' or ' 투표: ' in e.get('text', ''):
            got = {}
            for x in e['text'].split(': ', 1)[1].split(', '):
                a, _, b = x.partition('→')
                got.setdefault(b, []).append(a)
            out.append('투표 결과: ' + ', '.join(f'{b} {len(a)}표({", ".join(a)}가 찍음)' for b, a in sorted(got.items(), key=lambda x: -len(x[1]))))
            continue
        if k in ('error', 'system', 'dead', 'host'):
            continue
        if k == 'phase':
            out.append(f'\n[{e["text"]}]')
        elif k == 'speech':
            out.append(f'{who}{"(유언)" if e.get("last") else ""}: {e["text"]}')
        elif k == 'secret':
            out.append(f'(아무도 모르게) {e.get("role")} {who}: {e["text"]}' + (f' -> 노린 사람: {e["target"]}' if e.get('role') == '인랑' else ''))
        elif k != 'vote_secret':
            out.append(e['text'])
        if e.get('thought') and k != 'vote_secret':
            out.append(f'  ({who}의 속마음: {e["thought"]})')
    return '\n'.join(out)


def write(title, players, events, model, step=lambda i, n: None):
    parts, out, wolves = chapters(events), [], [p['name'] for p in players if p['role'] in ('인랑', '점쟁이', '광인')]
    gone = []
    for i, part in enumerate(parts, 1):
        step(i, len(parts))
        last, before = i == len(parts), gone[:]
        gone += [e['who'] for e in part if e['kind'] == 'dead']
        part = [e for e in part if not (e.get('final') and e['who'] in gone)]      # 죽은 사람의 커튼콜 인사는 소설에 넣지 않는다
        state = (f'이 장이 시작될 때 이미 죽은 사람: {", ".join(before) or "없음"}. 죽은 사람은 장면에 나오거나 말하지 못한다.\n'
                 f'이 장이 끝날 때 살아 있는 사람: {", ".join(p["name"] for p in players if p["name"] not in gone)}.')
        people = '\n'.join(f'- {p["name"]}: {p["who"]}.' + (f' 정체는 {p["role"]}.' if last else '') + (f' 숨기는 것: {p["card"]["secret"]}' if (p.get('card') or {}).get('secret') else '') for p in players)
        text = models.ask(model, RULE, f'[등장인물 - 작가만 아는 것]\n{people}\n\n' + (f'[앞 장의 끝부분]\n{out[-1][-900:]}\n\n' if out else '')
                          + f'[산 사람과 죽은 사람]\n{state}\n\n[이번 장의 기록]\n{lines(part, () if last else wolves)}\n\n[할 일] {i}장을 써라. ' + ('마지막 장이다. 진실이 드러나고 살아남은 이들이 저택을 떠나는 데까지 쓰고, AI 나 모델 이름, 배우 이야기는 빼라.' if last else '다음 장이 궁금해지게 끝내라.'), 6000)
        out.append(text)
    return f'# {title}\n\n' + '\n\n'.join(f'## {i}장\n\n{t}' for i, t in enumerate(out, 1)) + '\n'


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    src = Path(sys.argv[1])
    rows = [json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()]
    conf = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    name = sys.argv[2] if len(sys.argv) > 2 else conf.get('host')
    model = next((m for m in conf['models'] if m['name'] == name), None) or sys.exit(f'config.json 에 없는 모델입니다: {name}')
    players = [{**p, 'who': p.get('who') or p.get('persona', '')} for p in rows[0]['players']]
    (HERE / 'stories').mkdir(exist_ok=True)
    out = HERE / 'stories' / (src.stem + '.md')
    out.write_text(write(rows[0].get('title') or '아홉 사람의 밤', players, rows[1:], model, lambda i, n: print(f'{i}/{n}장', flush=True)), encoding='utf-8')
    print(out)
