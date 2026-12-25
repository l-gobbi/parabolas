const STORAGE_PROGRESS_KEY = 'parabolas-progresso-v1';
const STORAGE_THEME_KEY = 'parabolas-color-scheme';

const STAGES = [
  { id: 'nao-estudada', label: 'Não estudada', badgeClass: 'badge-neutral' },
  { id: 'conhecendo', label: 'Conhecendo', badgeClass: 'badge-stage-conhecendo' },
  { id: 'praticando', label: 'Praticando', badgeClass: 'badge-stage-praticando' },
  { id: 'pronta', label: 'Pronta para edificar', badgeClass: 'badge-stage-pronta' },
];

const STAGE_IDS = new Set(STAGES.map((s) => s.id));

const QUICK_PAINS = [
  { label: 'desânimo', query: 'desanimo' },
  { label: 'perdão', query: 'perdao' },
  { label: 'ansiedade', query: 'ansiedade' },
  { label: 'orgulho', query: 'orgulho' },
  { label: 'oração', query: 'oracao' },
  { label: 'fruto', query: 'fruto' },
  { label: 'dinheiro', query: 'dinheiro' },
  { label: 'culpa', query: 'culpa' },
];

const state = {
  data: null,
  parabolaById: new Map(),
  allSituacoes: [],
  progress: loadProgress(),
  conversa: {
    busca: '',
    areaSlug: 'todas',
    forma: 'todas',
    dorAtiva: '',
  },
  estudo: {
    estagioFiltro: 'todos',
  },
  treino: {
    areaSlug: 'todas',
    forma: 'todas',
    priorizarNaoProntas: false,
    fila: [],
    indice: 0,
    etapa: 0,
  },
};

function normalize(text) {
  return String(text ?? '')
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

function el(tag, attrs = {}, children = []) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (value === null || value === undefined || value === false) continue;
    if (key === 'className') {
      node.className = value;
    } else if (key === 'textContent') {
      node.textContent = value;
    } else if (key.startsWith('on') && typeof value === 'function') {
      node.addEventListener(key.slice(2).toLowerCase(), value);
    } else if (value === true) {
      node.setAttribute(key, '');
    } else {
      node.setAttribute(key, String(value));
    }
  }
  const items = Array.isArray(children) ? children : [children];
  for (const child of items) {
    if (child === null || child === undefined || child === false) continue;
    if (typeof child === 'string' || typeof child === 'number') {
      node.appendChild(document.createTextNode(String(child)));
    } else {
      node.appendChild(child);
    }
  }
  return node;
}

function loadProgress() {
  try {
    const raw = localStorage.getItem(STORAGE_PROGRESS_KEY);
    if (!raw) return { estagios: {}, notas: {} };
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object') return { estagios: {}, notas: {} };
    return {
      estagios: parsed.estagios && typeof parsed.estagios === 'object' ? parsed.estagios : {},
      notas: parsed.notas && typeof parsed.notas === 'object' ? parsed.notas : {},
    };
  } catch {
    return { estagios: {}, notas: {} };
  }
}

function saveProgress() {
  try {
    localStorage.setItem(STORAGE_PROGRESS_KEY, JSON.stringify(state.progress));
  } catch {
    // Ignora bloqueio de armazenamento
  }
}

function getStage(parabolaId) {
  const saved = state.progress.estagios[parabolaId];
  return STAGE_IDS.has(saved) ? saved : 'nao-estudada';
}

function getStageMeta(stageId) {
  return STAGES.find((s) => s.id === stageId) ?? STAGES[0];
}

function formaLabel(forma) {
  return forma === 'figura' ? 'Figura (João)' : 'Narrativa (Sinóticos)';
}

function formaBadge(forma) {
  return el('span', {
    className: forma === 'figura' ? 'badge badge-figura' : 'badge badge-neutral',
    textContent: formaLabel(forma),
  });
}

function renderRelatedRow(relatedIds) {
  if (!Array.isArray(relatedIds) || relatedIds.length === 0) return null;
  const links = relatedIds
    .map((id) => state.parabolaById.get(id))
    .filter(Boolean)
    .map((p) =>
      el('a', {
        href: `#estudo/${encodeURIComponent(p.id)}`,
        className: 'related-link',
        textContent: `${p.titulo} (${p.capitulo})`,
      })
    );
  if (links.length === 0) return null;
  return el('div', { className: 'related-row' }, [
    el('span', { textContent: 'Também ilumina este tema:' }),
    ...links,
  ]);
}

