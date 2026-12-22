"""AI 모델 부르기. 모델 하나는 config.json 의 항목 하나다.
  kind = openai   OpenAI 와 같은 꼴의 API (OpenAI, OpenRouter, LM Studio, Ollama, vLLM …)
         claude   Claude Code CLI       codex   Codex CLI       agy   Antigravity CLI
         command  직접 만든 프로그램. 표준 입력으로 JSON 을 받고 표준 출력으로 글만 낸다
         mock     모델 없이 아무 말이나 하는 가짜 (시험용)
"""
import json, os, random, re, shutil, subprocess, tempfile, threading, time, urllib.error, urllib.request
from pathlib import Path

from lang import t

HERE = Path(__file__).resolve().parent
HIDE = {'creationflags': getattr(subprocess, 'CREATE_NO_WINDOW', 0)}
CLI = ('claude', 'codex', 'agy')
_gates, _lock = {}, threading.Lock()


class ModelError(RuntimeError):
    pass


def key_of(m):
    """키는 config.json 에 적지 않는다. key_env 에 적은 이름의 환경 변수에서 읽는다."""
    return os.environ.get(m.get('key_env') or '', '')


def ready(m):
    """부를 수 있으면 빈 글, 아니면 까닭."""
    kind = m.get('kind')
    if kind in CLI:
        return '' if shutil.which(kind) else t(f'{kind} 명령이 없습니다', f'command not found: {kind}')
    if kind == 'openai':
        if not m.get('base_url'):
            return t('base_url 이 없습니다', 'base_url is missing')
        return '' if not m.get('key_env') or key_of(m) else t(f'환경 변수 {m["key_env"]} 가 없습니다', f'environment variable {m["key_env"]} is not set')
    if kind == 'command':
        return '' if m.get('command') else t('command 가 없습니다', 'command is missing')
    return '' if kind == 'mock' else t(f'모르는 kind: {kind}', f'unknown kind: {kind}')


def empty():
    return t('빈 답', 'empty answer')


def used_tools(used):
    return t('도구를 써서 버림: ', 'dropped for using tools: ') + ', '.join(used)


def ask(m, system, user, max_tokens=None):
    """모델에게 한 번 묻는다. 같은 곳(gate)을 동시에 부르는 수는 parallel 로 정한다."""
    if ready(m):
        raise ModelError(ready(m))
    gate = m.get('gate') or m.get('base_url') or m['kind']
    with _lock:
        sem = _gates.setdefault(gate, threading.Semaphore(max(1, int(m.get('parallel') or 1))))
    call = {'openai': openai, 'claude': claude, 'codex': codex, 'agy': agy, 'command': command, 'mock': mock}[m['kind']]
    with sem:
        text = call(m, system, user, max_tokens)
    text = re.sub(r'(?s)<think>.*?</think>|<\|channel>.*?<channel\|>', '', text or '').strip()
    if not text:
        raise ModelError(empty())
    return text


def openai(m, system, user, max_tokens):
    body = {'model': m['model'], 'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': user}]}
    for k, v in (('max_tokens', max_tokens or m.get('max_tokens')), ('temperature', m.get('temperature')), ('reasoning_effort', m.get('effort'))):
        if v not in (None, ''):
            body[k] = v
    body.update(m.get('body') or {})      # 서버마다 다른 칸은 config.json 의 body 에 적는다
    head = {'Content-Type': 'application/json'}
    if key_of(m):
        head['Authorization'] = 'Bearer ' + key_of(m)
    why = ''
    for wait in (3, 10, 0):
        try:
            q = urllib.request.Request(m['base_url'].rstrip('/') + '/chat/completions', data=json.dumps(body).encode(), headers=head)
            with urllib.request.urlopen(q, timeout=m.get('timeout') or 170) as r:
                text = json.loads(r.read())['choices'][0]['message'].get('content') or ''
            if text.strip():
                return text
            why = empty() + t(' (max_tokens 가 모자랄 수 있습니다)', ' (max_tokens may be too small)')
        except urllib.error.HTTPError as e:
            why = f'{e.code} {e.read().decode("utf-8", "replace")[:160]}'
            if e.code not in (408, 409, 429) and e.code < 500:
                break
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            why = f'{type(e).__name__}: {e}'[:160]
        time.sleep(wait)
    raise ModelError(why)


