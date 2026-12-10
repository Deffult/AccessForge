/* AccessForge JavaScript engine: the same deterministic pipeline as the Python package,
   running in the browser (or Node) with no network. Parity with Python is checked by tests. */
(function (root) {
  'use strict';

  var A = null; // assets: strings, template, css, js, controls, version

  // ---------------------------------------------------------------- language
  var MARKS = '\\u0610-\\u061A\\u064B-\\u065F\\u0670\\u06D6-\\u06ED';
  var LETTER = '(?:[\\p{L}\\p{N}]|[' + MARKS + '\\u0640])';
  var WORD_RE_SRC = LETTER + '+(?:[\'\\u2019\\-]' + LETTER + '+)*';
  function wordRe() { return new RegExp(WORD_RE_SRC, 'gu'); }
  var MARKS_RE = new RegExp('[' + MARKS + '\\u0640]', 'gu');
  var ARABIC_RANGES = [[0x0600, 0x06FF], [0x0750, 0x077F], [0x08A0, 0x08FF], [0xFB50, 0xFDFF], [0xFE70, 0xFEFF]];
  var ABBREV = { 'e.g': 1, 'i.e': 1, dr: 1, mr: 1, mrs: 1, ms: 1, prof: 1, vs: 1, fig: 1, approx: 1, cf: 1, inc: 1, ltd: 1, sr: 1, jr: 1 };
  var ARABIC_PREFIX = '(?:[\\u0648\\u0641]?(?:\\u0644\\u0644|[\\u0628\\u0643\\u0644]?(?:\\u0627\\u0644)?))';

  function chars(s) { return Array.from(s); }
  function isAlpha(c) { return /^\p{L}$/u.test(c); }
  function inArabic(cp) { for (var i = 0; i < ARABIC_RANGES.length; i++) { if (cp >= ARABIC_RANGES[i][0] && cp <= ARABIC_RANGES[i][1]) { return true; } } return false; }
  function isArabicChar(c) { return !!c && inArabic(c.codePointAt(0)); }
  function hasArabic(s) { return chars(s).some(function (c) { return isAlpha(c) && inArabic(c.codePointAt(0)); }); }
  function countScripts(text) {
    var ar = 0, other = 0;
    chars(text).forEach(function (c) { if (isAlpha(c)) { if (inArabic(c.codePointAt(0))) { ar++; } else { other++; } } });
    return [ar, other];
  }
  function detectLanguage(text) {
    var s = countScripts(text), total = s[0] + s[1];
    if (total === 0) { return 'unknown'; }
    var r = s[0] / total;
    return r >= 0.7 ? 'ar' : (r <= 0.3 ? 'en' : 'mixed');
  }
  function detectDirection(text) { var s = countScripts(text); return s[0] > s[1] ? 'rtl' : 'ltr'; }
  function dominantLanguage(text) { return detectDirection(text) === 'rtl' ? 'ar' : 'en'; }
  function stripMarks(t) { return t.replace(MARKS_RE, ''); }
  function normalizeTerm(term) {
    var v = stripMarks(term.normalize('NFKC'));
    v = v.replace(/أ/g, 'ا').replace(/إ/g, 'ا').replace(/آ/g, 'ا').replace(/ى/g, 'ي');
    return v.split(/\s+/).filter(Boolean).join(' ').toLowerCase();
  }
  function words(t) { return t.match(wordRe()) || []; }
  function countWords(t) { return words(t).length; }
  function arabicStem(w) { return stripMarks(w).replace(/^(?:وال|بال|لل|ال)/u, ''); }
  function isUpper(s) { return s === s.toUpperCase() && s !== s.toLowerCase(); }
  function isAscii(s) { return /^[\x00-\x7f]*$/.test(s); }
  function pyStrip(s) { return s.replace(/^\s+|\s+$/g, ''); }

  function falseBoundary(candidate, rest) {
    var m = /(\S+)$/.exec(candidate);
    if (!m) { return false; }
    var token = m[1].replace(/^["'“”‘’()\[\]]+|["'“”‘’()\[\]]+$/g, '').replace(/[.!?]+$/, '');
    if (ABBREV[token.toLowerCase()]) { return true; }
    if (chars(token).length === 1 && isAlpha(token) && isUpper(token)) { return true; }
    return !!rest && /^\p{Ll}$/u.test(chars(rest)[0]);
  }
  function splitSentences(text) {
    text = pyStrip(text);
    if (!text) { return []; }
    var out = [], start = 0, re = /[.!?؟۔…]+["'”’)\]»]*(\s+)/gu, m;
    while ((m = re.exec(text))) {
      var end = m.index + m[0].length - m[1].length;
      var cand = text.slice(start, end);
      if (falseBoundary(cand, text.slice(m.index + m[0].length))) { continue; }
      out.push(cand);
      start = m.index + m[0].length;
    }
    var tail = text.slice(start);
    if (pyStrip(tail)) { out.push(tail); }
    return out;
  }

  // ------------------------------------------------------------------ escape
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;').replace(/'/g, '&#x27;'); }
  function unesc(s) { return s.replace(/&#x27;/g, "'").replace(/&quot;/g, '"').replace(/&gt;/g, '>').replace(/&lt;/g, '<').replace(/&amp;/g, '&'); }
  function reEsc(s) { return s.replace(/[.*+?^${}()|[\]\\\/-]/g, '\\$&'); }

  // ------------------------------------------------------------------ parser
  var PARAGRAPH = 'paragraph', LIST = 'list', CODE = 'code', HEADING = 'heading';
  function Block(kind, text, o) { o = o || {}; return { kind: kind, text: text, level: o.level || 0, items: o.items || [], ordered: !!o.ordered, start: o.start || 1, inferred: !!o.inferred, markup: !!o.markup, sourceLines: o.sourceLines || 1 }; }

  var IMAGE_RE = /!\[([^\]]*)\]\([^)]*\)/g;
  var LINK_RE = /\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)/g;
  var BOLD_RE = /\*\*(.+?)\*\*|__(.+?)__/g;
  var ITALIC_RE = /(?<![\p{L}\p{N}_*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\p{L}\p{N}_*])/gu;
  var CODE_RE = /`([^`]+)`/g;
  function stripInline(text, keepUrls) {
    text = text.replace(IMAGE_RE, function (_m, a) { return a; });
    text = keepUrls ? text.replace(LINK_RE, function (_m, a, b) { return a + ' (' + b + ')'; }) : text.replace(LINK_RE, function (_m, a) { return a; });
    text = text.replace(CODE_RE, function (_m, a) { return a; });
    text = text.replace(BOLD_RE, function (_m, a, b) { return a || b; });
    text = text.replace(ITALIC_RE, function (_m, a) { return a; });
    return text;
  }
  function plain(b) { return (b.kind === CODE || !b.markup) ? b.text : stripInline(b.text); }

  var ATX_RE = /^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$/;
  var SETEXT_RE = /^ {0,3}(=+|-+)[ \t]*$/;
  var HR_RE = /^ {0,3}([-*_])(?:[ \t]*\1){2,}[ \t]*$/;
  var LIST_RE = /^(\s*)([-*+•]|[0-9٠-٩]+[.)])[ \t]+(\S.*)$/;
  var ORDERED_RE = /^[0-9٠-٩]+[.)]$/;
  var FENCE_RE = /^\s{0,3}(```|~~~)/;
  var QUOTE_RE = /^ {0,3}>[ \t]?(.*)$/;
  var TABLE_RE = /^\s*\|.*\|\s*$/;
  var CHAPTER_RE = /^(?:(?:chapter|unit|lesson|part|module|section)\s+[0-9ivxlc]+\b|(?:الفصل|الوحدة|الدرس|الباب|الجزء|القسم|الموضوع)(?:\s|:|$))/i;
  var DECIMAL_RE = /^(\d+(?:\.\d+)+)[.)]?\s+\S/;
  var TITLE_SENTINEL = -1;

  function inferHeadingLevel(text, isFirst, next) {
    var stripped = pyStrip(text), ws = stripped.split(/\s+/).filter(Boolean);
    if (!ws.length || chars(stripped).length > 100 || ws.length > 12) { return 0; }
    var body = pyStrip(stripped.replace(/[:：]+$/, ''));
    if (!body) { return 0; }
    var last = chars(body).pop();
    if ('.!?؟…,;،؛'.indexOf(last) !== -1) { return 0; }
    if (CHAPTER_RE.test(body)) { return 1; }
    var dec = DECIMAL_RE.exec(body);
    if (dec) { return Math.min((dec[1].match(/\./g) || []).length + 1, 6); }
    var letters = chars(body).filter(isAlpha);
    if (letters.length >= 3 && body === body.toUpperCase() && body !== body.toLowerCase()) { return 2; }
    var first = chars(body)[0];
    if (ws.length <= 8 && !/^\p{Ll}$/u.test(first) && !/^\p{Nd}+$/u.test(body) && next && (next.kind === PARAGRAPH || next.kind === LIST)) {
      return isFirst ? TITLE_SENTINEL : 2;
    }
    return 0;
  }

  function stripFrontMatter(lines) {
    if (lines.length && pyStrip(lines[0]) === '---') {
      for (var i = 1; i < Math.min(lines.length, 60); i++) {
        var t = pyStrip(lines[i]);
        if (t === '---' || t === '...') {
          var title = null;
          lines.slice(1, i).forEach(function (l) { var m = /^title:\s*(.+?)\s*$/i.exec(l); if (m) { title = m[1].replace(/^["']+|["']+$/g, ''); } });
          return [lines.slice(i + 1), title];
        }
      }
    }
    return [lines, null];
  }

  function parseText(text, opts) {
    opts = opts || {};
    var fmt = opts.fmt || 'text', source = opts.source || '<text>';
    if (fmt !== 'text' && fmt !== 'markdown') { throw new Error("unknown format '" + fmt + "' (use 'text' or 'markdown')"); }
    var markdown = fmt === 'markdown';
    text = text.replace(/\r\n/g, '\n').replace(/\r/g, '\n').split(String.fromCharCode(0x2028)).join('\n').split(String.fromCharCode(0x2029)).join('\n\n').replace(/^\uFEFF+/, '');
    if (!pyStrip(text)) { throw new Error(source + ': no readable text (the input is empty or whitespace only)'); }
    var lines = text.split('\n'), metaTitle = null;
    if (markdown) { var fm = stripFrontMatter(lines); lines = fm[0]; metaTitle = fm[1]; }
    var notes = (opts.warnings || []).slice(), blocks = [], para = [], currentList = null, gap = false;
    function flush() {
      if (para.length) { blocks.push(Block(PARAGRAPH, para.map(pyStrip).join(' '), { markup: markdown, sourceLines: para.length })); para = []; }
    }
    var i = 0, n = lines.length, m;
    while (i < n) {
      var line = lines[i], stripped = pyStrip(line);
      if (!stripped) { flush(); gap = true; i++; continue; }
      if (markdown && (m = FENCE_RE.exec(line))) {
        flush(); currentList = null;
        var fence = m[1], code = [], closed = false; i++;
        while (i < n) { if (pyStrip(lines[i]).indexOf(fence) === 0) { closed = true; i++; break; } code.push(lines[i]); i++; }
        if (!closed) { notes.push('a fenced code block was not closed; the rest of the file was treated as code'); }
        blocks.push(Block(CODE, code.join('\n'))); gap = false; continue;
      }
      if (markdown && (m = ATX_RE.exec(line))) {
        flush(); currentList = null;
        blocks.push(Block(HEADING, pyStrip(m[2]), { level: m[1].length, markup: true })); gap = true; i++; continue;
      }
      if (para.length && stripped.length >= 3 && SETEXT_RE.test(line) && currentList === null) {
        blocks.push(Block(HEADING, para.map(pyStrip).join(' '), { level: stripped[0] === '=' ? 1 : 2, markup: markdown }));
        para = []; gap = true; i++; continue;
      }
      var onlyRule = stripped.length >= 3 && /^[=\-_*]+$/.test(stripped);
      if (HR_RE.test(line) || (onlyRule && !para.length)) { flush(); currentList = null; i++; continue; }
      if ((m = LIST_RE.exec(line))) {
        flush();
        var marker = m[2], item = pyStrip(m[3]), ordered = ORDERED_RE.test(marker);
        if (currentList !== null && currentList.ordered !== ordered) { currentList = null; }
        if (currentList === null) {
          var start = 1;
          if (ordered) {
            var digits = marker.slice(0, -1).replace(/[٠-٩]/g, function (d) { return String(d.charCodeAt(0) - 0x660); });
            start = /^\d+$/.test(digits) ? parseInt(digits, 10) : 1;
          }
          currentList = Block(LIST, '', { items: [], ordered: ordered, start: start, markup: markdown });
          blocks.push(currentList);
        }
        currentList.items.push(item); gap = false; i++; continue;
      }
      if (currentList !== null && !gap && (line[0] === ' ' || line[0] === '\t')) {
        currentList.items[currentList.items.length - 1] += ' ' + stripped; i++; continue;
      }
      if (markdown && TABLE_RE.test(line)) {
        flush(); currentList = null;
        var rows = [];
        while (i < n && TABLE_RE.test(lines[i])) { rows.push(lines[i].replace(/\s+$/, '')); i++; }
        blocks.push(Block(CODE, rows.join('\n'))); gap = false; continue;
      }
      var quote = markdown ? QUOTE_RE.exec(line) : null;
      currentList = null; gap = false;
      para.push(quote ? quote[1] : line); i++;
    }
    flush();
    blocks.forEach(function (b) { if (b.kind === LIST) { b.text = b.items.join('\n'); } });
    if (!blocks.length) { throw new Error(source + ': no readable text found'); }

    var title = metaTitle;
    if (!markdown) {
      blocks.forEach(function (b, idx) {
        if (b.kind === PARAGRAPH && b.sourceLines === 1) {
          var nxt = idx + 1 < blocks.length ? blocks[idx + 1] : null;
          var level = inferHeadingLevel(b.text, idx === 0, nxt);
          if (level) {
            b.kind = HEADING; b.level = level === TITLE_SENTINEL ? 1 : level; b.inferred = true;
            if (level === TITLE_SENTINEL) { title = pyStrip(b.text); b.level = 0; }
          }
        }
      });
      blocks = blocks.filter(function (b) { return !(b.kind === HEADING && b.level === 0); });
      var inferred = blocks.filter(function (b) { return b.inferred; }).length;
      if (inferred) { notes.push(inferred + ' heading(s) were inferred from plain-text formatting (for example ALL-CAPS or short lines); please check them'); }
    }
    if (title === null) {
      var first = blocks[0], others = blocks.slice(1).filter(function (b) { return b.kind === HEADING && b.level === 1; });
      if (first.kind === HEADING && first.level === 1 && !first.inferred && !others.length) { title = plain(first); blocks = blocks.slice(1); }
    }
    if (title !== null && metaTitle !== null && blocks.length && blocks[0].kind === HEADING && blocks[0].level === 1 && plain(blocks[0]) === title) { blocks = blocks.slice(1); }
    if (!blocks.some(function (b) { return b.kind !== HEADING; })) {
      if (!blocks.length && !title) { throw new Error(source + ': no readable text found'); }
      notes.push('the lesson contains headings but no body text');
    }
    var fallback = title === null;
    var finalTitle = title || opts.fallbackTitle || 'Untitled lesson';
    return { title: markdown ? stripInline(finalTitle) : finalTitle, blocks: blocks, source: source, format: fmt, warnings: notes, titleIsFallback: fallback };
  }
  function plainText(doc) { return doc.blocks.filter(function (b) { return b.kind !== CODE; }).map(plain).join('\n\n'); }

  function headingDepths(blocks) {
    var stack = [], result = {};
    blocks.forEach(function (b, idx) {
      if (b.kind !== HEADING) { return; }
      while (stack.length && stack[stack.length - 1][0] >= b.level) { stack.pop(); }
      stack.push([b.level, plain(b)]);
      result[idx] = [stack.length, stack.map(function (s) { return s[1]; })];
    });
    return result;
  }

  // ----------------------------------------------------------------- chunker
  function blockWords(b) { return b.kind === CODE ? 0 : countWords(plain(b)); }
  function splitParagraph(block, max) {
    var total = blockWords(block);
    if (block.kind !== PARAGRAPH || total <= max) { return [block]; }
    var sentences = splitSentences(block.text);
    var counts = sentences.map(function (s) { return countWords(plain(Block(PARAGRAPH, s, { markup: block.markup }))); });
    var needed = Math.max(2, Math.ceil(total / max)), target = total / needed, pieces = [], cur = [], size = 0;
    sentences.forEach(function (s, k) {
      var w = counts[k];
      if (cur.length && (size + w > max || size >= target)) { pieces.push(Block(PARAGRAPH, cur.join(' '), { markup: block.markup, inferred: block.inferred })); cur = []; size = 0; }
      cur.push(s); size += w;
    });
    if (cur.length) { pieces.push(Block(PARAGRAPH, cur.join(' '), { markup: block.markup, inferred: block.inferred })); }
    return pieces;
  }
  function splitList(block, max) {
    if (block.kind !== LIST || blockWords(block) <= max) { return [block]; }
    var pieces = [], items = [], size = 0, offset = 0;
    function piece() { return Block(LIST, items.join('\n'), { items: items.slice(), ordered: block.ordered, start: block.start + offset, markup: block.markup }); }
    block.items.forEach(function (item) {
      var w = countWords(plain(Block(PARAGRAPH, item, { markup: block.markup })));
      if (items.length && size + w > max) { pieces.push(piece()); offset += items.length; items = []; size = 0; }
      items.push(item); size += w;
    });
    if (items.length) { pieces.push(piece()); }
    return pieces;
  }
  function chunkDocument(doc, max, introTitle) {
    if (!Number.isInteger(max) || max < 50 || max > 5000) { throw new Error('section size must be between 50 and 5000 words'); }
    var depths = headingDepths(doc.blocks), sections = [], group = 0, current = null;
    function secWords(s) { return s.blocks.reduce(function (a, b) { return a + blockWords(b); }, 0); }
    function start(title, depth, path, inferred, newGroup) {
      if (newGroup) { group++; }
      var s = { id: 's' + (sections.length + 1), title: title, depth: depth, blocks: [], part: 1, parts: 1, path: path, inferred: inferred, group: group };
      sections.push(s); return s;
    }
    doc.blocks.forEach(function (block, idx) {
      if (block.kind === HEADING) { var d = depths[idx]; current = start(plain(block), d[0], d[1], block.inferred, true); return; }
      if (current === null) { current = start(introTitle, 1, [introTitle], false, true); }
      var pieces = block.kind === PARAGRAPH ? splitParagraph(block, max) : (block.kind === LIST ? splitList(block, max) : [block]);
      pieces.forEach(function (p) {
        var w = blockWords(p);
        if (current.blocks.length && secWords(current) + w > max) { current = start(current.title, current.depth, current.path, current.inferred, false); }
        current.blocks.push(p);
      });
    });
    var totals = {}, seen = {};
    sections.forEach(function (s) { totals[s.group] = (totals[s.group] || 0) + 1; });
    sections.forEach(function (s) { seen[s.group] = (seen[s.group] || 0) + 1; s.part = seen[s.group]; s.parts = totals[s.group]; });
    return sections;
  }
  function buildToc(sections) {
    return sections.map(function (s) { return { id: s.id, title: s.title, depth: s.part > 1 ? s.depth + 1 : s.depth, part: s.part, parts: s.parts, cont: s.part > 1 }; });
  }

  // -------------------------------------------------------------- glossary
  var STOP_EN = ('a about above after again all also an and any are as at be because been before being between both but by can could did do does doing down during each few for from further had has have having he her here hers him his how i if in into is it its just may me more most my no nor not now of off on once only or other our out over own same she should so some such than that the their them then there these they this those through to too under until up very was we were what when where which while who whom why will with would you your').split(/\s+/);
  var STOP_AR = ('في من على إلى الى عن هذا هذه ذلك تلك التي الذي الذين أن ان إن كان كانت يكون تكون مع أو او و ثم قد لا ما هو هي هم كل بين عند حتى بعد قبل أي لكن إذا اذا عندما حيث أيضا أيضًا فقط هناك لذلك وهي وهو التى كما بها به له لها منها فيها').split(/\s+/);
  var STOPWORDS = {};
  STOP_EN.forEach(function (w) { STOPWORDS[w] = 1; });
  STOP_AR.forEach(function (w) { STOPWORDS[normalizeTerm(w)] = 1; });
  var BOLD_TERM_RE = /\*\*([^*\n]{2,60}?)\*\*|__([^_\n]{2,60}?)__/g;

  function counterAdd(map, key) { map.set(key, (map.get(key) || 0) + 1); }
  function mostCommon(map) { var best = null, bc = -1; map.forEach(function (c, k) { if (c > bc) { best = k; bc = c; } }); return best; }

  function extractCandidates(doc, maxTerms) {
    var counts = new Map(), surfaces = new Map(), reasons = new Map();
    function note(surface, reason) {
      var key = normalizeTerm(surface);
      if (!key || STOPWORDS[key]) { return; }
      if (!surfaces.has(key)) { surfaces.set(key, new Map()); }
      counterAdd(surfaces.get(key), surface);
      if (!reasons.has(key)) { reasons.set(key, []); }
      if (reasons.get(key).indexOf(reason) === -1) { reasons.get(key).push(reason); }
    }
    doc.blocks.forEach(function (b) {
      if (b.kind === CODE || b.kind === HEADING) { return; }
      var p = plain(b), m;
      if (b.markup) {
        var re = new RegExp(BOLD_TERM_RE.source, 'g');
        while ((m = re.exec(b.text))) {
          var surface = (m[1] || m[2]).split(/\s+/).filter(Boolean).join(' ');
          if (surface.split(' ').length <= 6) { note(surface, 'emphasised in the source'); }
        }
      }
      words(p).forEach(function (word) {
        if (/\p{N}/u.test(word) || !/\p{L}/u.test(word)) { return; }
        counterAdd(counts, normalizeTerm(word));
        if (word.indexOf('-') !== -1 || word.indexOf("'") !== -1 || word.indexOf('’') !== -1) { return; }
        if (isAscii(word)) {
          if (isUpper(word) && word.length >= 2 && word.length <= 6) { note(word, 'acronym'); }
          else if (word.length >= 10 && !/(ly|ing|ed|ness)$/.test(word.toLowerCase())) { note(word, 'long word'); }
        } else if (isArabicChar(chars(word)[0])) {
          if (chars(arabicStem(word)).length >= 7) { note(word, 'long word'); }
        }
      });
    });
    var out = [];
    reasons.forEach(function (why, key) {
      var surface = mostCommon(surfaces.get(key));
      if (isAscii(surface) && surface.indexOf(' ') === -1 && !isUpper(surface)) { surface = surface.toLowerCase(); }
      var total = 0; surfaces.get(key).forEach(function (c) { total += c; });
      out.push({ term: surface, count: counts.get(key) || total, reasons: why });
    });
    out.sort(function (a, b) {
      var ea = a.reasons.indexOf('emphasised in the source') === -1 ? 1 : 0, eb = b.reasons.indexOf('emphasised in the source') === -1 ? 1 : 0;
      if (ea !== eb) { return ea - eb; }
      if (a.count !== b.count) { return b.count - a.count; }
      var na = normalizeTerm(a.term), nb = normalizeTerm(b.term);
      return na < nb ? -1 : (na > nb ? 1 : 0);
    });
    return out.slice(0, maxTerms);
  }

  function termRegex(escapedTerm, rawTerm) {
    if (!hasArabic(rawTerm)) { return escapedTerm; }
    var plainRe = ARABIC_PREFIX + escapedTerm;
    if (rawTermStartsAl(escapedTerm) && escapedTerm.length > 2) { return '(?:' + plainRe + '|[\\u0648\\u0641]?\\u0644\\u0644' + escapedTerm.slice(2) + ')'; }
    return plainRe;
  }
  function rawTermStartsAl(s) { return s.indexOf('ال') === 0; }
  function prefixVariants(word) {
    var out = [], max = Math.min(5, Math.max(word.length - 1, 0));
    for (var i = 0; i <= max; i++) { out.push(word.slice(i)); }
    var extra = out.filter(function (v) { return v.indexOf('لل') === 0 && v.length > 2; }).map(function (v) { return 'ال' + v.slice(2); });
    return out.concat(extra);
  }

  // Glossary: array of {term, definition, lessons, source}; helpers keyed by normalised term.
  function cleanGlossary(list) {
    var map = new Map();
    (list || []).forEach(function (g) {
      if (!g || typeof g.term !== 'string') { return; }
      var term = g.term.split(/\s+/).filter(Boolean).join(' ');
      if (!term) { return; }
      map.set(normalizeTerm(term), { term: term, definition: typeof g.definition === 'string' ? pyStrip(g.definition) : '', lessons: [], source: 'manual' });
    });
    return map;
  }
  function findInText(map, text) {
    var found = [], hay = text.toLowerCase();
    map.forEach(function (e) {
      var re = new RegExp('(?<![\\p{L}\\p{N}_])' + termRegex(reEsc(e.term.toLowerCase()), e.term) + '(?![\\p{L}\\p{N}_])', 'u');
      if (re.test(hay)) { found.push(e); }
    });
    return found;
  }
  function sortedEntries(map, lesson) {
    var items = Array.from(map.entries()).sort(function (a, b) { return a[0] < b[0] ? -1 : (a[0] > b[0] ? 1 : 0); }).map(function (x) { return x[1]; });
    return lesson === undefined ? items : items.filter(function (e) { return e.lessons.indexOf(lesson) !== -1; });
  }
  function buildPackGlossary(lesson, base) {
    var map = cleanGlossary(base);
    var name = lesson.title;
    findInText(map, lesson.document.title + '\n' + plainText(lesson.document)).forEach(function (e) { e.lessons.push(name); });
    lesson.analysis.candidate_terms.forEach(function (c) {
      var key = normalizeTerm(c.term);
      if (map.has(key)) { if (map.get(key).lessons.indexOf(name) === -1) { map.get(key).lessons.push(name); } }
      else { map.set(key, { term: c.term, definition: '', lessons: [name], source: 'candidate' }); }
    });
    return map;
  }

  // ---------------------------------------------------------------- analyzer
  var WPM = 200, LONG_SENT = 35;
  var METHOD_NOTE = "Heuristic estimate from sentence length and word length. It does not measure understanding, topic difficulty or any individual's reading ability.";
  function lettersOnly(w) { return chars(stripMarks(w)).filter(isAlpha).join(''); }
  function isLongWord(w) {
    var l = chars(lettersOnly(w)); if (!l.length) { return false; }
    return isArabicChar(l[0]) ? l.length >= 6 : l.length >= 7;
  }
  function classify(s) { return s < 30 ? 'easy' : (s < 55 ? 'moderate' : 'challenging'); }
  function measureComplexity(ws, sc) {
    if (!ws.length || sc <= 0) { return { score: 0, label: 'easy', avg_sentence_words: 0, avg_word_length: 0, long_word_ratio: 0 }; }
    var avg = ws.length / sc, lens = ws.map(function (w) { return chars(lettersOnly(w)).length; }).filter(function (x) { return x > 0; });
    var avgLen = lens.length ? lens.reduce(function (a, b) { return a + b; }, 0) / lens.length : 0;
    var ratio = ws.filter(isLongWord).length / ws.length;
    var score = 50 * Math.min(avg, 40) / 40 + 50 * Math.min(ratio, 0.4) / 0.4;
    return { score: score, label: classify(score), avg_sentence_words: avg, avg_word_length: avgLen, long_word_ratio: ratio };
  }
  function syllables(word) {
    word = word.toLowerCase().replace(/[^a-z]/g, ''); if (!word) { return 0; }
    var count = (word.match(/[aeiouy]+/g) || []).length;
    if (/e$/.test(word) && !/(le|ee)$/.test(word) && count > 1) { count--; }
    return Math.max(count, 1);
  }
  function flesch(ws, sc) {
    var latin = ws.filter(function (w) { return isAscii(w) && /^[A-Za-z]+$/.test(w); });
    if (!latin.length || sc <= 0) { return null; }
    var syl = latin.reduce(function (a, w) { return a + syllables(w); }, 0);
    return 206.835 - 1.015 * (ws.length / sc) - 84.6 * (syl / latin.length);
  }
  function sentencesOf(b) {
    if (b.kind === LIST) {
      var out = [];
      b.items.forEach(function (it) { var s = splitSentences(plain(Block(PARAGRAPH, it, { markup: b.markup }))); out = out.concat(s.length ? s : [it]); });
      return out;
    }
    return splitSentences(plain(b));
  }
  function preview(text, limit) {
    limit = limit || 70; var flat = text.split(/\s+/).filter(Boolean).join(' ');
    var c = chars(flat); return c.length <= limit ? flat : c.slice(0, limit - 1).join('').replace(/\s+$/, '') + '…';
  }
  function pyRound(x, nd) { var f = Math.pow(10, nd), y = x * f, r = Math.round(y); if (Math.abs(y - Math.trunc(y)) === 0.5) { r = 2 * Math.round(y / 2); } return r / f; }
  function r1(x) { return pyRound(x, 1); }
  function repeatedTerms(ws, limit) {
    var counter = new Map(), surfaces = new Map();
    ws.forEach(function (w) {
      if (/\p{N}/u.test(w)) { return; }
      var key = normalizeTerm(w); if (STOPWORDS[key]) { return; }
      var stem = isArabicChar(chars(w)[0]) ? arabicStem(w) : w;
      if (chars(lettersOnly(stem)).length < 4) { return; }
      counterAdd(counter, key);
      if (!surfaces.has(key)) { surfaces.set(key, new Map()); }
      counterAdd(surfaces.get(key), w);
    });
    var rows = [];
    counter.forEach(function (c, k) { if (c >= 3) { rows.push([mostCommon(surfaces.get(k)), c]); } });
    rows.sort(function (a, b) { if (a[1] !== b[1]) { return b[1] - a[1]; } var x = normalizeTerm(a[0]), y = normalizeTerm(b[0]); return x < y ? -1 : (x > y ? 1 : 0); });
    return rows.slice(0, limit).map(function (r) { return { term: isAscii(r[0]) && !isUpper(r[0]) ? r[0].toLowerCase() : r[0], count: r[1] }; });
  }
  function analyzeDocument(doc, o) {
    o = o || {};
    var language = o.language || 'auto', longPar = o.longParagraphWords || 120, maxCand = o.maxCandidates === undefined ? 30 : o.maxCandidates;
    if (['auto', 'en', 'ar'].indexOf(language) === -1) { throw new Error("language must be 'auto', 'en' or 'ar'"); }
    var body = doc.blocks.filter(function (b) { return b.kind === PARAGRAPH || b.kind === LIST; });
    var allText = [doc.title].concat(doc.blocks.filter(function (b) { return b.kind !== CODE; }).map(plain)).join('\n');
    var detected = detectLanguage(allText), langCode, direction;
    if (language === 'auto') { langCode = detected; direction = detectDirection(allText); } else { langCode = language; direction = language === 'ar' ? 'rtl' : 'ltr'; }
    var bodyWords = [], sentTotal = 0, longSent = 0, infos = [], paraCount = 0, listItems = 0;
    body.forEach(function (b) {
      var bw = words(plain(b)); bodyWords = bodyWords.concat(bw);
      var ss = sentencesOf(b); sentTotal += ss.length;
      longSent += ss.filter(function (s) { return words(plain(Block(PARAGRAPH, s, { markup: b.markup }))).length > LONG_SENT; }).length;
      if (b.kind === LIST) { listItems += b.items.length; return; }
      paraCount++;
      var cx = measureComplexity(bw, ss.length);
      infos.push({ paragraph: paraCount, words: bw.length, sentences: ss.length, avg_sentence_words: r1(cx.avg_sentence_words), complexity_score: r1(cx.score), complexity_label: cx.label, preview: preview(plain(b)), isLong: bw.length > longPar });
    });
    var headingWords = doc.blocks.filter(function (b) { return b.kind === HEADING; }).reduce(function (a, b) { return a + words(plain(b)).length; }, 0);
    var totalWords = bodyWords.length + headingWords;
    var depths = headingDepths(doc.blocks), outline = [];
    Object.keys(depths).map(Number).forEach(function (idx) {
      var count = 0;
      for (var k = idx + 1; k < doc.blocks.length; k++) { var f = doc.blocks[k]; if (f.kind === HEADING) { break; } if (f.kind !== CODE) { count += words(plain(f)).length; } }
      outline.push({ level: depths[idx][0], title: plain(doc.blocks[idx]), words: count, inferred: doc.blocks[idx].inferred });
    });
    var cx = measureComplexity(bodyWords, sentTotal), warnings = doc.warnings.slice();
    if (!outline.length) { warnings.push('no headings were found; the lesson is shown as a single flow of sections'); }
    if (detected === 'mixed') { warnings.push('the text mixes Arabic and non-Arabic letters; direction is set per paragraph'); }
    if (totalWords === 0) { warnings.push('no words were found in the lesson'); }
    var fre = langCode === 'en' ? flesch(bodyWords, sentTotal) : null;
    return {
      title: doc.title, language: langCode, direction: direction,
      statistics: { words: totalWords, sentences: sentTotal, paragraphs: paraCount, list_items: listItems, headings: outline.length,
        code_blocks: doc.blocks.filter(function (b) { return b.kind === CODE; }).length, characters: chars(allText).length,
        estimated_reading_minutes: totalWords ? Math.max(1, Math.ceil(totalWords / WPM)) : 0, reading_speed_assumed_wpm: WPM,
        avg_sentence_words: r1(cx.avg_sentence_words), long_sentences: longSent, long_sentence_threshold_words: LONG_SENT },
      complexity: { score: r1(cx.score), label: cx.label, avg_word_length: pyRound(cx.avg_word_length, 2), long_word_ratio: pyRound(cx.long_word_ratio, 3),
        flesch_reading_ease_english_only: fre === null ? null : r1(fre), method: METHOD_NOTE },
      long_paragraph_threshold_words: longPar,
      long_paragraphs: infos.filter(function (p) { return p.isLong; }).map(function (p) { var q = Object.assign({}, p); delete q.isLong; return q; }),
      outline: outline, repeated_terms: repeatedTerms(bodyWords, o.maxTerms || 10), candidate_terms: extractCandidates(doc, maxCand), warnings: warnings
    };
  }

  // ----------------------------------------------------------------- lesson
  function buildLesson(doc, o) {
    o = o || {};
    var language = o.language || 'auto';
    var analysis = analyzeDocument(doc, { language: language, maxCandidates: o.maxCandidates === undefined ? 30 : o.maxCandidates });
    var text = doc.title + '\n' + plainText(doc), pageLang, direction;
    if (language === 'auto') { pageLang = dominantLanguage(text); direction = detectDirection(text); } else { pageLang = language; direction = language === 'ar' ? 'rtl' : 'ltr'; }
    var sections = chunkDocument(doc, o.sectionSize || 300, pageLang === 'ar' ? 'مقدمة' : 'Introduction');
    return { document: doc, analysis: analysis, sections: sections, toc: buildToc(sections), language: pageLang, direction: direction, title: doc.title };
  }

  // ----------------------------------------------------------------- render
  var INLINE_SRC = '`(?<code>[^`]+)`|\\*\\*(?<bold>[^*]+?)\\*\\*|__(?<bold2>[^_]+?)__|(?<![\\p{L}\\p{N}_*])\\*(?<em>[^\\s*][^*]*?)\\*(?![\\p{L}\\p{N}_*])|!\\[(?<alt>[^\\]]*)\\]\\([^)]*\\)|\\[(?<label>[^\\]]+)\\]\\((?<url>https?://[^)\\s]+)\\)';
  function renderInline(text, markup) {
    if (!markup) { return esc(text); }
    var re = new RegExp(INLINE_SRC, 'gu'), out = [], pos = 0, m;
    while ((m = re.exec(text))) {
      out.push(esc(text.slice(pos, m.index)));
      var g = m.groups;
      if (g.code !== undefined) { out.push('<code>' + esc(g.code) + '</code>'); }
      else if (g.bold !== undefined || g.bold2 !== undefined) { out.push('<strong>' + esc(g.bold !== undefined ? g.bold : g.bold2) + '</strong>'); }
      else if (g.em !== undefined) { out.push('<em>' + esc(g.em) + '</em>'); }
      else if (g.alt !== undefined) { out.push(esc(g.alt)); }
      else { out.push('<a href="' + esc(g.url) + '" rel="noopener noreferrer">' + esc(g.label) + '</a>'); }
      pos = m.index + m[0].length;
    }
    out.push(esc(text.slice(pos)));
    return out.join('');
  }
  function Highlighter(entries) {
    this.byKey = new Map();
    entries.forEach(function (e) { if (e.definition) { this.byKey.set(normalizeTerm(e.term), e); } }, this);
    var terms = Array.from(this.byKey.values()).sort(function (a, b) { return chars(b.term).length - chars(a.term).length; });
    this.pattern = terms.length ? new RegExp('(?<![\\p{L}\\p{N}_])(?:' + terms.map(function (e) { return termRegex(reEsc(esc(e.term)), e.term); }).join('|') + ')(?![\\p{L}\\p{N}_])', 'giu') : null;
  }
  Highlighter.prototype.apply = function (html, seen, found) {
    if (!this.pattern) { return html; }
    var self = this, parts = html.split(/(<[^>]+>)/), skip = 0;
    for (var i = 0; i < parts.length; i++) {
      if (i % 2) {
        var tag = parts[i].toLowerCase();
        if (tag.indexOf('<code') === 0 || tag.indexOf('<a ') === 0) { skip++; } else if (tag.indexOf('</code') === 0 || tag.indexOf('</a') === 0) { skip = Math.max(0, skip - 1); }
      } else if (!skip) {
        parts[i] = parts[i].replace(this.pattern, function (match) {
          var key = '', entry = null, vs = prefixVariants(match);
          for (var k = 0; k < vs.length; k++) { key = normalizeTerm(unesc(vs[k])); entry = self.byKey.get(key) || null; if (entry) { break; } }
          if (!entry || seen.has(key)) { return match; }
          seen.add(key); found.push(entry);
          return '<span class="term">' + match + '</span>';
        });
      }
    }
    return parts.join('');
  };
  function dirAttrs(text, pageLang, pageDir) {
    var has = chars(text).some(isAlpha);
    var d = has ? detectDirection(text) : pageDir, l = has ? dominantLanguage(text) : pageLang;
    return ' dir="' + d + '"' + (l !== pageLang ? ' lang="' + l + '"' : '');
  }
  function fmt(t, v) { return t.replace(/\{(\w+)\}/g, function (_m, k) { return String(v[k]); }); }
  function renderBlock(block, lesson, hl, seen, found, S) {
    var pl = lesson.language, pd = lesson.direction;
    if (block.kind === CODE) { return '<pre tabindex="0" role="region" aria-label="' + esc(S.code) + '"><code>' + esc(block.text) + '</code></pre>'; }
    if (block.kind === LIST) {
      var tag = block.ordered ? 'ol' : 'ul', start = block.ordered && block.start !== 1 ? ' start="' + block.start + '"' : '', cls = block.ordered ? ' class="body-list"' : '';
      var items = block.items.map(function (it) { return '<li>' + hl.apply(renderInline(it, block.markup), seen, found) + '</li>'; }).join('');
      return '<' + tag + cls + start + dirAttrs(plain(block), pl, pd) + '>' + items + '</' + tag + '>';
    }
    return '<p' + dirAttrs(plain(block), pl, pd) + '>' + hl.apply(renderInline(block.text, block.markup), seen, found) + '</p>';
  }
  function renderSection(lesson, index, hl, S) {
    var section = lesson.sections[index], level = Math.min(section.depth + 1, 6), seen = new Set(), found = [];
    var body = section.blocks.map(function (b) { return renderBlock(b, lesson, hl, seen, found, S) + '\n'; }).join('');
    var part = '';
    if (section.parts > 1) { part = ' <span class="part-label">(' + esc(fmt(S.part, { i: section.part, n: section.parts })) + ')</span>'; }
    var parts = ['<section id="' + section.id + '" class="lesson-section" aria-labelledby="' + section.id + '-h">',
      '<h' + level + ' id="' + section.id + '-h" tabindex="-1"' + dirAttrs(section.title, lesson.language, lesson.direction) + '>' + esc(section.title) + part + '</h' + level + '>',
      body.replace(/\n+$/, '')];
    if (found.length) {
      var l2 = Math.min(level + 1, 6);
      parts.push('<div class="term-box" role="group" aria-labelledby="' + section.id + '-terms"><h' + l2 + ' id="' + section.id + '-terms">' + esc(S.key_terms) + '</h' + l2 + '><dl>' +
        found.map(function (e) { return '<dt dir="auto">' + esc(e.term) + '</dt><dd dir="auto">' + esc(e.definition) + '</dd>'; }).join('') + '</dl></div>');
    }
    var links = [];
    if (index > 0) { links.push('<a rel="prev" href="#' + lesson.sections[index - 1].id + '">&#x2190; ' + esc(S.prev) + '</a>'); }
    if (index + 1 < lesson.sections.length) { links.push('<a rel="next" href="#' + lesson.sections[index + 1].id + '">' + esc(S.next) + ' &#x2192;</a>'); }
    if (links.length) { parts.push('<nav class="section-nav" aria-label="' + esc(S.contents) + ' ' + (index + 1) + '">' + links.join('') + '</nav>'); }
    parts.push('</section>');
    return parts.filter(Boolean).join('\n');
  }
  function renderGlossarySection(lesson, gmap, S) {
    var all = sortedEntries(gmap, lesson.title), defined = all.filter(function (e) { return e.definition; }), undef = all.filter(function (e) { return !e.definition; });
    if (!defined.length && !undef.length) { return ''; }
    var parts = ['<section id="glossary" class="lesson-section glossary" aria-labelledby="glossary-h">', '<h2 id="glossary-h" tabindex="-1">' + esc(S.glossary) + '</h2>'];
    if (defined.length) { parts.push('<dl>' + defined.map(function (e) { return '<dt dir="auto">' + esc(e.term) + '</dt><dd dir="auto">' + esc(e.definition) + '</dd>'; }).join('') + '</dl>'); }
    if (undef.length) {
      parts.push('<h3 id="glossary-lookup">' + esc(S.lookup) + '</h3>');
      parts.push('<ul aria-labelledby="glossary-lookup">' + undef.map(function (e) { return '<li dir="auto">' + esc(e.term) + ' <span class="empty-def">(' + esc(S.no_def) + ')</span></li>'; }).join('') + '</ul>');
    }
    parts.push('</section>');
    return parts.join('\n');
  }
  function metaLine(lesson, S) {
    var r = lesson.analysis;
    return [fmt(S.words, { n: r.statistics.words }), fmt(S.minutes, { n: r.statistics.estimated_reading_minutes }), S.complexity + ': ' + S[r.complexity.label]].join(' · ');
  }
  function configJson(settings, lang, S) {
    var keys = ['progress', 'font_size_set', 'line_spacing_set', 'letter_spacing_set', 'theme_set', 'font_set', 'focus_on', 'focus_off', 'terms_on', 'terms_off', 'reset_done', 'font_in_use', 'font_fallback', 'listen', 'listen_pause', 'listen_resume', 'listen_stop', 'listen_unavailable', 'listen_on', 'listen_stopped', 'ruler_on', 'ruler_off', 'tashkeel_on', 'tashkeel_off', 'lines_on', 'lines_off', 'print_on', 'print_off'];
    var strings = {}; keys.forEach(function (k) { strings[k] = S[k]; });
    var payload = A.config; payload = JSON.parse(JSON.stringify(payload));
    payload.defaults.theme = settings.theme; payload.defaults.fontSize = settings.font_size; payload.defaults.lineSpacing = settings.line_spacing;
    payload.defaults.letterSpacing = settings.letter_spacing; payload.defaults.font = settings.font; payload.strings = strings;
    return JSON.stringify(payload).replace(/<\//g, '<\\/').replace(/<!--/g, '<\\!--');
  }
  function pyFloat(x) { return Number.isInteger(x) ? x.toFixed(1) : String(x); }
  function renderHtml(lesson, settings, gmap) {
    var S = A.strings[lesson.language === 'ar' ? 'ar' : 'en'];
    var hl = new Highlighter(sortedEntries(gmap));
    var sections = lesson.sections.map(function (_s, i) { return renderSection(lesson, i, hl, S); });
    var gloss = renderGlossarySection(lesson, gmap, S);
    var toc = lesson.toc.map(function (e) {
      var title = e.cont ? esc(fmt(S.part, { i: e.part, n: e.parts })) : esc(e.title);
      return '<li' + (e.cont ? ' class="cont"' : '') + ' style="--lvl:' + e.depth + '"><a href="#' + e.id + '"' + dirAttrs(e.title, lesson.language, lesson.direction) + '>' + title + '</a></li>';
    });
    if (gloss) { toc.push('<li style="--lvl:1"><a href="#glossary">' + esc(S.glossary) + '</a></li>'); }
    var hasAl = chars(lesson.title).some(isAlpha);
    var values = {
      LANG: lesson.language, DIR: lesson.direction, THEME: settings.theme, FONT: settings.font, VERSION: A.version, TITLE: esc(lesson.title),
      TITLE_DIR: hasAl ? detectDirection(lesson.title) : lesson.direction, CSS: A.css,
      SETTINGS_CSS: ':root { --fs: ' + settings.font_size + 'px; --lh: ' + pyFloat(settings.line_spacing) + '; --ls: ' + pyFloat(settings.letter_spacing) + 'em; }',
      SKIP: esc(S.skip), PROGRESS_ARIA: esc(S.progress_aria), META: esc(metaLine(lesson, S)), NOSCRIPT: esc(S.noscript),
      CONTROLS: A.controls[lesson.language === 'ar' ? 'ar' : 'en'], CONTENTS: esc(S.contents), TOC: toc.join('\n'),
      BODY: sections.concat(gloss ? [gloss] : []).join('\n'), FOOTER: esc(S.footer),
      CONFIG: configJson(settings, lesson.language, S), SCRIPT: A.js.replace(/<\/script/g, '<\\/script')
    };
    return A.template.replace(/\{\{([A-Z_]+)\}\}/g, function (_m, k) { if (!(k in values)) { throw new Error('template placeholder ' + k); } return values[k]; });
  }
  function textBlock(b) {
    if (b.kind === CODE) { return b.text.split(/\r?\n/).map(function (l) { return '    ' + l; }).join('\n'); }
    if (b.kind === LIST) { return b.items.map(function (it, k) { return (b.ordered ? (b.start + k) + '.' : '-') + ' ' + (b.markup ? stripInline(it, true) : it); }).join('\n'); }
    return b.markup ? stripInline(b.text, true) : b.text;
  }
  function renderText(lesson, gmap) {
    var S = A.strings[lesson.language === 'ar' ? 'ar' : 'en'];
    var lines = [lesson.title, '='.repeat(Math.max(3, Math.min(chars(lesson.title).length, 72))), '', metaLine(lesson, S), '', S.contents, '-'.repeat(chars(S.contents).length)];
    lesson.toc.forEach(function (e) { if (!e.cont) { lines.push('  '.repeat(e.depth - 1) + '- ' + e.title); } });
    lines.push('');
    lesson.sections.forEach(function (s) {
      lines.push('#'.repeat(Math.min(s.depth + 1, 6)) + ' ' + s.title + (s.parts > 1 ? ' (' + fmt(S.part, { i: s.part, n: s.parts }) + ')' : ''), '');
      s.blocks.forEach(function (b) { lines.push(textBlock(b), ''); });
    });
    var entries = sortedEntries(gmap, lesson.title);
    if (entries.length) {
      lines.push(S.glossary, '-'.repeat(chars(S.glossary).length), '');
      entries.forEach(function (e) { lines.push(e.term + ': ' + (e.definition || '(' + S.no_def + ')')); });
      lines.push('');
    }
    lines.push('[' + lesson.analysis.language + '] ' + METHOD_NOTE);
    return lines.join('\n').replace(/\n+$/, '') + '\n';
  }

  // ------------------------------------------------------------- public API
  var THEMES = ['auto', 'light', 'dark', 'high-contrast', 'cream', 'blue-tint'], FONTS = ['default', 'dyslexia', 'serif'];
  function settingsFrom(p) {
    var r = p.settings || {};
    var s = { theme: r.theme || 'auto', font: r.font || 'default', font_size: r.font_size === undefined ? 18 : Number(r.font_size), line_spacing: r.line_spacing === undefined ? 1.7 : Number(r.line_spacing), letter_spacing: r.letter_spacing === undefined ? 0 : Number(r.letter_spacing) };
    if (THEMES.indexOf(s.theme) === -1) { throw new Error('theme must be one of: ' + THEMES.join(', ')); }
    if (FONTS.indexOf(s.font) === -1) { throw new Error('font must be one of: ' + FONTS.join(', ')); }
    if (!(s.font_size >= 14 && s.font_size <= 32)) { throw new Error('font size must be between 14 and 32 px'); }
    if (!(s.line_spacing >= 1.2 && s.line_spacing <= 2.4)) { throw new Error('line spacing must be between 1.2 and 2.4'); }
    if (!(s.letter_spacing >= 0 && s.letter_spacing <= 0.2)) { throw new Error('letter spacing must be between 0.0 and 0.2 em'); }
    s.font_size = Math.trunc(s.font_size);
    return s;
  }
  function detectFormat(t) { return /^ {0,3}#{1,6}[ \t]+\S/m.test(t) ? 'markdown' : 'text'; }
  function documentFrom(p) {
    var text = typeof p.text === 'string' ? p.text : '', filename = p.filename || '', fmtName = p.format || 'auto', warnings = p.warnings || [];
    if (text.length > 1000000) { throw new Error('the text is too long (limit 1,000,000 characters)'); }
    if (fmtName === 'auto') { var lo = filename.toLowerCase(); fmtName = /\.(md|markdown)$/.test(lo) ? 'markdown' : (/\.txt$/.test(lo) ? 'text' : detectFormat(text)); }
    var stem = filename ? filename.replace(/\.[^.]*$/, '') : 'Untitled lesson';
    var doc = parseText(text, { source: filename || '<web>', fmt: fmtName, warnings: warnings, fallbackTitle: stem || 'Untitled lesson' });
    if (p.title && pyStrip(p.title)) { doc.title = pyStrip(p.title); doc.titleIsFallback = false; }
    return doc;
  }
  function lessonFrom(p) {
    var lang = p.language || 'auto'; if (['auto', 'en', 'ar'].indexOf(lang) === -1) { throw new Error('language must be auto, en or ar'); }
    return buildLesson(documentFrom(p), { sectionSize: p.section_size === undefined || p.section_size === '' ? 300 : parseInt(p.section_size, 10), language: lang, maxCandidates: p.max_terms || 30 });
  }
  function analyze(p) { var d = documentFrom(p); var r = analyzeDocument(d, { language: p.language || 'auto', maxCandidates: p.max_terms || 30 }); return { analysis: r, warnings: r.warnings }; }
  function process(p) {
    var lesson = lessonFrom(p), settings = settingsFrom(p), g = buildPackGlossary(lesson, p.glossary);
    return { html: renderHtml(lesson, settings, g), notes: renderText(lesson, g), analysis: lesson.analysis, warnings: lesson.analysis.warnings,
      language: lesson.language, direction: lesson.direction, sections: lesson.sections.length, title: lesson.title };
  }

  // -------------------------------------------------------------------- zip
  var CRC_TABLE = (function () { var t = [], c, n, k; for (n = 0; n < 256; n++) { c = n; for (k = 0; k < 8; k++) { c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1); } t[n] = c >>> 0; } return t; })();
  function crc32(bytes) { var c = 0xFFFFFFFF; for (var i = 0; i < bytes.length; i++) { c = CRC_TABLE[(c ^ bytes[i]) & 0xFF] ^ (c >>> 8); } return (c ^ 0xFFFFFFFF) >>> 0; }
  function utf8(s) { return new TextEncoder().encode(s); }
  /** files: [{name, data: Uint8Array|string}] -> Uint8Array (ZIP, stored). Entry order is kept (EPUB needs mimetype first). */
  function makeZip(files) {
    var chunks = [], central = [], offset = 0;
    function u16(v) { return [v & 255, (v >>> 8) & 255]; }
    function u32(v) { return [v & 255, (v >>> 8) & 255, (v >>> 16) & 255, (v >>> 24) & 255]; }
    files.forEach(function (f) {
      var name = utf8(f.name), data = typeof f.data === 'string' ? utf8(f.data) : f.data, crc = crc32(data);
      var header = [].concat(u32(0x04034b50), u16(20), u16(0x0800), u16(0), u16(0), u16(0x21), u32(crc), u32(data.length), u32(data.length), u16(name.length), u16(0));
      chunks.push(new Uint8Array(header), name, data);
      central.push({ name: name, crc: crc, size: data.length, offset: offset });
      offset += header.length + name.length + data.length;
    });
    var cdStart = offset, cdSize = 0;
    central.forEach(function (c) {
      var rec = [].concat(u32(0x02014b50), u16(20), u16(20), u16(0x0800), u16(0), u16(0), u16(0x21), u32(c.crc), u32(c.size), u32(c.size), u16(c.name.length), u16(0), u16(0), u16(0), u16(0), u32(0), u32(c.offset));
      chunks.push(new Uint8Array(rec), c.name); cdSize += rec.length + c.name.length;
    });
    chunks.push(new Uint8Array([].concat(u32(0x06054b50), u16(0), u16(0), u16(central.length), u16(central.length), u32(cdSize), u32(cdStart), u16(0))));
    var total = chunks.reduce(function (a, c) { return a + c.length; }, 0), out = new Uint8Array(total), pos = 0;
    chunks.forEach(function (c) { out.set(c, pos); pos += c.length; });
    return out;
  }

  // ------------------------------------------------------------------- epub
  function xmlSafe(s) { return s.replace(/<br>/g, '<br/>'); }
  function xhtml(lang, dir, title, body) {
    return '<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="' + lang + '" xml:lang="' + lang + '" dir="' + dir + '">\n<head><meta charset="utf-8"/><title>' + esc(title) + '</title><link rel="stylesheet" type="text/css" href="style.css"/></head>\n<body>\n' + body + '\n</body>\n</html>\n';
  }
  function uuidFrom(s) { // deterministic UUID-shaped id from the title (not RFC 4122 v5; any unique id is valid in EPUB)
    var h = [0, 0, 0, 0].map(function (_x, i) { var c = 0x811c9dc5 ^ i; chars(s).forEach(function (ch) { c = Math.imul(c ^ ch.codePointAt(0), 16777619) >>> 0; }); return c.toString(16).padStart(8, '0'); }).join('');
    return h.slice(0, 8) + '-' + h.slice(8, 12) + '-' + h.slice(12, 16) + '-' + h.slice(16, 20) + '-' + h.slice(20, 32);
  }
  function buildEpub(lesson, gmap) {
    var S = A.strings[lesson.language === 'ar' ? 'ar' : 'en'], hl = new Highlighter(sortedEntries(gmap)), lang = lesson.language, dir = lesson.direction, chapters = [];
    lesson.sections.forEach(function (section, i) {
      var level = Math.min(section.depth + 1, 6), seen = new Set(), found = [];
      var body = section.blocks.map(function (b) { return renderBlock(b, lesson, hl, seen, found, S); }).join('\n');
      var title = section.title + (section.parts > 1 ? ' (' + fmt(S.part, { i: section.part, n: section.parts }) + ')' : '');
      var terms = '';
      if (found.length) { var l2 = Math.min(level + 1, 6); terms = '<div class="term-box"><h' + l2 + '>' + esc(S.key_terms) + '</h' + l2 + '><dl>' + found.map(function (e) { return '<dt>' + esc(e.term) + '</dt><dd>' + esc(e.definition) + '</dd>'; }).join('') + '</dl></div>'; }
      chapters.push([('s' + String(i + 1).padStart(3, '0')) + '.xhtml', title, xhtml(lang, dir, title, xmlSafe('<h' + level + ' id="' + section.id + '">' + esc(title) + '</h' + level + '>\n' + body + '\n' + terms))]);
    });
    var defined = sortedEntries(gmap, lesson.title).filter(function (e) { return e.definition; });
    if (defined.length) { chapters.push(['glossary.xhtml', S.glossary, xhtml(lang, dir, S.glossary, '<h2 id="glossary">' + esc(S.glossary) + '</h2><dl>' + defined.map(function (e) { return '<dt>' + esc(e.term) + '</dt><dd>' + esc(e.definition) + '</dd>'; }).join('') + '</dl>')]); }
    var ident = 'urn:uuid:' + uuidFrom('accessforge:' + lesson.title);
    var nav = xhtml(lang, dir, S.contents, '<nav epub:type="toc" id="toc"><h1>' + esc(S.contents) + '</h1><ol>' + chapters.map(function (c) { return '<li><a href="' + c[0] + '">' + esc(c[1]) + '</a></li>'; }).join('') + '</ol></nav>');
    var manifest = chapters.map(function (c, i) { return '<item id="c' + i + '" href="' + c[0] + '" media-type="application/xhtml+xml"/>'; }).join('');
    var spine = chapters.map(function (_c, i) { return '<itemref idref="c' + i + '"/>'; }).join('');
    var opf = '<?xml version="1.0" encoding="utf-8"?>\n<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid" xml:lang="' + lang + '" dir="' + dir + '">\n<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="bookid">' + ident + '</dc:identifier><dc:title>' + esc(lesson.title) + '</dc:title><dc:language>' + lang + '</dc:language><dc:creator>AccessForge ' + A.version + '</dc:creator><meta property="dcterms:modified">2026-01-01T00:00:00Z</meta><meta property="schema:accessMode">textual</meta><meta property="schema:accessibilityFeature">readingOrder</meta><meta property="schema:accessibilityFeature">tableOfContents</meta><meta property="schema:accessibilityHazard">none</meta></metadata>\n<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/><item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/><item id="css" href="style.css" media-type="text/css"/>' + manifest + '</manifest>\n<spine toc="ncx"' + (dir === 'rtl' ? ' page-progression-direction="rtl"' : '') + '><itemref idref="nav"/>' + spine + '</spine>\n</package>\n';
    var ncx = '<?xml version="1.0" encoding="utf-8"?>\n<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1"><head><meta name="dtb:uid" content="' + ident + '"/></head><docTitle><text>' + esc(lesson.title) + '</text></docTitle><navMap>' + chapters.map(function (c, i) { return '<navPoint id="n' + i + '" playOrder="' + (i + 1) + '"><navLabel><text>' + esc(c[1]) + '</text></navLabel><content src="' + c[0] + '"/></navPoint>'; }).join('') + '</navMap></ncx>\n';
    var container = '<?xml version="1.0" encoding="utf-8"?>\n<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>\n';
    var css = 'body { line-height: 1.7; margin: 5%; }\nh1, h2, h3, h4, h5, h6 { line-height: 1.3; page-break-after: avoid; }\np { margin: 0 0 1em; text-align: start; }\npre { white-space: pre-wrap; direction: ltr; text-align: left; }\n.term { border-bottom: 1px dotted; }\n.term-box { border-inline-start: 0.3em solid; padding: 0 1em; margin: 1em 0; }\n.empty-def { font-style: italic; }\n';
    var files = [{ name: 'mimetype', data: 'application/epub+zip' }, { name: 'META-INF/container.xml', data: container }, { name: 'OEBPS/content.opf', data: opf }, { name: 'OEBPS/nav.xhtml', data: nav }, { name: 'OEBPS/toc.ncx', data: ncx }, { name: 'OEBPS/style.css', data: css }];
    chapters.forEach(function (c) { files.push({ name: 'OEBPS/' + c[0], data: c[2] }); });
    return makeZip(files);
  }
  function pack(p) {
    var lesson = lessonFrom(p), settings = settingsFrom(p), g = buildPackGlossary(lesson, p.glossary);
    var meta = { format: 'accessforge-lesson', generator: 'AccessForge ' + A.version + ' (web engine)', title: lesson.title, language: lesson.language, direction: lesson.direction, statistics: lesson.analysis.statistics, complexity: lesson.analysis.complexity, outline: lesson.analysis.outline, candidate_terms: lesson.analysis.candidate_terms, warnings: lesson.analysis.warnings };
    var gl = { format: 'accessforge-glossary', version: 1, entries: sortedEntries(g).map(function (e) { return { term: e.term, definition: e.definition, lessons: e.lessons, notes: '', source: e.source }; }) };
    var files = [{ name: 'lesson.html', data: renderHtml(lesson, settings, g) }, { name: 'notes.txt', data: renderText(lesson, g) }, { name: 'lesson.json', data: JSON.stringify(meta, null, 2) + '\n' }, { name: 'glossary.json', data: JSON.stringify(gl, null, 2) + '\n' }];
    if (p.epub) { files.push({ name: 'lesson.epub', data: buildEpub(lesson, g) }); }
    return makeZip(files);
  }
  function epub(p) { var lesson = lessonFrom(p); return buildEpub(lesson, buildPackGlossary(lesson, p.glossary)); }

  var API = { setAssets: function (a) { A = a; }, process: process, analyze: analyze, pack: pack, epub: epub, makeZip: makeZip, crc32: crc32,
    _internals: { parseText: parseText, splitSentences: splitSentences, normalizeTerm: normalizeTerm, words: words, buildLesson: buildLesson, detectDirection: detectDirection } };
  if (typeof module !== 'undefined' && module.exports) { module.exports = API; } else { root.AFEngine = API; }
})(typeof self !== 'undefined' ? self : this);
