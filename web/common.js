// 손님 화면과 주인 화면이 같이 쓰는 그리기
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`)

// 언어. 스크립트의 글은 L(한국어, 영어), HTML 의 글은 data-en, aria-label 은 data-en-label 에 영어를 적는다
let LANG = 'ko'
const L = (ko, en) => LANG === 'en' ? en : ko
const ROLE_EN = { 인랑: 'Werewolf', 점쟁이: 'Seer', 기사: 'Bodyguard', '마을 사람': 'Villager', 광인: 'Traitor' }
const roleName = (r) => L(r, ROLE_EN[r] ?? r)
function setLang(to) {
  if (to === LANG || !to) return false
  LANG = document.documentElement.lang = to
  for (const x of document.querySelectorAll('[data-en]')) {
    const text = [...x.childNodes].find(n => n.nodeType === 3 && n.data.trim())
    if (text) { x.dataset.ko ??= text.data; text.data = L(x.dataset.ko, x.dataset.en) }
  }
  for (const x of document.querySelectorAll('[data-en-label]')) {
    x.dataset.koLabel ??= x.getAttribute('aria-label')
    x.setAttribute('aria-label', L(x.dataset.koLabel, x.dataset.enLabel))
  }
  return true
}

let by = {}
const setPeople = (players) => { by = Object.fromEntries(players.map(p => [p.name, p])) }
const color = (n) => /^#[0-9a-f]{6}$/i.test(by[n]?.color) ? by[n].color : 'inherit'
const faceUrl = (n) => by[n]?.face ? 'portraits/' + by[n].face.split('/').map(encodeURIComponent).join('/') : ''
const face = (n) => faceUrl(n) ? `<img class="face" src="${esc(faceUrl(n))}" alt="">` : ''      // 그림이 없으면 자리도 없다
const nm = (n, t = 'b') => `<${t} style="color:${color(n)}">${esc(n)}</${t}>`
const tag = (n) => (by[n]?.role ? `<span class="tag"><i>${esc(roleName(by[n].role))}, </i>${esc(by[n].model)}</span>` : by[n]?.person ? `<span class="who">${L('사람', 'human')}</span>` : '')
const inner = (e) => e.thought ? `<p class="in">${esc(e.thought)}</p>` : ''
const roleClass = (r) => ({ 인랑: 'wolf', 광인: 'madman' })[r] ?? ''
const votes = (text) => {
  const got = {}, all = text.slice(text.indexOf(': ') + 2).split(', ')
  for (const x of all) { const [a, b] = x.split('→'); (got[b] ??= []).push(a) }
  return `<div class="votes">${Object.entries(got).sort((a, b) => b[1].length - a[1].length).map(([n, w]) =>
    `<div>${nm(n, 'span')}<i style="width:${w.length / all.length * 100}%"></i><span>${w.length}${L('표', w.length > 1 ? ' votes' : ' vote')}</span><small>${w.map(x => nm(x, 'span')).join(', ')}</small></div>`).join('')}</div>`
}
const draw = {
  phase: e => `<h2>${esc(e.text)}</h2>`,
  host: e => `<p class="host">${esc(e.text)}</p>`,
  intro: e => `<p class="host">${esc(e.text)}</p>`,
  truth: e => `<p class="clue"><b>${L('숨겨져 있던 진실', 'The hidden truth')}</b>${esc(e.text)}</p>`,
  clue: e => `<p class="clue"><b>${L(`${e.day}일째 단서`, `Clue of day ${e.day}`)}</b>${esc(e.text.slice(e.text.indexOf(': ') + 2))}</p>`,
  fact: e => `<p class="fact">${esc(e.text)}</p>`,
  votes: e => votes(e.text),
  speech: e => `<div class="talk${e.final ? ' final' : ''}">${face(e.who)}${nm(e.who)}${e.last ? `<span class="who">${L('유언', 'last words')}</span>` : ''}${tag(e.who)}<p>${esc(e.text)}</p>${inner(e)}</div>`,
  secret: e => `<div class="night">${nm(e.who)}<span class="who">${esc(L(`${e.role}의 밤`, `${roleName(e.role)}, at night`))}</span>${e.role === '인랑' ? `<span class="who">${L('노린 사람', 'target')}: ${nm(e.target, 'span')}</span>` : ''}<p style="margin:2px 0 0">${esc(e.text)}</p>${inner(e)}</div>`,
  vote_secret: e => {
    if (!e.thought) return ''
    const to = nm(e.target, 'span')
    return `<div class="talk ballot">${nm(e.who)}<span class="who">${by[e.target] ? L(`${to}에게 투표`, `voted for ${to}`) : esc(e.target)}</span>${inner(e)}</div>`
  },
  win: e => `<p class="win">${esc(e.text)}</p>`,
  error: e => `<p class="error">${esc(e.text)}</p>`,
  system: e => `<p class="error">${esc(e.text)}</p>`,
}
const html = (e) => draw[e.kind]?.(e) ?? ''
async function send(path, body = {}, head = {}) {
  let o
  try { o = await (await fetch(path, { method: 'POST', headers: { 'X-Curtain': '1', 'Content-Type': 'application/json', ...head }, body: JSON.stringify(body) })).json() }
  catch { throw Error(L('서버에 닿지 않습니다. 잠시 뒤 다시 해 주세요', 'Cannot reach the server. Try again in a moment')) }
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