function renderVersiculos(versiculos) {
  return versiculos.map((v) =>
    el('blockquote', { className: 'verse-item' }, [
      `“${v.texto}”`,
      el('span', { className: 'verse-ref', textContent: v.referencia }),
    ])
  );
}

/* Theme Toggle */
function getCurrentRenderedScheme() {
  const meta = document.querySelector('meta[name="color-scheme"]');
  return meta && meta.content === 'dark' ? 'dark' : 'light';
}

function applyScheme(scheme) {
  const meta = document.querySelector('meta[name="color-scheme"]');
  if (meta) meta.content = scheme;
  document.documentElement.dataset.theme = scheme;
  const btn = document.getElementById('theme-toggle');
  if (btn) {
    const isDark = scheme === 'dark';
    btn.setAttribute('aria-pressed', String(isDark));
    btn.setAttribute(
      'aria-label',
      isDark ? 'Alternar para modo claro' : 'Alternar para modo escuro'
    );
  }
}

function initThemeToggle() {
  applyScheme(getCurrentRenderedScheme());
  const btn = document.getElementById('theme-toggle');
  if (!btn) return;
  btn.addEventListener('click', () => {
    const next = getCurrentRenderedScheme() === 'dark' ? 'light' : 'dark';
    applyScheme(next);
    try {
      localStorage.setItem(STORAGE_THEME_KEY, next);
    } catch {
      // Ignora erro de persistência
    }
  });
}

/* Data Loading */
async function loadData() {
  if (window.PARABOLAS_DATA && Array.isArray(window.PARABOLAS_DATA.parabolas)) {
    return window.PARABOLAS_DATA;
  }
  const resp = await fetch('./data/parabolas.json');
  if (!resp.ok) throw new Error(`Falha ao carregar dados (${resp.status})`);
  return resp.json();
}

/* View: Para uma Conversa */
function initConversaControls() {
  const input = document.getElementById('busca-conversa');
  input.addEventListener('input', (e) => {
    state.conversa.busca = e.target.value;
    state.conversa.dorAtiva = '';
    renderConversa();
  });

  const doresWrap = document.getElementById('chips-dores');
  for (const dor of QUICK_PAINS) {
    doresWrap.appendChild(
      el('button', {
        type: 'button',
        className: 'chip',
        'data-dor': dor.query,
        textContent: dor.label,
        onClick: () => {
          if (state.conversa.dorAtiva === dor.query) {
            state.conversa.dorAtiva = '';
            state.conversa.busca = '';
            input.value = '';
          } else {
            state.conversa.dorAtiva = dor.query;
            state.conversa.busca = dor.label;
            input.value = dor.label;
          }
          renderConversa();
        },
      })
    );
  }

  const areasWrap = document.getElementById('chips-areas-conversa');
  areasWrap.appendChild(
    el('button', {
      type: 'button',
      className: 'chip is-active',
      'data-area-conversa': 'todas',
      textContent: 'Todas as áreas',
      onClick: () => {
        state.conversa.areaSlug = 'todas';
        renderConversa();
      },
    })
  );
  for (const area of state.data.areasDaVida) {
    areasWrap.appendChild(
      el('button', {
        type: 'button',
        className: 'chip',
        'data-area-conversa': area.slug,
        textContent: area.nome,
        onClick: () => {
          state.conversa.areaSlug =
            state.conversa.areaSlug === area.slug ? 'todas' : area.slug;
          renderConversa();
        },
      })
    );
  }

  for (const btn of document.querySelectorAll('[data-forma-conversa]')) {
    btn.addEventListener('click', () => {
      state.conversa.forma = btn.dataset.formaConversa;
      renderConversa();
    });
  }

  document.getElementById('limpar-filtros-conversa').addEventListener('click', () => {
    state.conversa.busca = '';
    state.conversa.areaSlug = 'todas';
    state.conversa.forma = 'todas';
    state.conversa.dorAtiva = '';
    input.value = '';
    renderConversa();
  });
}

