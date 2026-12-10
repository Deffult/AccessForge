/* Minimal .docx reader for the static site (no libraries): ZIP via DecompressionStream, XML via DOMParser. */
(function (root) {
  'use strict';
  var NS = 'http://schemas.openxmlformats.org/wordprocessingml/2006/main';
  var MAX = 25 * 1024 * 1024;

  function u16(b, o) { return b[o] | (b[o + 1] << 8); }
  function u32(b, o) { return (b[o] | (b[o + 1] << 8) | (b[o + 2] << 16) | (b[o + 3] << 24)) >>> 0; }
  function inflateRaw(data) {
    var ds = new DecompressionStream('deflate-raw');
    var stream = new Blob([data]).stream().pipeThrough(ds);
    return new Response(stream).arrayBuffer().then(function (b) { return new Uint8Array(b); });
  }
  function readZip(bytes) {
    var eocd = -1, i;
    for (i = bytes.length - 22; i >= Math.max(0, bytes.length - 66000); i--) { if (u32(bytes, i) === 0x06054b50) { eocd = i; break; } }
    if (eocd < 0) { throw new Error('this is not a valid .docx file'); }
    var count = u16(bytes, eocd + 10), pos = u32(bytes, eocd + 16), entries = {};
    for (i = 0; i < count; i++) {
      if (u32(bytes, pos) !== 0x02014b50) { throw new Error('this is not a valid .docx file'); }
      var method = u16(bytes, pos + 10), csize = u32(bytes, pos + 20), usize = u32(bytes, pos + 24), nlen = u16(bytes, pos + 28), elen = u16(bytes, pos + 30), clen = u16(bytes, pos + 32), off = u32(bytes, pos + 42);
      var name = new TextDecoder().decode(bytes.subarray(pos + 46, pos + 46 + nlen));
      entries[name] = { method: method, csize: csize, usize: usize, off: off };
      pos += 46 + nlen + elen + clen;
    }
    return entries;
  }
  function readEntry(bytes, e) {
    if (e.usize > MAX) { return Promise.reject(new Error('the document is too large to read safely')); }
    var nlen = u16(bytes, e.off + 26), elen = u16(bytes, e.off + 28), start = e.off + 30 + nlen + elen, raw = bytes.subarray(start, start + e.csize);
    if (e.method === 0) { return Promise.resolve(raw); }
    if (e.method === 8) { return inflateRaw(raw); }
    return Promise.reject(new Error('unsupported compression in the .docx file'));
  }
  function text(bytes) { return new TextDecoder('utf-8').decode(bytes); }
  function kids(node, tag) { return Array.prototype.filter.call(node.childNodes, function (c) { return c.localName === tag && c.namespaceURI === NS; }); }
  function onFlag(props, tag) {
    if (!props) { return false; }
    var n = kids(props, tag)[0]; if (!n) { return false; }
    var v = n.getAttributeNS(NS, 'val'); return !(v && /^(0|false|off)$/i.test(v));
  }
  function inline(par) {
    var out = [];
    (function walk(node) {
      Array.prototype.forEach.call(node.childNodes, function (c) {
        if (c.namespaceURI !== NS) { return; }
        if (c.localName === 'r') {
          var t = Array.prototype.map.call(c.childNodes, function (x) { return x.localName === 't' ? x.textContent : (x.localName === 'tab' || x.localName === 'br' || x.localName === 'cr' ? ' ' : ''); }).join('');
          if (!t) { return; }
          var props = kids(c, 'rPr')[0], b = onFlag(props, 'b'), it = onFlag(props, 'i');
          if (t.trim() && (b || it)) { var lead = t.match(/^\s*/)[0], trail = t.match(/\s*$/)[0], mark = b ? '**' : '*'; t = lead + mark + t.trim() + mark + trail; }
          out.push(t);
        } else if (['hyperlink', 'ins', 'smartTag', 'sdt', 'sdtContent'].indexOf(c.localName) !== -1) { walk(c); }
      });
    })(par);
    return out.join('').replace(/[ \t]+/g, ' ').replace(/\*\*\s+\*\*/g, ' ').trim();
  }
  function toMarkdown(bytes) {
    var entries;
    try { entries = readZip(bytes); } catch (e) { return Promise.reject(e); }
    if (!entries['word/document.xml']) { return Promise.reject(new Error('this is not a Word document (word/document.xml is missing)')); }
    var parts = [readEntry(bytes, entries['word/document.xml']), entries['word/styles.xml'] ? readEntry(bytes, entries['word/styles.xml']) : Promise.resolve(null)];
    return Promise.all(parts).then(function (r) {
      var docXml = text(r[0]);
      if (/<!DOCTYPE|<!ENTITY/.test(docXml)) { throw new Error('the document contains unsupported XML declarations'); }
      var parser = new DOMParser(), doc = parser.parseFromString(docXml, 'application/xml');
      if (doc.getElementsByTagName('parsererror').length) { throw new Error('the document XML is damaged'); }
      var styles = {};
      if (r[1]) {
        var sd = parser.parseFromString(text(r[1]), 'application/xml');
        Array.prototype.forEach.call(sd.getElementsByTagNameNS(NS, 'style'), function (s) { var nm = kids(s, 'name')[0]; if (nm) { styles[s.getAttributeNS(NS, 'styleId')] = nm.getAttributeNS(NS, 'val'); } });
      }
      function styleOf(p) { var ppr = kids(p, 'pPr')[0], ps = ppr && kids(ppr, 'pStyle')[0]; if (!ps) { return ''; } var id = ps.getAttributeNS(NS, 'val'); return styles[id] || id; }
      var body = doc.getElementsByTagNameNS(NS, 'body')[0];
      if (!body) { throw new Error('the document has no body'); }
      var shift = Array.prototype.some.call(body.getElementsByTagNameNS(NS, 'p'), function (p) { return styleOf(p).toLowerCase() === 'title'; }) ? 1 : 0;
      var lines = [];
      function emit(block, tight) { if (lines.length && !(tight && lines[lines.length - 1].indexOf('- ') === 0 && block.indexOf('- ') === 0)) { lines.push(''); } lines.push(block); }
      Array.prototype.forEach.call(body.childNodes, function (c) {
        if (c.namespaceURI !== NS) { return; }
        if (c.localName === 'p') {
          var t = inline(c); if (!t) { return; }
          var style = styleOf(c), plain = t.replace(/\*\*/g, '').trim(), m = /^(?:heading|عنوان)\s*([1-6])$/i.exec(style.trim()), ppr = kids(c, 'pPr')[0];
          if (style.toLowerCase() === 'title') { emit('# ' + plain, true); }
          else if (m) { emit('#'.repeat(Math.min(6, parseInt(m[1], 10) + shift)) + ' ' + plain, true); }
          else if (ppr && kids(ppr, 'numPr')[0]) { emit('- ' + t, true); }
          else { emit(t, true); }
        } else if (c.localName === 'tbl') {
          var rows = [];
          Array.prototype.forEach.call(c.getElementsByTagNameNS(NS, 'tr'), function (tr) {
            var cells = kids(tr, 'tc').map(function (tc) { return Array.prototype.map.call(tc.getElementsByTagNameNS(NS, 'p'), inline).filter(Boolean).join(' '); });
            if (cells.some(Boolean)) { rows.push('| ' + cells.map(function (x) { return x.replace(/\|/g, '/'); }).join(' | ') + ' |'); }
          });
          if (rows.length) { emit(rows.join('\n')); }
        }
      });
      var md = lines.join('\n').trim();
      if (!md) { throw new Error('the Word document contains no text'); }
      return md + '\n';
    });
  }
  root.AFDocx = { toMarkdown: toMarkdown };
})(typeof self !== 'undefined' ? self : this);
