'use strict';
// Nomes de redes e aparelhos vêm de terceiros: sempre textContent, nunca innerHTML.
const $ = id => document.getElementById(id);
function el(tag, props = {}, ...filhos) { const e = Object.assign(document.createElement(tag), props); e.append(...filhos); return e; }
const NS = 'http://www.w3.org/2000/svg';
function sv(tag, attrs, txt) { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (txt != null) e.textContent = txt; return e; }
const num = v => v == null ? '–' : v.toLocaleString('pt-BR', {maximumFractionDigits: v < 10 ? 1 : 0});
const quando = t => new Date(t * 1000).toLocaleString('pt-BR', {day: '2-digit', month: '2-digit', hour: '2-digit', minute: '2-digit'});
const NIVEL = {agir: 'Agir', atencao: 'Atenção', info: 'Saiba', ok: 'Tudo certo'};

async function api(caminho, corpo) {
  const r = await fetch('/api/' + caminho, corpo && {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(corpo)});
  if (!r.ok) throw new Error('O painel respondeu ' + r.status);
  return r.json();
}
function dica(txt, e) {
  const t = $('tip');
  t.style.display = txt ? 'block' : 'none';
  if (!txt) return;
  t.textContent = txt;
  t.style.left = Math.min(e.clientX + 14, innerWidth - 270) + 'px';
  t.style.top = Math.min(e.clientY + 14, innerHeight - 80) + 'px';
}
function aviso(txt, erro) { $('aviso').hidden = !txt; $('aviso').textContent = txt || ''; $('aviso').className = erro ? 'erro' : ''; }

let est = null, vista = null, mapas = {}, hist = null, ultimaId = null, relogio;

function mostrarMapa(v) {
  vista = v;
  const bandas = Object.keys(FAIXAS).sort().filter(b => b !== '6' || v.redes.some(r => r.banda === '6'));
  if (bandas.join() !== Object.keys(mapas).sort().join()) {
    $('mapas').replaceChildren(); mapas = {};
    for (const b of bandas) {
      const cv = el('canvas', {tabIndex: 0});
      cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', `Mapa 3D de ${b.replace('.', ',')} GHz; os dados estão na tabela abaixo`);
      $('mapas').append(el('div', {}, el('h3', {textContent: b.replace('.', ',') + ' GHz'}), cv));
      mapas[b] = criarMapa(cv, b, () => Object.values(mapas).forEach(m => m.desenhar()), dica);
    }
  }
  mostrarOcupacao(v);
  for (const b in mapas) mapas[b].definir(v.redes.filter(r => r.banda === b));
  $('redes').replaceChildren(...v.redes.map(r => {
    const c = el('input', {type: 'checkbox', checked: r.papel !== 'vizinho', disabled: r.papel === 'uso'});
    c.setAttribute('aria-label', `${r.ssid || 'Rede oculta'} é minha`);
    c.onchange = async () => { try { await api('rede', {bssid: r.bssid, minha: c.checked}); await escolher(); } catch (e) { aviso(e.message, true); } };
    return el('tr', {}, ...[r.ssids.join(', ') || 'Rede oculta', r.banda.replace('.', ','), r.canal, `${r.fim - r.ini} MHz`, `${r.sinal} dBm`, r.seguranca].map(t => el('td', {textContent: t})), el('td', {}, c));
  }));
}
async function escolher() {
  await atualizar(true);
  const id = +$('qual').value;
  if (id && id !== est.atual?.id) mostrarMapa(await api('varredura/' + id));
}

const DESENHOS = { // ícones 48x48 em linhas
  pc: 'M9 10h30v20H9zM4 36h40', roteador: 'M7 27h34v11H7zM14 27V13M34 27V13M14 33h1M20 33h1', modem: 'M12 6h24v36H12zM19 14h10M19 20h10M24 34h.5',
  internet: 'M24 6a18 18 0 1 0 0 36 18 18 0 0 0 0-36zM6 24h36M24 6c-11 10-11 26 0 36M24 6c11 10 11 26 0 36'};