function renderConversa() {
  const { busca, areaSlug, forma, dorAtiva } = state.conversa;
  const queryNorm = normalize(busca.trim());

  for (const chip of document.querySelectorAll('[data-dor]')) {
    chip.classList.toggle('is-active', chip.dataset.dor === dorAtiva);
  }
  for (const chip of document.querySelectorAll('[data-area-conversa]')) {
    chip.classList.toggle('is-active', chip.dataset.areaConversa === areaSlug);
  }
  for (const btn of document.querySelectorAll('[data-forma-conversa]')) {
    btn.classList.toggle('is-active', btn.dataset.formaConversa === forma);
  }

  const hasFilter = Boolean(queryNorm) || areaSlug !== 'todas' || forma !== 'todas';
  document.getElementById('limpar-filtros-conversa').hidden = !hasFilter;

  const filtered = state.allSituacoes.filter((item) => {
    if (areaSlug !== 'todas' && item.sit.areaSlug !== areaSlug) return false;
    if (forma !== 'todas' && item.parabola.forma !== forma) return false;
    if (!queryNorm) return true;
    const haystack = normalize(
      [
        item.sit.falaDoIrmao,
        item.sit.areaDaVida,
        item.sit.porqueIlumina,
        item.sit.ganchoComGraca,
        item.sit.dores.join(' '),
        item.parabola.titulo,
        item.parabola.capitulo,
        item.parabola.ancora.resposta,
        item.parabola.cuidadoPastoral,
      ].join(' ')
    );
    return queryNorm.split(/\s+/).every((term) => haystack.includes(term));
  });

  const countEl = document.getElementById('contagem-conversa');
  countEl.textContent =
    filtered.length === 1
      ? '1 situação encontrada'
      : `${filtered.length} situações encontradas`;

  const list = document.getElementById('lista-conversa');
  list.textContent = '';

  if (filtered.length === 0) {
    list.appendChild(
      el('div', { className: 'empty-state' }, [
        el('p', {
          textContent:
            'Nenhuma situação encontrada com esses filtros. Tente outra palavra ou limpe a busca.',
        }),
      ])
    );
    return;
  }

  for (const { sit, parabola } of filtered) {
    const card = el('article', { className: 'card' }, [
      el('div', { className: 'badges' }, [
        el('span', { className: 'badge', textContent: sit.areaDaVida }),
        formaBadge(parabola.forma),
      ]),
      el('blockquote', {
        className: 'quote-block',
        textContent: `“${sit.falaDoIrmao}”`,
      }),
      el('div', { className: 'card-title-row' }, [
        el('h2', { className: 'card-title', textContent: parabola.titulo }),
        el('span', {
          className: 'card-ref',
          textContent: `${parabola.capitulo} · ${parabola.referenciaCompleta}`,
        }),
      ]),
      el('div', { className: 'info-block' }, [
        el('span', { className: 'info-label', textContent: 'Âncora' }),
        el('p', { className: 'info-text', textContent: parabola.ancora.resposta }),
      ]),
      el('div', { className: 'info-block' }, [
        el('span', { className: 'info-label', textContent: 'Gancho com Graça' }),
        el('p', { className: 'info-text', textContent: sit.ganchoComGraca }),
      ]),
      el('div', { className: 'cuidado-box' }, [
        el('strong', { textContent: 'Cuidado Pastoral' }),
        sit.cuidadoPastoral ?? parabola.cuidadoPastoral,
      ]),
      renderRelatedRow(sit.parabolasRelacionadas),
      el('div', { className: 'card-footer-actions' }, [
        el('a', {
          href: `#estudo/${encodeURIComponent(parabola.id)}`,
          className: 'link-btn',
          textContent: 'Abrir estudo completo →',
        }),
      ]),
    ]);
    list.appendChild(card);
  }
}

/* View: Estudo da Trilha */
function initEstudoControls() {
  const chips = document.getElementById('chips-estagio');
  chips.appendChild(
    el('button', {
      type: 'button',
      className: 'chip is-active',
      'data-estagio-filtro': 'todos',
      textContent: 'Todos',
      onClick: () => {
        state.estudo.estagioFiltro = 'todos';
        renderEstudoLista();
      },
    })
  );
  for (const stage of STAGES) {
    chips.appendChild(
      el('button', {
        type: 'button',
        className: 'chip',
        'data-estagio-filtro': stage.id,
        textContent: stage.label,
        onClick: () => {
          state.estudo.estagioFiltro =
            state.estudo.estagioFiltro === stage.id ? 'todos' : stage.id;
          renderEstudoLista();
        },
      })
    );
  }
}

