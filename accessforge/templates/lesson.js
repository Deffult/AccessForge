/* AccessForge lesson script. Offline, no network calls, no dependencies. */
(function () {
  'use strict';

  var cfg = JSON.parse(document.getElementById('af-config').textContent);
  var S = cfg.strings, D = cfg.defaults, L = cfg.limits;
  var root = document.documentElement;
  var KEY = 'accessforge.settings.v1';
  var THEMES = ['auto', 'light', 'dark', 'high-contrast', 'cream', 'blue-tint'];
  var FONTS = ['default', 'dyslexia', 'serif'];
  var DYSLEXIA_FONTS = ['OpenDyslexic', 'Atkinson Hyperlegible', 'Lexend', 'Comic Neue', 'Comic Sans MS'];

  function $(id) { return document.getElementById(id); }
  function clamp(v, lo, hi) { return Math.min(hi, Math.max(lo, v)); }
  function fmt(template, values) {
    return template.replace(/\{(\w+)\}/g, function (_m, k) { return String(values[k]); });
  }
  function round(v, places) { var f = Math.pow(10, places); return Math.round(v * f) / f; }

  var state = JSON.parse(JSON.stringify(D));

  function sanitize(raw) {
    var out = JSON.parse(JSON.stringify(D));
    if (!raw || typeof raw !== 'object') { return out; }
    if (typeof raw.fontSize === 'number') { out.fontSize = clamp(Math.round(raw.fontSize), L.fontSize[0], L.fontSize[1]); }
    if (typeof raw.lineSpacing === 'number') { out.lineSpacing = round(clamp(raw.lineSpacing, L.lineSpacing[0], L.lineSpacing[1]), 1); }
    if (typeof raw.letterSpacing === 'number') { out.letterSpacing = round(clamp(raw.letterSpacing, L.letterSpacing[0], L.letterSpacing[1]), 2); }
    if (THEMES.indexOf(raw.theme) !== -1) { out.theme = raw.theme; }
    if (FONTS.indexOf(raw.font) !== -1) { out.font = raw.font; }
    if (typeof raw.focus === 'boolean') { out.focus = raw.focus; }
    if (typeof raw.terms === 'boolean') { out.terms = raw.terms; }
    if (typeof raw.ruler === 'boolean') { out.ruler = raw.ruler; }
    if (typeof raw.tashkeel === 'boolean') { out.tashkeel = raw.tashkeel; }
    if (typeof raw.lines === 'boolean') { out.lines = raw.lines; }
    if (typeof raw.largePrint === 'boolean') { out.largePrint = raw.largePrint; }
    if (typeof raw.rate === 'number') { out.rate = round(clamp(raw.rate, 0.6, 1.5), 1); }
    return out;
  }

  function load() {
    try {
      var raw = window.localStorage.getItem(KEY);
      if (raw) { state = sanitize(JSON.parse(raw)); }
    } catch (e) { /* storage unavailable or corrupt: keep defaults */ }
  }
  function save() {
    try { window.localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) { /* ignore */ }
  }

  var statusEl = $('af-status');
  function announce(message) {
    if (!statusEl) { return; }
    statusEl.textContent = '';
    window.setTimeout(function () { statusEl.textContent = message; }, 30);
  }

  var el = {
    toggle: $('af-settings-toggle'), panel: $('af-settings'),
    size: $('af-font-size'), sizeOut: $('af-font-size-out'),
    dec: $('af-font-dec'), inc: $('af-font-inc'),
    lh: $('af-line-spacing'), lhOut: $('af-line-spacing-out'),
    ls: $('af-letter-spacing'), lsOut: $('af-letter-spacing-out'),
    theme: $('af-theme'), font: $('af-font'), fontHint: $('af-font-hint'),
    focus: $('af-focus'), terms: $('af-terms'), reset: $('af-reset'),
    ruler: $('af-ruler'), rate: $('af-rate'), rateOut: $('af-rate-out'), rateField: $('af-listen-field'),
    listen: $('af-listen'), stop: $('af-listen-stop'),
    tashkeel: $('af-tashkeel'), lines: $('af-lines'), print: $('af-print')
  };

  var baseHint = el.fontHint.textContent;

  function apply() {
    root.style.setProperty('--fs', state.fontSize + 'px');
    root.style.setProperty('--lh', String(state.lineSpacing));
    root.style.setProperty('--ls', state.letterSpacing + 'em');
    root.setAttribute('data-theme', state.theme);
    root.setAttribute('data-font', state.font);
    root.setAttribute('data-focus', state.focus ? 'on' : 'off');
    root.setAttribute('data-terms', state.terms ? 'on' : 'off');
    el.size.value = state.fontSize;
    el.sizeOut.textContent = state.fontSize + ' px';
    el.lh.value = state.lineSpacing;
    el.lhOut.textContent = state.lineSpacing.toFixed(1);
    el.ls.value = state.letterSpacing;
    el.lsOut.textContent = state.letterSpacing.toFixed(2) + ' em';
    el.theme.value = state.theme;
    el.font.value = state.font;
    el.focus.checked = state.focus;
    el.terms.checked = state.terms;
    el.ruler.checked = state.ruler;
    el.rate.value = state.rate;
    el.rateOut.textContent = state.rate.toFixed(1) + 'x';
    root.setAttribute('data-print', state.largePrint ? 'large' : 'normal');
    el.lines.checked = state.lines;
    el.print.checked = state.largePrint;
    if (el.tashkeel) { el.tashkeel.checked = state.tashkeel; }
    applyTashkeel(); applyLines();
    updateRuler();
    el.fontHint.textContent = baseHint + (state.font === 'dyslexia' ? ' ' + describeFont() : '');
    updateProgress();
  }

  function changed(message) { apply(); save(); if (message) { announce(message); } }

  function installedFont(names) {
    try {
      var ctx = document.createElement('canvas').getContext('2d');
      if (!ctx) { return null; }
      var sample = 'mmmmmmmmmmlli';
      var bases = ['monospace', 'sans-serif', 'serif'];
      var measure = function (family) { ctx.font = '72px ' + family; return ctx.measureText(sample).width; };
      var baseWidths = bases.map(measure);
      for (var i = 0; i < names.length; i++) {
        for (var j = 0; j < bases.length; j++) {
          if (measure('"' + names[i] + '",' + bases[j]) !== baseWidths[j]) { return names[i]; }
        }
      }
    } catch (e) { /* canvas blocked */ }
    return null;
  }

  var fontNote = null;
  function describeFont() {
    if (fontNote === null) {
      var found = installedFont(DYSLEXIA_FONTS);
      fontNote = found ? fmt(S.font_in_use, { name: found }) : S.font_fallback;
    }
    return fontNote;
  }

  // ----- controls --------------------------------------------------------
  el.size.addEventListener('input', function () {
    state.fontSize = clamp(parseInt(el.size.value, 10) || D.fontSize, L.fontSize[0], L.fontSize[1]);
    changed();
  });
  el.size.addEventListener('change', function () { announce(fmt(S.font_size_set, { n: state.fontSize })); });
  el.dec.addEventListener('click', function () {
    state.fontSize = clamp(state.fontSize - 2, L.fontSize[0], L.fontSize[1]);
    changed(fmt(S.font_size_set, { n: state.fontSize }));
  });
  el.inc.addEventListener('click', function () {
    state.fontSize = clamp(state.fontSize + 2, L.fontSize[0], L.fontSize[1]);
    changed(fmt(S.font_size_set, { n: state.fontSize }));
  });
  el.lh.addEventListener('input', function () {
    state.lineSpacing = round(clamp(parseFloat(el.lh.value) || D.lineSpacing, L.lineSpacing[0], L.lineSpacing[1]), 1);
    changed();
  });
  el.lh.addEventListener('change', function () { announce(fmt(S.line_spacing_set, { n: state.lineSpacing.toFixed(1) })); });
  el.ls.addEventListener('input', function () {
    var v = parseFloat(el.ls.value);
    state.letterSpacing = round(clamp(isNaN(v) ? D.letterSpacing : v, L.letterSpacing[0], L.letterSpacing[1]), 2);
    changed();
  });
  el.ls.addEventListener('change', function () { announce(fmt(S.letter_spacing_set, { n: state.letterSpacing.toFixed(2) })); });
  el.theme.addEventListener('change', function () {
    state.theme = THEMES.indexOf(el.theme.value) !== -1 ? el.theme.value : D.theme;
    changed(S.theme_set);
  });
  el.font.addEventListener('change', function () {
    state.font = FONTS.indexOf(el.font.value) !== -1 ? el.font.value : D.font;
    apply(); save();
    announce(state.font === 'dyslexia' ? describeFont() : S.font_set);
  });
  el.focus.addEventListener('change', function () {
    state.focus = el.focus.checked;
    changed(state.focus ? S.focus_on : S.focus_off);
  });
  el.terms.addEventListener('change', function () {
    state.terms = el.terms.checked;
    changed(state.terms ? S.terms_on : S.terms_off);
  });
  el.reset.addEventListener('click', function () {
    state = JSON.parse(JSON.stringify(D));
    try { window.localStorage.removeItem(KEY); } catch (e) { /* ignore */ }
    apply();
    announce(S.reset_done);
  });


  el.ruler.addEventListener('change', function () {
    state.ruler = el.ruler.checked;
    changed(state.ruler ? S.ruler_on : S.ruler_off);
  });
  el.rate.addEventListener('input', function () {
    state.rate = round(clamp(parseFloat(el.rate.value) || 1, 0.6, 1.5), 1);
    el.rateOut.textContent = state.rate.toFixed(1) + 'x';
    save();
  });


  // ----- diacritics (tashkeel) and one-sentence-per-line --------------------
  var DIACRITICS = /[ؐ-ًؚ-ٰٟۖ-ۜ۟-۪ۨ-ۭ]/g;
  var tashMap = new WeakMap();
  var lineSplits = [];   // {original, pieces}
  function bodyTextNodes() {
    var out = [], walker = document.createTreeWalker(document.querySelector('main'), NodeFilter.SHOW_TEXT, null), n;
    while ((n = walker.nextNode())) {
      if (n.parentNode.closest && n.parentNode.closest('pre, code')) { continue; }
      out.push(n);
    }
    return out;
  }
  function origText(n) { return tashMap.has(n) ? tashMap.get(n) : n.nodeValue; }
  function applyTashkeel() {
    if (!el.tashkeel) { return; }
    var nodes = bodyTextNodes();
    nodes.forEach(function (n) {
      if (!state.tashkeel) {
        if (!tashMap.has(n) && DIACRITICS.test(n.nodeValue)) { DIACRITICS.lastIndex = 0; tashMap.set(n, n.nodeValue); n.nodeValue = n.nodeValue.replace(DIACRITICS, ''); }
        DIACRITICS.lastIndex = 0;
      } else if (tashMap.has(n)) { n.nodeValue = tashMap.get(n); tashMap.delete(n); }
    });
  }
  var SENTENCE_END = /([.!?؟…]+["”’)»]*)(\s+)(?=\S)/g;
  function applyLines() {
    if (state.lines && !lineSplits.length) {
      bodyTextNodes().forEach(function (n) {
        if (!n.parentNode.closest('p, li')) { return; }
        var text = n.nodeValue, pieces = [], last = 0, m;
        SENTENCE_END.lastIndex = 0;
        while ((m = SENTENCE_END.exec(text))) { pieces.push(text.slice(last, m.index + m[1].length + m[2].length)); last = m.index + m[0].length; }
        if (!pieces.length) { return; }
        pieces.push(text.slice(last));
        var frag = document.createDocumentFragment(), nodes = [];
        pieces.forEach(function (piece, i) {
          var t = document.createTextNode(piece); nodes.push(t); frag.appendChild(t);
          if (i < pieces.length - 1) { var br = document.createElement('br'); br.className = 'af-sb'; nodes.push(br); frag.appendChild(br); }
        });
        n.parentNode.replaceChild(frag, n);
        lineSplits.push({ original: n, nodes: nodes });
      });
    } else if (!state.lines && lineSplits.length) {
      lineSplits.forEach(function (rec) {
        var texts = rec.nodes.filter(function (x) { return x.nodeType === 3; });
        rec.original.nodeValue = texts.map(function (x) { return x.nodeValue; }).join('');
        if (texts.some(function (x) { return tashMap.has(x); })) { tashMap.set(rec.original, texts.map(origText).join('')); }
        var first = rec.nodes[0];
        if (first.parentNode) { first.parentNode.insertBefore(rec.original, first); }
        rec.nodes.forEach(function (x) { if (x.parentNode) { x.parentNode.removeChild(x); } });
      });
      lineSplits = [];
    }
  }
  if (el.tashkeel) {
    el.tashkeel.addEventListener('change', function () { state.tashkeel = el.tashkeel.checked; changed(state.tashkeel ? S.tashkeel_on : S.tashkeel_off); });
  }
  el.lines.addEventListener('change', function () { state.lines = el.lines.checked; changed(state.lines ? S.lines_on : S.lines_off); });
  el.print.addEventListener('change', function () { state.largePrint = el.print.checked; changed(state.largePrint ? S.print_on : S.print_off); });

  // ----- reading ruler ---------------------------------------------------
  var rulerTop = document.createElement('div'), rulerBottom = document.createElement('div');
  rulerTop.className = 'af-ruler-shade'; rulerBottom.className = 'af-ruler-shade';
  rulerTop.setAttribute('aria-hidden', 'true'); rulerBottom.setAttribute('aria-hidden', 'true');
  var rulerY = Math.round(window.innerHeight / 2);
  function placeRuler() {
    var lh = parseFloat(window.getComputedStyle(document.body).lineHeight);
    if (isNaN(lh)) { lh = state.fontSize * state.lineSpacing; }
    var half = Math.round(lh * 1.6);
    rulerTop.style.cssText = 'top:0;height:' + Math.max(0, rulerY - half) + 'px';
    rulerBottom.style.cssText = 'top:' + (rulerY + half) + 'px;bottom:0';
  }
  function updateRuler() {
    if (state.ruler) {
      if (!rulerTop.parentNode) { document.body.appendChild(rulerTop); document.body.appendChild(rulerBottom); }
      placeRuler();
    } else if (rulerTop.parentNode) {
      rulerTop.parentNode.removeChild(rulerTop); rulerBottom.parentNode.removeChild(rulerBottom);
    }
  }
  function moveRuler(y) { rulerY = y; if (state.ruler) { placeRuler(); } }
  window.addEventListener('pointermove', function (e) { moveRuler(e.clientY); }, { passive: true });
  window.addEventListener('touchmove', function (e) {
    if (e.touches && e.touches.length) { moveRuler(e.touches[0].clientY); }
  }, { passive: true });
  window.addEventListener('keydown', function (e) {
    if (!state.ruler || e.target.matches('input,select,textarea')) { return; }
    var step = Math.round(state.fontSize * state.lineSpacing);
    if (e.key === 'ArrowDown' && e.altKey) { moveRuler(Math.min(window.innerHeight, rulerY + step)); e.preventDefault(); }
    if (e.key === 'ArrowUp' && e.altKey) { moveRuler(Math.max(0, rulerY - step)); e.preventDefault(); }
  });

  // ----- read aloud (browser speech synthesis, local voices) -------------
  var synth = window.speechSynthesis;
  var speakable = [], speakIndex = -1, speaking = false, paused = false, highlightSupported = !!(window.CSS && CSS.highlights && window.Highlight);
  function collectSpeakable() {
    speakable = Array.prototype.slice.call(document.querySelectorAll('main h2, main h3, main h4, main h5, main h6, main p, main li'))
      .filter(function (n) { return !n.closest('pre') && n.textContent.trim().length > 0 && !n.closest('.term-box'); });
  }
  function pickVoice(lang) {
    var voices = synth.getVoices() || [];
    var base = (lang || 'en').toLowerCase().split('-')[0];
    var match = voices.filter(function (v) { return v.lang && v.lang.toLowerCase().split(/[-_]/)[0] === base; });
    var local = match.filter(function (v) { return v.localService; });
    return (local[0] || match[0]) || null;
  }
  function clearSpeakingMark() {
    var prev = document.querySelector('.af-speaking');
    if (prev) { prev.classList.remove('af-speaking'); }
    root.removeAttribute('data-reading');
    if (highlightSupported) { CSS.highlights.delete('af-word'); }
  }
  function rangeAt(elem, start, length) {
    var walker = document.createTreeWalker(elem, NodeFilter.SHOW_TEXT, null);
    var pos = 0, node, range = document.createRange(), started = false, end = start + length;
    while ((node = walker.nextNode())) {
      var len = node.nodeValue.length;
      if (!started && start < pos + len) { range.setStart(node, start - pos); started = true; }
      if (started && end <= pos + len) { range.setEnd(node, end - pos); return range; }
      pos += len;
    }
    return null;
  }
  function setButtons() {
    el.listen.textContent = !speaking ? S.listen : (paused ? S.listen_resume : S.listen_pause);
    if (speaking) { el.stop.removeAttribute('hidden'); } else { el.stop.setAttribute('hidden', ''); }
    el.listen.setAttribute('aria-pressed', speaking && !paused ? 'true' : 'false');
  }
  function speakAt(i) {
    if (i >= speakable.length) { stopSpeaking(true); return; }
    speakIndex = i;
    var node = speakable[i];
    var text = node.textContent;
    var u = new SpeechSynthesisUtterance(text);
    var lang = node.getAttribute('lang') || document.documentElement.lang || 'en';
    var voice = pickVoice(lang);
    u.lang = voice ? voice.lang : lang;
    if (voice) { u.voice = voice; }
    u.rate = state.rate;
    u.onstart = function () {
      var prev = document.querySelector('.af-speaking');
      if (prev) { prev.classList.remove('af-speaking'); }
      node.classList.add('af-speaking');
      root.setAttribute('data-reading', 'on');
      node.scrollIntoView({ block: 'center', behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
    };
    u.onboundary = function (ev) {
      if (!highlightSupported || ev.name === 'sentence') { return; }
      var m = /^\S+/.exec(text.slice(ev.charIndex));
      if (!m) { return; }
      var r = rangeAt(node, ev.charIndex, m[0].length);
      if (r) { CSS.highlights.set('af-word', new Highlight(r)); }
    };
    u.onend = function () { if (speaking && !paused && speakIndex === i) { speakAt(i + 1); } };
    u.onerror = function (ev) { if (ev.error !== 'interrupted' && ev.error !== 'canceled') { stopSpeaking(true); } };
    synth.speak(u);
  }
  function startSpeaking() {
    collectSpeakable();
    if (!speakable.length) { return; }
    // start from the first block that is visible on screen
    var start = 0;
    for (var i = 0; i < speakable.length; i++) {
      if (speakable[i].getBoundingClientRect().bottom > 0) { start = i; break; }
    }
    synth.cancel();
    speaking = true; paused = false;
    setButtons(); announce(S.listen_on);
    speakAt(start);
  }
  function stopSpeaking(finished) {
    synth.cancel();
    speaking = false; paused = false; speakIndex = -1;
    clearSpeakingMark(); setButtons();
    if (!finished) { announce(S.listen_stopped); }
  }
  function initSpeech() {
    if (!synth || typeof SpeechSynthesisUtterance === 'undefined') { return; }
    el.listen.removeAttribute('hidden');
    el.rateField.removeAttribute('hidden');
    setButtons();
    el.listen.addEventListener('click', function () {
      if (!speaking) { startSpeaking(); return; }
      if (paused) { paused = false; synth.resume(); } else { paused = true; synth.pause(); }
      setButtons();
    });
    el.stop.addEventListener('click', function () { stopSpeaking(false); });
    window.addEventListener('pagehide', function () { synth.cancel(); });
    el.rate.addEventListener('change', function () {
      if (speaking && !paused) { var at = speakIndex; synth.cancel(); speakAt(at); }
    });
  }

  el.toggle.addEventListener('click', function () {
    var open = el.panel.hasAttribute('hidden');
    if (open) { el.panel.removeAttribute('hidden'); } else { el.panel.setAttribute('hidden', ''); }
    el.toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
  });
  el.panel.addEventListener('keydown', function (event) {
    if (event.key === 'Escape') {
      el.panel.setAttribute('hidden', '');
      el.toggle.setAttribute('aria-expanded', 'false');
      el.toggle.focus();
    }
  });

  // ----- progress and current section -----------------------------------
  var bar = $('af-progress-bar'), track = $('af-progress'), label = $('af-progress-label');
  var sections = Array.prototype.slice.call(document.querySelectorAll('.lesson-section'));
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll('.toc a'));
  var ticking = false;

  function updateProgress() {
    var doc = document.documentElement;
    var max = doc.scrollHeight - doc.clientHeight;
    var pct = max > 0 ? Math.round((window.pageYOffset / max) * 100) : 100;
    pct = clamp(pct, 0, 100);
    bar.style.width = pct + '%';
    track.setAttribute('aria-valuenow', String(pct));
    label.textContent = fmt(S.progress, { n: pct });
    var current = null;
    for (var i = 0; i < sections.length; i++) {
      if (sections[i].getBoundingClientRect().top <= window.innerHeight * 0.3) { current = sections[i].id; }
    }
    if (!current && sections.length) { current = sections[0].id; }
    tocLinks.forEach(function (a) {
      if (a.getAttribute('href') === '#' + current) { a.setAttribute('aria-current', 'true'); }
      else { a.removeAttribute('aria-current'); }
    });
  }
  function onScroll() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(function () { ticking = false; updateProgress(); });
    }
  }
  window.addEventListener('scroll', onScroll, { passive: true });
  window.addEventListener('resize', onScroll);

  // Move keyboard/screen-reader focus to the heading of the section that was jumped to.
  function focusTarget() {
    var id = decodeURIComponent(window.location.hash.slice(1));
    var target = id ? document.getElementById(id) : null;
    if (!target || !target.classList.contains('lesson-section')) { return; }
    var heading = target.matches('h2,h3,h4,h5,h6') ? target : target.querySelector('[tabindex="-1"]');
    if (heading) { heading.focus({ preventScroll: true }); }
  }
  window.addEventListener('hashchange', focusTarget);

  // ----- start-up ---------------------------------------------------------
  load();
  var toc = $('af-toc');
  if (toc && window.matchMedia && !window.matchMedia('(min-width: 62em)').matches) { toc.removeAttribute('open'); }
  initSpeech();
  el.toggle.removeAttribute('hidden');
  track.removeAttribute('hidden');
  label.removeAttribute('hidden');
  apply();
})();
