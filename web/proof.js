(() => {
  'use strict';
  const el = name => document.getElementById(name);
  const root = document.documentElement;
  const sample = el('sample'), measure = el('measure');
  const samples = ['Sans Originality', 'Ångström', 'Sphinx of black quartz', 'Kůň', 'São Paulo', 'Déjà vu', 'Gg Ææ Œœ ß', '0123456789'];
  const weight = el('weight'), spacing = el('spacing'), italic = el('italic');
  const controls = [weight, spacing, italic];
  let example = 0, selected = 71, group = 0;
  const groups = window.proofCharacters;
  const entries = groups.flatMap(g => g.letters);
  let fitFrame;

  function fit() {
    cancelAnimationFrame(fitFrame);
    fitFrame = requestAnimationFrame(() => {
      const s = sample.innerText.trim() || 'Your text';
      const mobile = window.innerWidth <= 620;
      const pieces = mobile ? s.split(/\s+/) : s.split(/\r?\n/);
      let width = 0;
      for (const word of pieces.slice(0, 96)) {
        measure.textContent = word;
        width = Math.max(width, measure.scrollWidth);
      }
      const box = sample.parentNode.clientWidth;
      const size = Math.min(mobile ? box * .27 : box * .18,
          100 * box * (italic.valueAsNumber > 0 ? .951 : .985) / (width + 5));
      sample.style.fontSize = Math.max(mobile ? 29 : 38, size) + 'px';
    });
  }

  function settings() {
    for (const input of controls) {
      const v = input.valueAsNumber;
      const text = input.value + (input === weight ? '' : '%');
      input.labels[0].querySelector('output').textContent = text;
      input.setAttribute('aria-valuetext', input === spacing ? text + ' of font size' : text);
      input.style.setProperty('--p', (v - input.min) / (input.max - input.min) * 100 + '%');
    }
    root.style.setProperty('--w', weight.value);
    root.style.setProperty('--i', italic.valueAsNumber / 100);
    root.style.setProperty('--tracking', spacing.valueAsNumber / 100 + 'em');
    fit();
    if (selected === 32 || selected === 160) space();
  }
  for (const input of controls) input.addEventListener('input', settings);
  sample.addEventListener('input', fit);
  sample.addEventListener('keydown', e => {
    if (e.key === 'Escape') sample.blur();
  });
  sample.addEventListener('blur', () => {
    if (!sample.textContent.trim()) sample.textContent = samples[example];
    fit();
  });
  el('edit').addEventListener('click', () => {
    sample.focus();
    const range = document.createRange();
    range.selectNodeContents(sample);
    const sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  });
  el('next').addEventListener('click', () => {
    example = (example + 1) % samples.length;
    sample.textContent = samples[example];
    fit();
  });
  el('reset').addEventListener('click', () => {
    for (const input of controls) input.value = input.defaultValue;
    settings();
  });
  window.addEventListener('resize', fit);
  document.fonts.ready.then(fit);

  function space() {
    const advance = el('big').getComputedTextLength();
    const half = Math.max(1, advance / 2);
    el('space').setAttribute('d', 'M' + (600 - half) + ' 585v-70m0 35h' + (half * 2) + 'm0 -35v70');
  }
  function codepoint(cp) {
    return 'U+' + cp.toString(16).toUpperCase().padStart(4, '0');
  }
  function button(text, action) {
    const item = document.createElement('button');
    item.type = 'button';
    item.textContent = text;
    item.addEventListener('click', action);
    return item;
  }
  function choose(cp) {
    selected = cp;
    const name = entries.find(row => row[0] === cp)[1];
    el('unicode').textContent = codepoint(cp);
    el('glyphName').textContent = name;
    el('enlarged').setAttribute('aria-label', name);
    const blank = cp === 32 || cp === 160;
    el('big').textContent = blank ? String.fromCodePoint(160) : String.fromCodePoint(cp);
    el('space').setAttribute('visibility', blank ? 'visible' : 'hidden');
    if (blank) space();
    for (const node of el('grid').children) {
      node.setAttribute('aria-pressed', String(Number(node.dataset.cp) === cp));
    }
  }
  function build(index, cp) {
    group = index;
    Array.from(el('groups').children).forEach((node, i) => {
      node.setAttribute('aria-pressed', String(group === i));
    });
    const glyphs = groups[group].letters;
    el('grid').replaceChildren(...glyphs.map(([id, name]) => {
      const glyph = id === 32 ? 'SP' : id === 160 ? 'NBSP' : String.fromCodePoint(id);
      const node = button(glyph, () => choose(id));
      if (id === 32 || id === 160) node.className = 'spacer';
      node.dataset.cp = id;
      node.setAttribute('aria-label', name + ', ' + codepoint(id));
      return node;
    }));
    choose(cp ?? glyphs[0][0]);
  }
  function move(step) {
    const i = entries.findIndex(([cp]) => cp === selected);
    const id = entries[(i + step + entries.length) % entries.length][0];
    const next = groups.findIndex(g => g.letters.some(([cp]) => id === cp));
    if (next === group) choose(id);
    else build(next, id);
  }
  for (const [i, data] of groups.entries()) {
    el('groups').append(button(data.name, () => build(i)));
  }
  el('back').addEventListener('click', () => move(-1));
  el('forward').addEventListener('click', () => move(1));
  el('guides').addEventListener('click', e => {
    const on = e.currentTarget.getAttribute('aria-pressed') === 'false';
    e.currentTarget.setAttribute('aria-pressed', String(on));
    el('lines').setAttribute('visibility', on ? 'visible' : 'hidden');
  });
  el('grid').addEventListener('keydown', e => {
    const cols = getComputedStyle(el('grid')).gridTemplateColumns.split(' ').length;
    const step = {ArrowLeft:-1,ArrowRight:1,ArrowDown:cols,ArrowUp:-cols}[e.key];
    if (!step) return;
    e.preventDefault();
    choose(+e.target.dataset.cp);
    move(step);
    el('grid').querySelector('[aria-pressed=true]').focus();
  });
  build(0, selected);
  settings();
})();