function renderEstudoLista() {
  document.getElementById('estudo-lista-container').hidden = false;
  document.getElementById('estudo-detalhe-container').hidden = true;

  const counts = Object.fromEntries(STAGES.map((s) => [s.id, 0]));
  for (const p of state.data.parabolas) {
    counts[getStage(p.id)] += 1;
  }

  const summary = document.getElementById('resumo-progresso');
  summary.textContent = '';
  for (const stage of STAGES) {
    summary.appendChild(
      el('div', { className: 'stat-card' }, [
        el('span', { className: 'stat-num', textContent: String(counts[stage.id]) }),
        el('span', { className: 'stat-label', textContent: stage.label }),
      ])
    );
  }

  for (const chip of document.querySelectorAll('[data-estagio-filtro]')) {
    chip.classList.toggle(
      'is-active',
      chip.dataset.estagioFiltro === state.estudo.estagioFiltro
    );
  }

  const grid = document.getElementById('lista-trilha');
  grid.textContent = '';

  const filtered = state.data.parabolas.filter((p) => {
    if (state.estudo.estagioFiltro === 'todos') return true;
    return getStage(p.id) === state.estudo.estagioFiltro;
  });

  if (filtered.length === 0) {
    grid.appendChild(
      el('div', { className: 'empty-state' }, [
        el('p', { textContent: 'Nenhuma parábola neste estágio ainda.' }),
      ])
    );
    return;
  }

  for (const p of filtered) {
    const stageMeta = getStageMeta(getStage(p.id));
    grid.appendChild(
      el('a', { href: `#estudo/${encodeURIComponent(p.id)}`, className: 'trilha-card' }, [
        el('div', { className: 'trilha-card-top' }, [
          el('span', {
            className: 'trilha-order',
            textContent: `#${String(p.ordem).padStart(2, '0')} · ${p.capitulo}`,
          }),
          el('span', {
            className: `badge ${stageMeta.badgeClass}`,
            textContent: stageMeta.label,
          }),
        ]),
        el('h2', { className: 'trilha-card-title', textContent: p.titulo }),
        el('div', { className: 'badges' }, [formaBadge(p.forma)]),
        el('p', { className: 'trilha-card-ancora', textContent: p.ancora.resposta }),
      ])
    );
  }
}

