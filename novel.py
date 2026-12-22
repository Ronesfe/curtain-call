"""끝난 판의 기록을 소설로 쓴다. 하루를 한 장으로 나눠 진행자 모델에게 차례로 맡긴다.
  python novel.py records\\파일.jsonl [모델 이름]   -> stories\\파일.md
"""
import json, sys
from pathlib import Path

import lang, models
from engine import ENGLISH

HERE = Path(__file__).resolve().parent
RULE = {
    'ko': '당신은 추리소설가다. 받은 기록을 한국어 소설의 한 장으로 써라. 3인칭 과거형.\n'
          '- 일어난 일, 순서, 투표 결과, 누가 죽었는지는 기록과 똑같아야 한다. 새 사건이나 새 인물을 만들지 마라.\n'
          '- 말은 인물의 말투를 살려 다듬되 뜻을 바꾸지 마라. 모든 말을 옮기지 말고 긴장이 생기는 대목을 골라 장면으로 써라.\n'
          '- 속마음은 인물 하나를 골라 그 사람의 눈으로 보여 주어라. 누가 인랑인지 기록에 적혀 있지 않으면 짐작해서 밝히지 마라.\n'
          '- 몸짓, 방, 빛, 소리를 넣어 장면을 보이게 하라. "인랑 게임", "투표", "점쟁이" 말고 다른 게임 용어나 기호는 쓰지 마라.\n'
          '- 제목 없이 본문만, 한글 1500~2500자.',
    'en': 'You are a mystery novelist. Turn the record you are given into one chapter of an English novel, in third person and past tense.\n'
          '- What happened, in what order, how the votes fell and who died must match the record exactly. Do not invent events or characters.\n'
          '- Polish the dialogue in each character\'s own voice without changing its meaning. Do not copy every line; pick the moments of tension and write them as scenes.\n'
          '- Show private thoughts through the eyes of one character. If the record does not say who is a Werewolf, do not guess or reveal it.\n'
          '- Let the reader see gestures, rooms, light and sound. Apart from words such as werewolf, vote and seer, use no game jargon or symbols.\n'
          '- Body text only, no heading, 600 to 1000 words.',
}


def chapters(events):
    """아침마다 장을 나눈다. 커튼콜은 마지막 장으로."""
    out = [[]]
    for e in events:
        mark = e.get('mark') or {'일째 아침': 'morning', '게임 끝': 'end'}.get(e.get('text', '').lstrip('0123456789'))      # mark 가 없는 옛 기록도 읽는다
        if e['kind'] == 'phase' and (mark == 'morning' and e['day'] > 1 or mark == 'end'):
            out.append([])
        out[-1].append(e)
    return [c for c in out if any(e['kind'] != 'phase' for e in c)]


def lines(events, hide, t):
    """hide 에 이름을 주면 정체가 드러나지 않게 적는다. 작가가 모르면 독자에게 미리 말할 수도 없다."""
    out, hush = [], t('(아무도 모르게) ', '(unseen by anyone) ')
    for e in events:
        k, who = e['kind'], e.get('who', '')
        if hide and k == 'secret':
            out.append(hush + {'인랑': t(f'누군가가 어둠 속에서 {e["target"]} 쪽으로 움직인다.', f'someone moves through the dark toward {e["target"]}.'),
                               '점쟁이': t('누군가가 한 사람의 정체를 알아냈다.', 'someone has learned what one person really is.')}.get(e.get('role'), t('누군가가 한 사람의 방문 앞을 지킨다.', 'someone keeps watch outside a door.')))
            continue
        if who in hide:
            e = {**e, 'thought': ''}
        if k == 'votes' or ' 투표: ' in e.get('text', ''):
            got = {}
            for x in e['text'].split(': ', 1)[1].split(', '):
                a, _, b = x.partition('→')
                got.setdefault(b, []).append(a)
            out.append(t('투표 결과: ', 'Result of the vote: ') + ', '.join(t(f'{b} {len(a)}표({", ".join(a)}가 찍음)', f'{b} {len(a)} (from {", ".join(a)})') for b, a in sorted(got.items(), key=lambda x: -len(x[1]))))
            continue
        if k in ('error', 'system', 'dead', 'host'):
            continue
        if k == 'phase':
            out.append(f'\n[{e["text"]}]')
        elif k == 'speech':
            out.append(f'{who}{t("(유언)", " (last words)") if e.get("last") else ""}: {e["text"]}')
        elif k == 'secret':
            role = e.get('role')
            out.append(f'{hush}{t(role, ENGLISH.get(role, role))} {who}: {e["text"]}' + (t(' -> 노린 사람: ', ' -> target: ') + e['target'] if role == '인랑' else ''))
        elif k != 'vote_secret':
            out.append(e['text'])
        if e.get('thought') and k != 'vote_secret':
            out.append(t(f'  ({who}의 속마음: {e["thought"]})', f'  ({who} thinks: {e["thought"]})'))
    return '\n'.join(out)