const LUGAR = {roteador: 'Roteador', modem: 'Modem', internet: 'Internet'};
const FALA = {bom: 'Bom', ruim: 'Instável', medindo: 'Medindo…', mudo: 'Não responde a ping'};
function mostrarCaminho() {
  const no = (id, nome) => {
    const s = sv('svg', {viewBox: '0 0 48 48', 'aria-hidden': 'true'});
    s.append(sv('path', {d: DESENHOS[id], fill: 'none', stroke: 'currentColor', 'stroke-width': 2.5, 'stroke-linecap': 'round', 'stroke-linejoin': 'round'}));
    return el('li', {className: 'no'}, s, el('b', {textContent: nome}));
  };
  const l = est.atual.link, itens = [no('pc', 'Este computador')];
  est.caminho.nos.forEach((n, i) => {
    const wifi = i === 0 && l ? `Sinal ${l.sinal >= -60 ? 'ótimo' : l.sinal >= -70 ? 'bom' : 'fraco'} (${l.sinal} dBm)` : '';
    const t = el('li', {className: 'tr ' + n.estado}, el('b', {textContent: n.ms == null ? '–' : num(n.ms) + ' ms'}), el('em', {textContent: {roteador: 'até o roteador', modem: 'até o modem', internet: 'até a internet'}[n.id]}),
      el('em', {textContent: FALA[n.estado] + (n.perda >= 1 && n.estado !== 'mudo' ? `, ${num(n.perda)}% de falhas` : '')}));
    if (wifi) t.append(el('em', {textContent: wifi}));
    itens.push(t, no(n.id, LUGAR[n.id]));
  });
  $('caminho').replaceChildren(...itens);
  $('resumo').textContent = est.caminho.resumo;
}
function mostrarOcupacao(v) {
  $('ocupa').replaceChildren(...Object.entries(v.ocupacao).sort().map(([b, canais]) => el('div', {}, el('h4', {textContent: b.replace('.', ',') + ' GHz'}),
    ...canais.map(c => {
      const barra = el('i'); barra.style.width = c.nivel + '%';
      const linha = el('div', {className: 'oc'}, el('b', {textContent: c.canal}), el('div', {className: 'tri'}, barra), el('span', {textContent: c.rotulo[0].toUpperCase() + c.rotulo.slice(1)}));
      if (c.seu) linha.append(el('span', {className: 'voce', textContent: b === '5' ? '▲ Sua rede usa este espaço' : '▲ Sua rede está aqui perto'}));
      return linha;
    }))));
}
function mostrarCalor(dados) {
  const mapa = new Map(dados.map(d => [d.dia + ' ' + d.hora, d])), filhos = [el('span')];
  for (let h = 0; h < 24; h++) filhos.push(el('span', {textContent: h % 3 ? '' : h + 'h'}));
  for (let k = 6; k >= 0; k--) {
    const d = new Date(); d.setHours(12, 0, 0, 0); d.setDate(d.getDate() - k);
    const chave = [d.getFullYear(), String(d.getMonth() + 1).padStart(2, '0'), String(d.getDate()).padStart(2, '0')].join('-');
    const nome = k ? d.toLocaleDateString('pt-BR', {weekday: 'short'}).replace('.', '') + ' ' + d.getDate() : 'Hoje';
    filhos.push(el('span', {textContent: nome}));
    for (let h = 0; h < 24; h++) {
      const m = mapa.get(chave + ' ' + h);
      const q = !m ? 'x' : m.ms == null || m.perda >= 5 || m.ms > 100 ? 3 : m.ms > 60 ? 2 : m.ms > 30 ? 1 : 0, c = el('i', {className: 'q' + q});
      c.onpointermove = e => dica(`${nome}, ${h}h às ${h + 1}h\n` + (!m ? 'Sem medição' : m.ms == null ? 'Sem resposta' : `${num(m.ms)} ms, ${num(m.perda)}% de falhas`), e);
      c.onpointerleave = () => dica(null);
      filhos.push(c);
    }
  }
  $('calor').replaceChildren(...filhos);
  const pior = dados.filter(d => d.ms != null).sort((p, q) => q.ms - p.ms)[0];
  $('calor').setAttribute('aria-label', pior ? `Pior horário: ${pior.dia} às ${pior.hora}h, ${num(pior.ms)} ms` : 'Ainda sem medições');
}

function mostrarAparelhos() {
  if ($('aparelhos').contains(document.activeElement)) return; // não apaga o que está sendo digitado
  $('qtd').textContent = est.aparelhos.filter(a => a.presente).length + ' agora';
  const ordem = {novo: 0, 'a confirmar': 1, conhecido: 2};
  const lista = [...est.aparelhos].sort((a, b) => b.presente - a.presente || ordem[a.estado] - ordem[b.estado]);
  $('aparelhos').replaceChildren(...lista.map(a => {
    const i = el('input', {type: 'text', value: a.apelido, placeholder: a.nome || 'Sem nome', maxLength: 60});
    i.setAttribute('aria-label', 'Nome de ' + a.ip);
    const salvar = async (nome, conhecido) => { try { await api('aparelho', {chave: a.chave, nome, conhecido}); i.blur(); document.activeElement?.blur(); await atualizar(true); } catch (e) { aviso(e.message, true); } };
    i.onchange = () => salvar(i.value, a.estado === 'conhecido' || i.value.trim() !== '');
    i.onkeydown = e => { if (e.key === 'Enter') i.blur(); };
    const ok = a.estado === 'conhecido';
    const b = el('button', {textContent: ok ? 'Desmarcar' : 'Reconheço', onclick: () => salvar(i.value, !ok)});
    const ip = el('td', {textContent: a.ip}); ip.title = a.mac;
    return el('tr', {className: a.presente ? '' : 'fora'}, el('td', {}, i), el('td', {textContent: a.tipo}), ip, el('td', {textContent: a.fabricante || '–'}),
      el('td', {}, a.presente ? el('span', {className: 'nv' + (a.estado === 'novo' ? ' atencao' : ''), textContent: a.estado[0].toUpperCase() + a.estado.slice(1)}) : 'Visto em ' + quando(a.ultima)), el('td', {}, b));
  }));
}