function renderEstudoDetalhe(parabolaId) {
  const p = state.parabolaById.get(parabolaId);
  if (!p) {
    window.location.hash = '#estudo';
    return;
  }

  document.getElementById('estudo-lista-container').hidden = true;
  const container = document.getElementById('estudo-detalhe-container');
  container.hidden = false;
  container.textContent = '';

  const currentStage = getStage(p.id);
  const saveHint = el('p', {
    className: 'save-hint',
    textContent: 'Salvo automaticamente neste navegador.',
  });

  const stageBtns = STAGES.map((stage) => {
    const btn = el('button', {
      type: 'button',
      className: `stage-btn${currentStage === stage.id ? ' is-active' : ''}`,
      'aria-pressed': String(currentStage === stage.id),
      textContent: stage.label,
      onClick: () => {
        if (stage.id === 'nao-estudada') {
          delete state.progress.estagios[p.id];
        } else {
          state.progress.estagios[p.id] = stage.id;
        }
        saveProgress();
        for (const other of stageBtns) {
          const active = other === btn;
          other.classList.toggle('is-active', active);
          other.setAttribute('aria-pressed', String(active));
        }
        saveHint.textContent = `Estágio atualizado para “${stage.label}”.`;
      },
    });
    return btn;
  });

  let saveTimer = null;
  const noteTextarea = el('textarea', {
    id: `nota-${p.id}`,
    className: 'note-input',
    placeholder:
      'Ex.: lembrei desta parábola conversando com um irmão sobre... / o que Deus falou comigo na leitura...',
    onInput: (e) => {
      const value = e.target.value;
      clearTimeout(saveTimer);
      saveTimer = setTimeout(() => {
        if (value.trim()) {
          state.progress.notas[p.id] = value;
        } else {
          delete state.progress.notas[p.id];
        }
        saveProgress();
        saveHint.textContent = 'Anotação salva neste navegador.';
      }, 250);
    },
  });
  noteTextarea.value = state.progress.notas[p.id] ?? '';

  const refText =
    p.paralelos && p.paralelos.length > 0
      ? `${p.referenciaCompleta} · Paralelos: ${p.paralelos.join(', ')}`
      : p.referenciaCompleta;

  const stack = el('div', { className: 'detail-stack' }, [
    el('div', {}, [
      el('a', {
        href: '#estudo',
        className: 'link-btn',
        textContent: '← Voltar para a Trilha',
      }),
    ]),
    el('header', { className: 'detail-header' }, [
      el('div', { className: 'badges' }, [
        el('span', { className: 'badge', textContent: `#${String(p.ordem).padStart(2, '0')} · ${p.capitulo}` }),
        formaBadge(p.forma),
        el('span', { className: 'badge badge-neutral', textContent: p.evangelho }),
      ]),
      el('h1', { textContent: p.titulo }),
      el('p', { className: 'card-ref', textContent: refText }),
    ]),
    el('section', { className: 'revelacao-card', 'aria-labelledby': 'buscando-heading' }, [
      el('h2', { id: 'buscando-heading', textContent: 'Buscando Revelação' }),
      el('p', { className: 'info-text', textContent: p.buscandoRevelacao.instrucao }),
      el('div', {}, [
        el('a', {
          href: p.linkBiblia,
          target: '_blank',
          rel: 'noopener noreferrer',
          className: 'btn-primary',
          textContent: `Ler ${p.capitulo} (ARA) no Bible.com ↗`,
        }),
      ]),
      el(
        'ul',
        { className: 'revelacao-list' },
        p.buscandoRevelacao.perguntas.map((q) => el('li', { textContent: q }))
      ),
    ]),
    el('details', { className: 'disclosure-card' }, [
      el('summary', {
        textContent:
          'Compreendendo Mais (Enredo, Âncora, Kerigma & Didaké e Conversas)',
      }),
      el('div', { className: 'disclosure-body' }, [
        el('div', { className: 'info-block' }, [
          el('span', { className: 'info-label', textContent: 'Enredo em 1 Minuto' }),
          el('p', { className: 'info-text', textContent: p.enredoEm1Minuto }),
        ]),
        el('div', { className: 'sub-card' }, [
          el('span', { className: 'info-label', textContent: 'Âncora (Catequese)' }),
          el('p', { className: 'info-text' }, [el('strong', { textContent: p.ancora.pergunta })]),
          el('p', { className: 'info-text', textContent: p.ancora.resposta }),
          ...renderVersiculos(p.ancora.versiculos),
        ]),
        el('div', { className: 'two-col' }, [
          el('div', { className: 'sub-card' }, [
            el('span', { className: 'info-label', textContent: 'Kerigma (Verdade que gera fé)' }),
            el('p', { className: 'info-text', textContent: p.kerigma }),
          ]),
          el('div', { className: 'sub-card' }, [
            el('span', { className: 'info-label', textContent: 'Didaké (Chamado prático)' }),
            el('p', { className: 'info-text', textContent: p.didake }),
          ]),
        ]),
        el('div', { className: 'info-block' }, [
          el('span', { className: 'info-label', textContent: 'Situações de Conversa' }),
          el(
            'div',
            { className: 'cards-stack' },
            p.situacoesDeConversa.map((sit) =>
              el('div', { className: 'sub-card' }, [
                el('div', { className: 'badges' }, [
                  el('span', { className: 'badge', textContent: sit.areaDaVida }),
                ]),
                el('blockquote', {
                  className: 'quote-block',
                  textContent: `“${sit.falaDoIrmao}”`,
                }),
                el('div', { className: 'info-block' }, [
                  el('span', { className: 'info-label', textContent: 'Por que ilumina' }),
                  el('p', { className: 'info-text', textContent: sit.porqueIlumina }),
                ]),
                el('div', { className: 'info-block' }, [
                  el('span', { className: 'info-label', textContent: 'Gancho com Graça' }),
                  el('p', { className: 'info-text', textContent: sit.ganchoComGraca }),
                ]),
                renderRelatedRow(sit.parabolasRelacionadas),
              ])
            )
          ),
        ]),
        el('div', { className: 'info-block' }, [
          el('span', { className: 'info-label', textContent: 'Outros Ganchos com Graça' }),
          el(
            'ul',
            { className: 'ganchos-list' },
            p.ganchosComGraca.map((g) => el('li', { textContent: g }))
          ),
        ]),
        el('div', { className: 'cuidado-box' }, [
          el('strong', { textContent: 'Cuidado Pastoral' }),
          p.cuidadoPastoral,
        ]),
      ]),
    ]),
    el('section', { className: 'card', 'aria-labelledby': 'acompanhamento-heading' }, [
      el('h2', { id: 'acompanhamento-heading', textContent: 'Meu Acompanhamento Pessoal' }),
      el('div', { className: 'info-block' }, [
        el('span', { className: 'info-label', textContent: 'Estágio de Prática' }),
        el('div', { className: 'stage-buttons' }, stageBtns),
      ]),
      el('div', { className: 'field-wrap' }, [
        el('label', { for: `nota-${p.id}`, textContent: 'Anotação pessoal (opcional)' }),
        noteTextarea,
      ]),
      saveHint,
    ]),
  ]);

  container.appendChild(stack);
}