# ---------- 구독 CLI ----------
# 도구를 모두 끄고 빈 폴더에서 부른다. 그래야 참가자가 게임 기록을 열어 보거나 컴퓨터를 건드릴 수 없다.
def run(m, args, text=''):
    exe = shutil.which(args[0])
    if os.name == 'nt' and exe and exe.lower().endswith(('.cmd', '.bat')) and any(c in a for a in args[1:] for c in '&|<>^%"\n'):
        raise ModelError(t(f'{args[0]} 이 .cmd 로 깔려 있어 긴 글을 안전하게 넘길 수 없습니다. exe 판을 까세요', f'{args[0]} is installed as a .cmd file, which cannot take long text safely. Install the exe version'))
    env = {k: v for k, v in os.environ.items() if not k.startswith(('CLAUDE', 'ANTHROPIC'))}
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as room:
            r = subprocess.run([exe, *args[1:]], input=text, cwd=room, env=env, capture_output=True, text=True,
                               encoding='utf-8', errors='replace', timeout=m.get('timeout') or 170, **HIDE)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise ModelError(type(e).__name__)
    out = []
    for line in r.stdout.splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            pass
    if not out:
        raise ModelError((r.stderr or r.stdout or empty()).strip()[-200:])
    return out


def claude(m, system, user, _):
    o = run(m, ['claude', '-p', '--model', m['model'], *(['--effort', m['effort']] if m.get('effort') else []), '--tools', '', '--strict-mcp-config',
                '--setting-sources', '', '--no-session-persistence', '--output-format', 'json', '--system-prompt', system], user)[-1]
    o = o if isinstance(o, dict) else o[-1]
    if o.get('is_error') or not o.get('result'):
        raise ModelError(str(o.get('result') or o.get('subtype'))[:200])
    return o['result']


def codex(m, system, user, _):
    out = run(m, ['codex', 'exec', '-m', m['model'], *(['-c', f'model_reasoning_effort={m["effort"]}'] if m.get('effort') else []), '-s', 'read-only',
                  '--ignore-user-config', '--ignore-rules', '--ephemeral', '--skip-git-repo-check', '--disable', 'shell_tool', '--disable', 'unified_exec', '--json', '-'],
              system + '\n\n' + user)
    items = [o['item'] for o in out if o.get('type') == 'item.completed']
    used = [i['type'] for i in items if i.get('type') not in ('agent_message', 'reasoning', 'error')]
    said = [i['text'] for i in items if i.get('type') == 'agent_message']
    if used or not said:
        raise ModelError(used_tools(used) if used else str(out[-1])[:200])
    return said[-1]


def agy(m, system, user, _):
    room = 30000 - len(system)      # 윈도우 명령 한 줄의 길이 한계. 넘치면 오래된 기록부터 줄인다
    user = user if len(user) < room else user[:600] + '\n(...)\n' + user[-(room - 700):]
    out = run(m, ['agy', '--print', system + ('\n도구는 쓰지 마라.\n\n' if re.search('[가-힣]', system) else '\nDo not use any tools.\n\n') + user, '--model', m['model'], *(['--effort', m['effort']] if m.get('effort') else []),
                  '--mode', 'plan', '--output-format', 'stream-json', '--disable-slash-commands'])
    used = {o['step_update'].get('step_type') for o in out if o.get('event') == 'step_update'} - {'agent_response', 'user_input', None}
    last = next((o['result'] for o in out if o.get('event') == 'result'), {})
    if used or last.get('status') != 'SUCCESS' or not last.get('response'):
        raise ModelError(used_tools(used) if used else str(last)[:200])
    return last['response']


def command(m, system, user, max_tokens):
    body = {**{k: m.get(k) for k in ('model', 'effort', 'temperature')}, 'max_tokens': max_tokens or m.get('max_tokens'), 'system': system, 'user': user}
    try:
        r = subprocess.run(m['command'], input=json.dumps(body, ensure_ascii=False), cwd=HERE, capture_output=True, text=True,
                           encoding='utf-8', errors='replace', timeout=m.get('timeout') or 400, **HIDE)
    except (subprocess.TimeoutExpired, OSError) as e:
        raise ModelError(type(e).__name__)
    if r.returncode or not r.stdout.strip():
        raise ModelError((r.stderr or empty()).strip()[-200:])
    return r.stdout


def mock(m, system, user, _):
    time.sleep(float(m.get('delay') or 0))
    ko = re.search('[가-힣]', system)
    if '"속마음"' not in system and '"thought"' not in system:
        return '밤이 깊고 저택은 고요합니다. (가짜 진행)' if ko else 'The night is deep and the mansion is silent. (mock host)'
    c = re.search(r'(?:고를 수 있는 사람|You may choose): (.+)', user)
    target = random.choice(c.group(1).split(', ')) if c else ''
    if not ko:
        said = random.choice(('That story does not add up.', 'Someone here knows what that clue means.', 'Answer the question before you accuse me.'))
        return json.dumps({'thought': 'Nobody will know this until the end. (mock)', 'say': said + ' (mock)', 'target': target})
    said = random.choice(('저쪽 말은 앞뒤가 맞지 않습니다.', '그 단서, 누군가는 알고 있겠지요.', '저를 의심하기 전에 답부터 해 주십시오.'))
    return json.dumps({'속마음': '이 속셈은 끝날 때까지 아무도 모른다. (가짜)', '말': said + ' (가짜)', '대상': target}, ensure_ascii=False)
