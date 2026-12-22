// 손님 화면과 주인 화면이 같이 쓰는 그리기
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)
let by = {}
const setPeople = (players) => { by = Object.fromEntries(players.map(p => [p.name, p])) }
const color = (n) => /^#[0-9a-f]{6}$/i.test(by[n]?.color) ? by[n].color : 'inherit'
const nm = (n, t = 'b') => `<${t} style="color:${color(n)}">${esc(n)}</${t}>`
const tag = (n) => (by[n]?.role ? `<span class="tag"><i>${esc(by[n].role)}, </i>${esc(by[n].model)}</span>` : by[n]?.person ? '<span class="who">사람</span>' : '')
const inner = (e) => e.thought ? `<p class="in">${esc(e.thought)}</p>` : ''
const roleClass = (r) => ({ 인랑: 'wolf', 광인: 'madman' })[r] ?? ''
const votes = (text) => {
  const got = {}, all = text.slice(text.indexOf(': ') + 2).split(', ')
  for (const x of all) { const [a, b] = x.split('→'); (got[b] ??= []).push(a) }
  return `<div class="votes">${Object.entries(got).sort((a, b) => b[1].length - a[1].length).map(([n, w]) =>
    `<div>${nm(n, 'span')}<i style="width:${w.length / all.length * 100}%"></i><span>${w.length}표</span><small>${w.map(x => nm(x, 'span')).join(', ')}</small></div>`).join('')}</div>`
}
const draw = {
  phase: e => `<h2>${esc(e.text)}</h2>`,
  host: e => `<p class="host">${esc(e.text)}</p>`,
  intro: e => `<p class="host">${esc(e.text)}</p>`,
  truth: e => `<p class="clue"><b>숨겨져 있던 진실</b>${esc(e.text)}</p>`,
  clue: e => `<p class="clue"><b>${e.day}일째 단서</b>${esc(e.text.slice(e.text.indexOf(': ') + 2))}</p>`,
  fact: e => `<p class="fact">${esc(e.text)}</p>`,
  votes: e => votes(e.text),
  speech: e => `<div class="talk${e.final ? ' final' : ''}">${nm(e.who)}${e.last ? '<span class="who">유언</span>' : ''}${tag(e.who)}<p>${esc(e.text)}</p>${inner(e)}</div>`,
  secret: e => `<div class="night">${nm(e.who)}<span class="who">${esc(e.role)}의 밤</span>${e.role === '인랑' ? `<span class="who">노린 사람: ${nm(e.target, 'span')}</span>` : ''}<p style="margin:2px 0 0">${esc(e.text)}</p>${inner(e)}</div>`,
  vote_secret: e => e.thought ? `<div class="talk ballot">${nm(e.who)}<span class="who">${nm(e.target, 'span')}에게 투표</span>${inner(e)}</div>` : '',
  win: e => `<p class="win">${esc(e.text)}</p>`,
  error: e => `<p class="error">${esc(e.text)}</p>`,
  system: e => `<p class="error">${esc(e.text)}</p>`,
}
const html = (e) => draw[e.kind]?.(e) ?? ''
async function send(path, body = {}, head = {}) {
  let o
  try { o = await (await fetch(path, { method: 'POST', headers: { 'X-Curtain': '1', 'Content-Type': 'application/json', ...head }, body: JSON.stringify(body) })).json() }
  catch { throw Error('서버에 닿지 않습니다. 잠시 뒤 다시 해 주세요') }
  if (o.error) throw Error(o.error)
  return o
}
// 켜고 꺼도 읽던 자리가 밀리지 않게 화면 위쪽에 걸린 줄을 붙잡아 둔다
function toggle(button, name, where) {
  button.onclick = () => {
    const mark = [...where.children].find(x => x.offsetHeight && x.getBoundingClientRect().bottom > 80), y = mark?.getBoundingClientRect().top
    button.setAttribute('aria-pressed', document.body.classList.toggle(name))
    if (mark?.offsetHeight && scrollY > 200) scrollBy(0, mark.getBoundingClientRect().top - y)
  }
}