/* View: Treino de Conversa */
function shuffleArray(items) {
  const arr = items.slice();
  for (let i = arr.length - 1; i > 0; i -= 1) {
    const j = Math.floor(Math.random() * (i + 1));
    [arr[i], arr[j]] = [arr[j], arr[i]];
  }
  return arr;
}

function buildTreinoQueue() {
  const { areaSlug, forma, priorizarNaoProntas } = state.treino;
  const candidates = state.allSituacoes.filter((item) => {
    if (areaSlug !== 'todas' && item.sit.areaSlug !== areaSlug) return false;
    if (forma !== 'todas' && item.parabola.forma !== forma) return false;
    return true;
  });

  if (priorizarNaoProntas) {
    const naoProntas = shuffleArray(
      candidates.filter((item) => getStage(item.parabola.id) !== 'pronta')
    );
    const prontas = shuffleArray(
      candidates.filter((item) => getStage(item.parabola.id) === 'pronta')
    );
    state.treino.fila = [...naoProntas, ...prontas];
  } else {
    state.treino.fila = shuffleArray(candidates);
  }
  state.treino.indice = 0;
  state.treino.etapa = 0;
}

function initTreinoControls() {
  const areaSelect = document.getElementById('treino-area');
  areaSelect.appendChild(el('option', { value: 'todas', textContent: 'Todas as áreas' }));
  for (const area of state.data.areasDaVida) {
    areaSelect.appendChild(el('option', { value: area.slug, textContent: area.nome }));
  }

  areaSelect.addEventListener('change', (e) => {
    state.treino.areaSlug = e.target.value;
    buildTreinoQueue();
    renderTreino();
  });

  document.getElementById('treino-forma').addEventListener('change', (e) => {
    state.treino.forma = e.target.value;
    buildTreinoQueue();
    renderTreino();
  });

  document.getElementById('treino-priorizar').addEventListener('change', (e) => {
    state.treino.priorizarNaoProntas = e.target.checked;
    buildTreinoQueue();
    renderTreino();
  });

  document.getElementById('treino-embaralhar').addEventListener('click', () => {
    buildTreinoQueue();
    renderTreino();
  });

  buildTreinoQueue();
}

