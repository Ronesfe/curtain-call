"""인물 그림. portraits/극본 파일 이름/인물 이름.png 이 있으면 화면에 나온다. 직접 넣어도 되고 이 파일로 만들어도 된다.
Portraits. Drop files into portraits/<play>/<character>.png, or let this script make the missing ones.
  python art.py plays/invitation.en.json      config.json 의 "art" 에 적은 곳으로 없는 그림만 만든다
"art" 의 kind:  comfy   base_url, workflow(API 형식으로 내보낸 JSON. 안에 %prompt% 를, 원하면 "%seed%" 를 적어 둔다)
                openai  base_url, model, key_env, body(더할 칸)
둘 다 style 에 모든 그림 앞에 붙일 글을 적을 수 있다.
"""
import base64, json, os, random, sys, time, urllib.parse, urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
FOLDER = HERE / 'portraits'
KINDS = {'.png': 'image/png', '.webp': 'image/webp', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg'}


def find(play, name):
    """그림의 주소 조각 '극본/파일'. 없으면 빈 글."""
    return next((f'{play}/{name}{x}' for x in KINDS if play and (FOLDER / play / (name + x)).is_file()), '')


def read(path):
    """'극본/파일' 의 (내용, 종류). portraits 밖이나 그림이 아닌 것은 None."""
    f = (FOLDER / path).resolve()
    return (f.read_bytes(), KINDS[f.suffix.lower()]) if f.parent.parent == FOLDER.resolve() and f.suffix.lower() in KINDS and f.is_file() else None


def call(url, body=None, head=None, wait=300):
    q = urllib.request.Request(url, None if body is None else json.dumps(body).encode(), {'Content-Type': 'application/json', **(head or {})})
    with urllib.request.urlopen(q, timeout=wait) as r:
        return r.read()


def comfy(c, prompt):
    base = c.get('base_url', 'http://127.0.0.1:8188').rstrip('/')
    flow = (HERE / c['workflow']).read_text(encoding='utf-8')
    if '%prompt%' not in flow:
        raise ValueError('workflow 에 %prompt% 가 없습니다 (no %prompt% in the workflow)')
    flow = flow.replace('%prompt%', json.dumps(prompt)[1:-1]).replace('"%seed%"', str(random.randrange(2 ** 32)))
    job, end = json.loads(call(base + '/prompt', {'prompt': json.loads(flow)}))['prompt_id'], time.time() + c.get('timeout', 600)
    while time.time() < end:
        done = json.loads(call(f'{base}/history/{job}')).get(job)
        if done:
            pics = [p for o in done.get('outputs', {}).values() for p in o.get('images', [])]
            if not pics:
                raise ValueError(f'그림이 나오지 않았습니다 (no image): {done.get("status")}')
            return call(f'{base}/view?' + urllib.parse.urlencode({k: pics[-1].get(k, '') for k in ('filename', 'subfolder', 'type')}))
        time.sleep(1)
    raise TimeoutError('시간이 지났습니다 (timed out)')


def openai(c, prompt):
    key = os.environ.get(c.get('key_env') or '', '')
    o = json.loads(call(c['base_url'].rstrip('/') + '/images/generations', {'model': c['model'], 'prompt': prompt, **(c.get('body') or {})}, {'Authorization': 'Bearer ' + key} if key else {}))['data'][0]
    return base64.b64decode(o['b64_json']) if o.get('b64_json') else call(o['url'])


def main(path):
    conf = json.loads((HERE / 'config.json').read_text(encoding='utf-8')).get('art') or sys.exit('config.json 에 "art" 가 없습니다 (config.json has no "art")')
    make, play, name = {'comfy': comfy, 'openai': openai}[conf['kind']], json.loads(path.read_text(encoding='utf-8')), path.stem
    (FOLDER / name).mkdir(parents=True, exist_ok=True)
    for c in play['characters']:
        if find(name, c['name']):
            continue
        data = make(conf, ', '.join(x for x in (conf.get('style'), c.get('look') or c['who']) if x))
        kind = '.jpg' if data[:2] == b'\xff\xd8' else '.webp' if data[8:12] == b'WEBP' else '.png'
        (FOLDER / name / (c['name'] + kind)).write_bytes(data)
        print(c['name'] + kind, flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main(Path(sys.argv[1]))