def write(title, players, events, model, step=lambda i, n: None, to='ko'):
    t = lambda ko, en: lang.t(ko, en, to)
    parts, out, gone = chapters(events), [], []
    special = [p['name'] for p in players if p['role'] in ('인랑', '점쟁이', '광인')]
    for i, part in enumerate(parts, 1):
        step(i, len(parts))
        last, before = i == len(parts), gone[:]
        gone += [e['who'] for e in part if e['kind'] == 'dead']
        part = [e for e in part if not (e.get('final') and e['who'] in gone)]      # 죽은 사람의 커튼콜 인사는 소설에 넣지 않는다
        dead, living = ', '.join(before) or t('없음', 'nobody'), ', '.join(p['name'] for p in players if p['name'] not in gone)
        people = '\n'.join(f'- {p["name"]}: {p["who"]}.' + (t(f' 정체는 {p["role"]}.', f' Role: {ENGLISH.get(p["role"], p["role"])}.') if last else '')
                           + (t(' 숨기는 것: ', ' Secret: ') + p['card']['secret'] if (p.get('card') or {}).get('secret') else '') for p in players)
        record, tail = lines(part, () if last else special, t), out[-1][-900:] if out else ''
        out.append(models.ask(model, RULE[to], t(
            f'[등장인물 - 작가만 아는 것]\n{people}\n\n' + (f'[앞 장의 끝부분]\n{tail}\n\n' if tail else '')
            + f'[산 사람과 죽은 사람]\n이 장이 시작될 때 이미 죽은 사람: {dead}. 죽은 사람은 장면에 나오거나 말하지 못한다.\n이 장이 끝날 때 살아 있는 사람: {living}.\n\n[이번 장의 기록]\n{record}\n\n[할 일] {i}장을 써라. '
            + ('마지막 장이다. 진실이 드러나고 살아남은 이들이 저택을 떠나는 데까지 쓰고, AI 나 모델 이름, 배우 이야기는 빼라.' if last else '다음 장이 궁금해지게 끝내라.'),
            f'[Characters - known only to the author]\n{people}\n\n' + (f'[How the previous chapter ended]\n{tail}\n\n' if tail else '')
            + f'[The living and the dead]\nAlready dead when this chapter begins: {dead}. The dead cannot appear or speak.\nAlive when this chapter ends: {living}.\n\n[Record of this chapter]\n{record}\n\n[Your task] Write chapter {i}. '
            + ('This is the final chapter. Take it to the point where the truth comes out and the survivors leave the mansion. Leave out anything about AI, model names or actors.' if last else 'End it so that the reader wants the next chapter.')), 6000))
    return f'# {title}\n\n' + '\n\n'.join(t(f'## {i}장', f'## Chapter {i}') + f'\n\n{x}' for i, x in enumerate(out, 1)) + '\n'


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    src = Path(sys.argv[1])
    rows = [json.loads(x) for x in src.read_text(encoding='utf-8').splitlines()]
    conf = json.loads((HERE / 'config.json').read_text(encoding='utf-8'))
    name = sys.argv[2] if len(sys.argv) > 2 else conf.get('host')
    model = next((m for m in conf['models'] if m['name'] == name), None) or sys.exit(f'config.json 에 없는 모델입니다 (no such model): {name}')
    players = [{**p, 'who': p.get('who') or p.get('persona', '')} for p in rows[0]['players']]
    (HERE / 'stories').mkdir(exist_ok=True)
    out = HERE / 'stories' / (src.stem + '.md')
    out.write_text(write(rows[0].get('title') or '아홉 사람의 밤', players, rows[1:], model, lambda i, n: print(f'{i}/{n}', flush=True), rows[0].get('lang', 'ko')), encoding='utf-8')
    print(out)