function renderTreino() {
  const counter = document.getElementById('treino-contador');
  const stage = document.getElementById('treino-palco');
  stage.textContent = '';

  const { fila, indice, etapa } = state.treino;
  if (fila.length === 0) {
    counter.textContent = '0 situações com estes filtros';
    stage.appendChild(
      el('div', { className: 'empty-state' }, [
        el('p', {
          textContent: 'Nenhuma situação combina com esses filtros. Escolha outra área ou forma.',
        }),
      ])
    );
    return;
  }

  const current = fila[indice];
  const { sit, parabola } = current;
  counter.textContent = `Situação ${indice + 1} de ${fila.length}`;

  const children = [
    el('div', { className: 'badges' }, [
      el('span', { className: 'badge', textContent: sit.areaDaVida }),
      formaBadge(parabola.forma),
    ]),
    el('blockquote', {
      className: 'quote-block',
      textContent: `“${sit.falaDoIrmao}”`,
    }),
    el('p', {
      className: 'treino-prompt-hint',
      textContent:
        'Antes de revelar: qual parábola (e qual livro/capítulo) vem à mente? E o que você diria em tom de companheirismo?',
    }),
  ];

  if (etapa >= 1) {
    children.push(
      el('div', { className: 'step-panel' }, [
        el('div', { className: 'card-title-row' }, [
          el('h2', { className: 'card-title', textContent: parabola.titulo }),
          el('span', {
            className: 'card-ref',
            textContent: `${parabola.capitulo} · ${parabola.referenciaCompleta}`,
          }),
        ]),
        el('div', { className: 'info-block' }, [
          el('span', { className: 'info-label', textContent: 'Por que ilumina esta conversa' }),
          el('p', { className: 'info-text', textContent: sit.porqueIlumina }),
        ]),
        el('div', { className: 'sub-card' }, [
          el('span', { className: 'info-label', textContent: 'Âncora' }),
          el('p', { className: 'info-text' }, [el('strong', { textContent: parabola.ancora.pergunta })]),
          el('p', { className: 'info-text', textContent: parabola.ancora.resposta }),
          ...renderVersiculos(parabola.ancora.versiculos),
        ]),
        el('div', { className: 'two-col' }, [
          el('div', { className: 'sub-card' }, [
            el('span', { className: 'info-label', textContent: 'Kerigma (fé)' }),
            el('p', { className: 'info-text', textContent: parabola.kerigma }),
          ]),
          el('div', { className: 'sub-card' }, [
            el('span', { className: 'info-label', textContent: 'Didaké (obediência)' }),
            el('p', { className: 'info-text', textContent: parabola.didake }),
          ]),
        ]),
      ])
    );
  }

  if (etapa >= 2) {
    children.push(
      el('div', { className: 'step-panel' }, [
        el('div', { className: 'info-block' }, [
          el('span', { className: 'info-label', textContent: 'Exemplo de Gancho com Graça' }),
          el('blockquote', {
            className: 'quote-block',
            textContent: `“${sit.ganchoComGraca}”`,
          }),
        ]),
        el('div', { className: 'cuidado-box' }, [
          el('strong', { textContent: 'Cuidado Pastoral' }),
          parabola.cuidadoPastoral,
        ]),
        renderRelatedRow(sit.parabolasRelacionadas),
        el('div', { className: 'card-footer-actions' }, [
          el('a', {
            href: `#estudo/${encodeURIComponent(parabola.id)}`,
            className: 'link-btn',
            textContent: 'Abrir estudo completo →',
          }),
        ]),
      ])
    );
  }

  const actions = [];
  if (etapa === 0) {
    actions.push(
      el('button', {
        type: 'button',
        className: 'btn-primary',
        textContent: '1. Revelar Parábola e Âncora',
        onClick: () => {
          state.treino.etapa = 1;
          renderTreino();
        },
      })
    );
  } else if (etapa === 1) {
    actions.push(
      el('button', {
        type: 'button',
        className: 'btn-primary',
        textContent: '2. Revelar Gancho com Graça e Cuidado Pastoral',
        onClick: () => {
          state.treino.etapa = 2;
          renderTreino();
        },
      })
    );
  }

  actions.push(
    el('button', {
      type: 'button',
      className: etapa === 2 ? 'btn-primary' : 'btn-secondary',
      textContent: indice + 1 < fila.length ? 'Próxima situação →' : 'Recomeçar fila embaralhada',
      onClick: () => {
        if (indice + 1 < fila.length) {
          state.treino.indice += 1;
          state.treino.etapa = 0;
        } else {
          buildTreinoQueue();
        }
        renderTreino();
      },
    })
  );

  children.push(el('div', { className: 'treino-actions' }, actions));
  stage.appendChild(el('article', { className: 'card' }, children));
}

/* Backup Export/Import */
function setBackupStatus(message, isError = false) {
  const statusEl = document.getElementById('status-backup');
  statusEl.textContent = message;
  statusEl.classList.toggle('is-error', isError);
}