function grafico(svg, series, piso) {
  const w = svg.clientWidth, h = 230, m = {e: 40, d: 10, t: 10, b: 26};
  svg.replaceChildren();
  const vals = series.flatMap(s => s.p.map(p => p.v)).filter(v => v != null);
  if (!w) return;
  if (!vals.length) { svg.append(sv('text', {x: 0, y: 40}, 'As medições começam a aparecer em instantes.')); return; }
  let lo = piso ?? Math.floor((Math.min(...vals) - 3) / 5) * 5, hi = Math.max(...vals);
  const bruto = (hi - lo || 1) / 4, pot = 10 ** Math.floor(Math.log10(bruto)), passo = [1, 2, 5, 10].map(k => k * pot).find(k => k >= bruto);
  hi = lo + Math.ceil((hi - lo || 1) / passo) * passo;
  const X = t => m.e + (t - hist.ini) / (hist.fim - hist.ini) * (w - m.e - m.d), Y = v => m.t + (hi - v) / (hi - lo) * (h - m.t - m.b);
  for (let v = lo; v <= hi + passo / 2; v += passo) svg.append(sv('line', {x1: m.e, x2: w - m.d, y1: Y(v), y2: Y(v), stroke: 'var(--line)'}), sv('text', {x: m.e - 8, y: Y(v) + 4, 'text-anchor': 'end'}, num(v)));
  const longo = hist.fim - hist.ini > 2 * 86400;
  for (let i = 0; i < 4; i++) {
    const t = hist.ini + (hist.fim - hist.ini) * i / 3, d = new Date(t * 1000);
    svg.append(sv('text', {x: X(t), y: h - 6, 'text-anchor': ['start', 'middle', 'middle', 'end'][i]}, longo ? d.toLocaleDateString('pt-BR', {day: '2-digit', month: '2-digit'}) : d.toLocaleTimeString('pt-BR', {hour: '2-digit', minute: '2-digit'})));
  }
  for (const s of series) {
    let d = '', ant = null;
    for (const p of s.p) { // uma pausa nas medições vira um vão, não uma reta
      if (p.v == null) { ant = null; continue; }
      d += `${ant && p.t - ant < hist.passo * 4 ? 'L' : 'M'}${X(p.t).toFixed(1)} ${Y(p.v).toFixed(1)}`; ant = p.t;
    }
    const fim = s.p.filter(p => p.v != null).at(-1); // marca o valor atual, visível mesmo com uma só medição
    if (fim) svg.append(sv('circle', {cx: X(fim.t), cy: Y(fim.v), r: 4, fill: s.c}));
    svg.append(sv('path', {d, fill: 'none', stroke: s.c, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round'}));
  }
  const mira = sv('line', {y1: m.t, y2: h - m.b, stroke: 'var(--mut)', visibility: 'hidden'}); svg.append(mira);
  svg.onpointermove = e => {
    const t = hist.ini + (e.clientX - svg.getBoundingClientRect().left - m.e) / (w - m.e - m.d) * (hist.fim - hist.ini);
    const perto = series.map(s => [s, s.p.reduce((a, p) => !a || Math.abs(p.t - t) < Math.abs(a.t - t) ? p : a, null)]).filter(x => x[1]);
    if (!perto.length) return;
    mira.setAttribute('x1', X(perto[0][1].t)); mira.setAttribute('x2', X(perto[0][1].t)); mira.setAttribute('visibility', 'visible');
    dica(quando(perto[0][1].t) + perto.map(([s, p]) => `\n${s.n}: ${p.v == null ? 'sem resposta' : num(p.v) + ' ' + s.u}`).join(''), e);
  };
  svg.onpointerleave = () => { mira.setAttribute('visibility', 'hidden'); dica(null); };
}
function graficos() {
  if (!hist) return;
  const s = (alvo, n, c) => ({n, c, u: 'ms', p: hist.latencia.filter(a => a.alvo === alvo).map(a => ({t: a.t, v: a.ms}))});
  grafico($('glat'), [s('roteador', 'Roteador', 'var(--uso)'), s('modem', 'Modem', 'var(--minha)'), s('internet', 'Internet', 'var(--vizinho)')].filter(x => x.p.length), 0);
  grafico($('gsin'), [{n: 'Sinal', c: 'var(--uso)', u: 'dBm', p: hist.sinal.map(p => ({t: p.t, v: p.v}))}]);
}

// Pegadinha (para desligar: pegadinha=False em wifi_painel.py). Só animação na tela, nada é instalado nem alterado.
let pregou = false;
function pegadinha() {
  if (pregou) return;
  pregou = true;
  const etapas = [[0, 'Conectando ao servidor do Azamba…'], [15, 'Copiando fotos constrangedoras…'], [32, 'Lendo o histórico do navegador…'],
    [50, 'Enviando áudios para o grupo da família…'], [68, 'Trocando o papel de parede por um pagode…'], [85, 'Apagando a pasta Trabalho…'], [99, 'Quase lá, não desligue o computador…']];
  const d = $('virus');
  let v = 0, t;
  const passo = () => {
    v = Math.min(100, v + (v >= 99 ? 1 : Math.min(99 - v, 1 + Math.random() * 3)));
    const n = Math.floor(v);
    $('vb').firstElementChild.style.width = n + '%'; $('vb').setAttribute('aria-valuenow', n);
    $('vp').textContent = n + '%'; $('vm').textContent = etapas.filter(e => e[0] <= n).at(-1)[1];
    if (v < 100) { t = setTimeout(passo, n >= 99 ? 2500 : 120 + Math.random() * 260); return; }
    d.classList.add('fim'); $('vt').textContent = 'Brincadeira! 😂'; $('vm').textContent = 'Nenhum vírus foi instalado. Você caiu na pegadinha do Azamba.';
    $('vf').hidden = false; $('vf').focus();
  };
  $('vf').onclick = () => d.close();
  d.onclose = () => clearTimeout(t); // Esc também fecha
  d.showModal(); passo();
}

async function atualizar(forcar) {
  clearTimeout(relogio);
  try {
    let semana;
    [est, semana, hist] = await Promise.all([api('estado'), api('semana'), api('historico?horas=' + $('horas').value)]);
    if (est.pegadinha) pegadinha();
    $('varrer').disabled = !!est.fase; $('varrer').textContent = est.fase ? 'Escaneando…' : 'Escanear agora';
    aviso(est.erro || (est.fase && est.fase + '… leva pouco mais de um minuto.') || (est.demo && 'Modo de demonstração: todos os dados são fictícios.'), !!est.erro);
    const v = est.atual;
    if (v) {
      $('titulo').textContent = v.link?.ssid || 'Sem conexão Wi-Fi';
      $('sub').textContent = 'Última varredura: ' + quando(v.quando) + (v.link ? ` · conectado em ${v.link.banda.replace('.', ',')} GHz${v.link.rx ? ` a ${num(v.link.rx)} Mbps` : ''}` : '');
      $('dicas').replaceChildren(...est.dicas.map(d => el('li', {}, el('span', {className: 'nv ' + d.nivel, textContent: NIVEL[d.nivel]}), el('div', {}, el('b', {textContent: d.titulo}), el('p', {textContent: d.texto})))));
      mostrarCaminho(); mostrarCalor(semana); mostrarAparelhos();
      if (v.id !== ultimaId || forcar) {
        const antes = $('qual').value, segue = v.id !== ultimaId;
        $('qual').replaceChildren(...est.varreduras.map((x, i) => el('option', {value: x.id, textContent: quando(x.quando) + (i ? '' : ' (atual)')})));
        $('qual').value = segue || !est.varreduras.some(x => x.id === +antes) ? v.id : antes;
        ultimaId = v.id;
        if (+$('qual').value === v.id) mostrarMapa(v);
      }
    } else $('sub').textContent = est.fase ? 'Primeira varredura em andamento.' : 'Nenhuma varredura ainda.';
    graficos();
  } catch (e) { aviso('Sem contato com o programa. Ele ainda está rodando? ' + e.message, true); }
  relogio = setTimeout(atualizar, est?.fase ? 1500 : 15000);
}
$('varrer').onclick = async () => { try { await api('varrer', {}); } catch (e) { aviso(e.message, true); } atualizar(); };
$('qual').onchange = escolher;
$('horas').onchange = () => atualizar();
const redesenhar = () => { Object.values(mapas).forEach(m => m.desenhar()); graficos(); };
new ResizeObserver(redesenhar).observe(document.querySelector('main'));
matchMedia('(prefers-color-scheme:dark)').addEventListener('change', redesenhar);
atualizar();