function initBackupControls() {
  document.getElementById('btn-exportar-backup').addEventListener('click', () => {
    const payload = {
      versao: 1,
      exportadoEm: new Date().toISOString(),
      estagios: state.progress.estagios,
      notas: state.progress.notas,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], {
      type: 'application/json;charset=utf-8',
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'parabolas-progresso-backup.json';
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
    setBackupStatus('Backup exportado com sucesso.');
  });

  const fileInput = document.getElementById('input-importar-backup');
  document.getElementById('btn-importar-backup').addEventListener('click', () => {
    fileInput.value = '';
    fileInput.click();
  });

  fileInput.addEventListener('change', async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    try {
      const text = await file.text();
      const parsed = JSON.parse(text);
      if (!parsed || typeof parsed !== 'object') {
        throw new Error('Formato inválido.');
      }
      const nextEstagios = {};
      const nextNotas = {};
      if (parsed.estagios && typeof parsed.estagios === 'object') {
        for (const [id, st] of Object.entries(parsed.estagios)) {
          if (state.parabolaById.has(id) && STAGE_IDS.has(st) && st !== 'nao-estudada') {
            nextEstagios[id] = st;
          }
        }
      }
      if (parsed.notas && typeof parsed.notas === 'object') {
        for (const [id, note] of Object.entries(parsed.notas)) {
          if (state.parabolaById.has(id) && typeof note === 'string' && note.trim()) {
            nextNotas[id] = note;
          }
        }
      }
      state.progress = { estagios: nextEstagios, notas: nextNotas };
      saveProgress();
      handleRoute();
      setBackupStatus(
        `Backup importado: ${Object.keys(nextEstagios).length} estágios e ${Object.keys(nextNotas).length} anotações.`
      );
    } catch {
      setBackupStatus('Não foi possível importar este arquivo JSON. Verifique se é um backup válido.', true);
    }
  });
}

/* Router */
function parseHash() {
  const raw = (window.location.hash || '#conversa').replace(/^#/, '');
  const [section, param] = raw.split('/');
  if (section === 'estudo') {
    return { view: 'estudo', id: param ? decodeURIComponent(param) : null };
  }
  if (section === 'treino') {
    return { view: 'treino', id: null };
  }
  return { view: 'conversa', id: null };
}

function handleRoute() {
  const { view, id } = parseHash();

  for (const link of document.querySelectorAll('.nav-link')) {
    if (link.dataset.route === view) {
      link.setAttribute('aria-current', 'page');
    } else {
      link.removeAttribute('aria-current');
    }
  }

  document.getElementById('view-conversa').hidden = view !== 'conversa';
  document.getElementById('view-estudo').hidden = view !== 'estudo';
  document.getElementById('view-treino').hidden = view !== 'treino';

  if (view === 'conversa') {
    renderConversa();
  } else if (view === 'estudo') {
    if (id) {
      renderEstudoDetalhe(id);
    } else {
      renderEstudoLista();
    }
  } else if (view === 'treino') {
    renderTreino();
  }
}

/* Bootstrap */
async function init() {
  initThemeToggle();
  try {
    state.data = await loadData();
  } catch (err) {
    const main = document.getElementById('conteudo-principal');
    main.textContent = '';
    main.appendChild(
      el('div', { className: 'empty-state' }, [
        el('h1', { textContent: 'Não foi possível carregar as parábolas' }),
        el('p', { textContent: String(err.message || err) }),
      ])
    );
    return;
  }

  for (const p of state.data.parabolas) {
    state.parabolaById.set(p.id, p);
    for (const sit of p.situacoesDeConversa) {
      state.allSituacoes.push({ sit, parabola: p });
    }
  }

  const trilha = state.data.trilhas?.[0];
  if (trilha) {
    const sub = document.getElementById('trilha-subtitulo');
    if (sub) {
      sub.textContent = `${trilha.nome} (${trilha.quantidadeParabolas} parábolas). Comece lendo a passagem na Bíblia (Buscando Revelação) antes de abrir os apoios.`;
    }
  }

  initConversaControls();
  initEstudoControls();
  initTreinoControls();
  initBackupControls();

  window.addEventListener('hashchange', () => {
    handleRoute();
    window.scrollTo({ top: 0, behavior: 'auto' });
  });

  window.addEventListener('storage', (e) => {
    if (e.key === STORAGE_THEME_KEY) {
      applyScheme(e.newValue === 'dark' ? 'dark' : 'light');
    } else if (e.key === STORAGE_PROGRESS_KEY) {
      state.progress = loadProgress();
      handleRoute();
    }
  });

  handleRoute();
}

init();
