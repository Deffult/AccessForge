/* AccessForge web app. Talks only to the local server that served it. */
(function () {
  'use strict';

  var I18N = {
    ar: {
      skip: 'انتقل إلى المحتوى', tagline: 'حوّل أي درس إلى صفحة قراءة مريحة ومتاحة للجميع، دون إنترنت.',
      offline_badge: 'يعمل محليًا · بلا حسابات ولا ذكاء اصطناعي',
      step1: '١. أدخل الدرس', step2: '٢. النتيجة', try_sample: 'جرّب مثالًا:', sample_ar: 'درس بالعربية', sample_en: 'درس بالإنجليزية',
      drop: 'اسحب ملف .txt أو .md أو .docx هنا، أو اضغط لاختياره', paste: 'أو الصق نص الدرس هنا',
      title_opt: 'العنوان (اختياري)', language: 'اللغة', lang_auto: 'تلقائي', section_size: 'أقصى عدد كلمات في القسم',
      section_hint: 'أقسام أقصر تعني صفحات أخف على من يجدون صعوبة في النصوص الطويلة. لا يتغير أي كلام في النص.', clear: 'مسح',
      tab_preview: 'المعاينة', tab_insights: 'التحليل', tab_glossary: 'المسرد', tab_export: 'التصدير',
      look: 'مظهر الصفحة', theme: 'السمة', theme_auto: 'تلقائي', theme_light: 'فاتحة', theme_dark: 'داكنة', theme_hc: 'تباين عالٍ',
      font: 'الخط', font_default: 'الافتراضي', font_dyslexia: 'ملائم لعسر القراءة', font_serif: 'ذو زوائد', font_size: 'حجم الخط', line_spacing: 'تباعد الأسطر',
      open_tab: 'افتح في تبويب جديد', empty: 'ابدأ بلصق نص أو اختيار مثال، وستظهر الصفحة هنا فورًا.',
      working: 'جارٍ التحويل…', ready: 'جاهز', error: 'خطأ',
      meta: function (r) { return r.sections + ' قسمًا · ' + (r.language === 'ar' ? 'عربي' : 'إنجليزي') + ' · ' + (r.direction === 'rtl' ? 'من اليمين لليسار' : 'من اليسار لليمين'); },
      s_words: 'كلمة', s_sent: 'جملة', s_par: 'فقرة', s_min: 'دقيقة قراءة', s_avg: 'متوسط كلمات الجملة', s_long: 'جمل طويلة',
      difficulty: 'صعوبة القراءة (تقدير)', lbl_easy: 'سهلة', lbl_moderate: 'متوسطة', lbl_challenging: 'صعبة',
      long_par: 'فقرات طويلة قد تحتاج إلى تقسيم', long_none: 'لا توجد فقرات أطول من الحد.', words_n: function (n) { return n + ' كلمة'; },
      outline: 'هيكل الدرس', terms: 'مصطلحات قد تحتاج إلى تعريف', terms_hint: 'اقتراحات آلية بقواعد ظاهرة. التعريفات تكتبها أنت.',
      add_gloss: 'أضف للمسرد', inferred: '(عنوان مُستنتج)', times: function (n) { return '×' + n; },
      gloss_intro: 'المسرد يُحفظ في متصفحك فقط. تظهر تعريفاتك داخل الدرس عند أول ورود للمصطلح.',
      g_term: 'المصطلح', g_def: 'التعريف (بصياغتك)', g_add: 'إضافة', g_update: 'حفظ التعديل', cancel: 'إلغاء', g_search: 'ابحث في المسرد',
      g_export: 'تصدير JSON', g_import: 'استيراد JSON', g_edit: 'تعديل', g_del: 'حذف', g_empty: 'المسرد فارغ.', g_no_def: 'لا يوجد تعريف بعد',
      g_added: 'أُضيف إلى المسرد', g_deleted: 'حُذف المصطلح', g_imported: function (n) { return 'تم استيراد ' + n + ' مصطلحًا'; }, g_bad: 'ملف المسرد غير صالح',
      export_intro: 'كل الملفات تُنشأ على جهازك. افتح الصفحة في أي متصفح حتى بدون إنترنت.',
      dl_zip: 'حزمة الدراسة (ZIP)', dl_zip_d: 'الصفحة + الملاحظات + البيانات + المسرد',
      dl_html: 'صفحة الدرس (HTML)', dl_html_d: 'ملف واحد يعمل دون إنترنت', dl_txt: 'ملاحظات نصية (TXT)', dl_txt_d: 'نص مرتب وبسيط',
      dl_print: 'طباعة / PDF', dl_print_d: 'يفتح الصفحة لتطبعها أو تحفظها PDF', need_text: 'أدخل نصًا أولًا',
      footer: 'التقديرات والاقتراحات هنا قواعد إحصائية بسيطة وليست قياسًا للفهم، ولا تغني عن اختبار مع الطلاب أو مراجعة متخصصة لإمكانية الوصول. لا يتم إرسال أي نص خارج جهازك.',
      theme_cream: 'كريمية', theme_blue: 'أزرق فاتح', tab_review: 'المراجعة',
      review_intro: 'بطاقات من مصطلحاتك وتعريفاتك أنت. تتكرر البطاقات بفواصل متباعدة: ما تعرفه يعود لاحقًا، وما نسيته يعود قريبًا.',
      r_mode: 'السؤال', r_t2d: 'المصطلح ← التعريف', r_d2t: 'التعريف ← المصطلح', r_all: 'تمرّن على كل البطاقات الآن',
      r_show: 'أظهر الإجابة', r_again: 'لم أعرفها', r_good: 'عرفتها', r_reset: 'إعادة ضبط التقدم',
      r_label_t2d: 'ما تعريف هذا المصطلح؟', r_label_d2t: 'ما المصطلح الذي يطابق هذا التعريف؟',
      r_stats: function (due, total) { return 'مستحقة الآن: ' + due + ' من ' + total + ' بطاقة'; },
      r_none: 'لا توجد بطاقات بعد. أضف مصطلحات مع تعريفاتك في تبويب المسرد.',
      r_done: 'أحسنت! لا توجد بطاقات مستحقة الآن. عُد لاحقًا أو فعّل «تمرّن على كل البطاقات».',
      dl_epub: 'كتاب إلكتروني (EPUB)', dl_epub_d: 'يُفتح في تطبيقات القراءة ومعه قارئ الشاشة',
      file_err: 'تعذّرت قراءة الملف', too_big: 'الملف كبير جدًا (الحد 2 ميغابايت)'
    },
    en: {
      skip: 'Skip to content', tagline: 'Turn any lesson into a comfortable, accessible reading page. No internet needed.',
      offline_badge: 'Runs locally · no accounts · no AI models',
      step1: '1. Add your lesson', step2: '2. Result', try_sample: 'Try an example:', sample_ar: 'Arabic lesson', sample_en: 'English lesson',
      drop: 'Drop a .txt, .md or .docx file here, or click to choose one', paste: 'Or paste the lesson text here',
      title_opt: 'Title (optional)', language: 'Language', lang_auto: 'Automatic', section_size: 'Max words per section',
      section_hint: 'Shorter sections mean lighter pages for readers who struggle with long text. The wording is never changed.', clear: 'Clear',
      tab_preview: 'Preview', tab_insights: 'Insights', tab_glossary: 'Glossary', tab_export: 'Export',
      look: 'Page appearance', theme: 'Theme', theme_auto: 'Automatic', theme_light: 'Light', theme_dark: 'Dark', theme_hc: 'High contrast',
      font: 'Font', font_default: 'Default', font_dyslexia: 'Dyslexia-friendly', font_serif: 'Serif', font_size: 'Font size', line_spacing: 'Line spacing',
      open_tab: 'Open in a new tab', empty: 'Paste some text or pick an example and the page appears here instantly.',
      working: 'Converting…', ready: 'Ready', error: 'Error',
      meta: function (r) { return r.sections + ' sections · ' + (r.language === 'ar' ? 'Arabic' : 'English') + ' · ' + r.direction.toUpperCase(); },
      s_words: 'words', s_sent: 'sentences', s_par: 'paragraphs', s_min: 'min to read', s_avg: 'avg words per sentence', s_long: 'long sentences',
      difficulty: 'Reading difficulty (estimate)', lbl_easy: 'easy', lbl_moderate: 'moderate', lbl_challenging: 'challenging',
      long_par: 'Long paragraphs you may want to split', long_none: 'No paragraph is over the limit.', words_n: function (n) { return n + ' words'; },
      outline: 'Lesson outline', terms: 'Terms that may need a definition', terms_hint: 'Automatic suggestions from visible rules. You write the definitions.',
      add_gloss: 'Add to glossary', inferred: '(inferred heading)', times: function (n) { return '×' + n; },
      gloss_intro: 'Your glossary is saved in this browser only. Your definitions appear in the lesson at the first mention of each term.',
      g_term: 'Term', g_def: 'Definition (in your words)', g_add: 'Add', g_update: 'Save changes', cancel: 'Cancel', g_search: 'Search glossary',
      g_export: 'Export JSON', g_import: 'Import JSON', g_edit: 'Edit', g_del: 'Delete', g_empty: 'The glossary is empty.', g_no_def: 'No definition yet',
      g_added: 'Added to glossary', g_deleted: 'Term deleted', g_imported: function (n) { return 'Imported ' + n + ' term(s)'; }, g_bad: 'Invalid glossary file',
      export_intro: 'Every file is created on your device. Open the page in any browser, even offline.',
      dl_zip: 'Study pack (ZIP)', dl_zip_d: 'Page + notes + data + glossary',
      dl_html: 'Lesson page (HTML)', dl_html_d: 'One file that works offline', dl_txt: 'Plain-text notes (TXT)', dl_txt_d: 'Clean, simple text',
      dl_print: 'Print / PDF', dl_print_d: 'Opens the page so you can print or save as PDF', need_text: 'Enter some text first',
      footer: 'Estimates and suggestions here are simple statistical rules, not a measure of understanding, and do not replace testing with students or a specialist accessibility review. No text ever leaves your device.',
      theme_cream: 'Cream', theme_blue: 'Pale blue', tab_review: 'Review',
      review_intro: 'Flashcards made from your own terms and definitions. Cards come back at growing intervals: what you know returns later, what you missed returns soon.',
      r_mode: 'Question', r_t2d: 'Term \u2192 definition', r_d2t: 'Definition \u2192 term', r_all: 'Practice all cards now',
      r_show: 'Show answer', r_again: 'I missed it', r_good: 'I knew it', r_reset: 'Reset progress',
      r_label_t2d: 'What does this term mean?', r_label_d2t: 'Which term matches this definition?',
      r_stats: function (due, total) { return 'Due now: ' + due + ' of ' + total + ' card(s)'; },
      r_none: 'No cards yet. Add terms with your own definitions in the Glossary tab.',
      r_done: 'Well done! Nothing is due right now. Come back later or tick "Practice all cards now".',
      dl_epub: 'E-book (EPUB)', dl_epub_d: 'Opens in reading apps and works with screen readers',
      file_err: 'Could not read that file', too_big: 'That file is too large (limit 2 MB)'
    }
  };

  var SAMPLES = {
    ar: { title: 'دورة الماء في الطبيعة', text: '# دورة الماء في الطبيعة\n\nالماء لا يفنى ولا يختفي، بل ينتقل باستمرار بين البحار والهواء واليابسة. تسمى هذه الرحلة الطويلة **دورة الماء**.\n\n## التبخر\n\nعندما تسخن الشمس سطح البحر يتحول جزء من الماء إلى بخار غير مرئي ويرتفع إلى الأعلى. يحدث **التبخر** أيضًا من الأنهار والبحيرات ومن أوراق النباتات.\n\n## التكاثف\n\nكلما ارتفع بخار الماء بردت الطبقات التي يصل إليها، فيتحول البخار إلى قطرات صغيرة جدًا. تتجمع هذه القطرات معًا فتكوّن **الغيوم**. تسمى هذه الخطوة **التكاثف**.\n\n## الهطول\n\nعندما تصبح القطرات ثقيلة تسقط على الأرض على شكل مطر، أو ثلج، أو برد بحسب درجة الحرارة.\n\n## الجريان والتجمع\n\nيجري جزء من ماء المطر فوق سطح الأرض نحو الأنهار والبحار، ويتسرب جزء آخر إلى باطن الأرض فيصبح **ماءً جوفيًا**. ثم تبدأ الدورة من جديد.\n\n## نقاط للتذكر\n\n- الدورة مستمرة ولا تتوقف.\n- الشمس هي مصدر الطاقة الذي يحرك الدورة.\n- التبخر والتكاثف والهطول ثلاث خطوات رئيسية.\n' },
    en: { title: 'How Plants Make Food', text: '# How Plants Make Food\n\nPlants do not eat the way animals do. They make their own food using light, water and air, in a process called **photosynthesis**.\n\n## What a plant needs\n\nA plant needs three things: sunlight, water from the soil, and **carbon dioxide** from the air. Leaves are the main factory. They contain a green pigment called **chlorophyll** that captures energy from sunlight.\n\n## The process step by step\n\nFirst, roots pull water up through the stem. Next, tiny pores called **stomata** open on the leaves and let carbon dioxide in. Then chlorophyll uses light energy to combine water and carbon dioxide into **glucose**, a sugar the plant uses for energy and growth. Finally, oxygen is released into the air as a by-product.\n\n## Key points to remember\n\n- Plants make glucose; they do not take it from the soil.\n- Light is the energy source.\n- Oxygen is released through the stomata.\n' }
  };

  function $(id) { return document.getElementById(id); }
  var lang = 'ar';
  try {
    var saved = window.localStorage.getItem('accessforge.web.lang');
    lang = saved === 'en' || saved === 'ar' ? saved : ((navigator.language || '').toLowerCase().indexOf('ar') === 0 ? 'ar' : 'en');
  } catch (e) { lang = (navigator.language || '').toLowerCase().indexOf('ar') === 0 ? 'ar' : 'en'; }
  function T(k) { return I18N[lang][k]; }
  var AR_PHRASES = {
    'emphasised in the source': 'مُبرَز في النص', 'acronym': 'اختصار', 'long word': 'كلمة طويلة',
    "Heuristic estimate from sentence length and word length. It does not measure understanding, topic difficulty or any individual's reading ability.": 'تقدير إحصائي من طول الجمل وطول الكلمات. لا يقيس الفهم ولا صعوبة الموضوع ولا قدرة أي قارئ.',
    'no headings were found; the lesson is shown as a single flow of sections': 'لم تُوجد عناوين؛ يُعرض الدرس كأقسام متتابعة.',
    'the text mixes Arabic and non-Arabic letters; direction is set per paragraph': 'النص يخلط الحروف العربية وغيرها؛ يُحدَّد اتجاه كل فقرة على حدة.',
    'no words were found in the lesson': 'لم تُوجد كلمات في الدرس.',
    'the lesson contains headings but no body text': 'يحتوي الدرس على عناوين فقط دون نص.'
  };
  function tr(text) { return lang === 'ar' && AR_PHRASES[text] ? AR_PHRASES[text] : text; }

  function applyLang() {
    document.documentElement.lang = lang;
    document.documentElement.dir = lang === 'ar' ? 'rtl' : 'ltr';
    $('lang-toggle').textContent = lang === 'ar' ? 'EN' : 'عربي';
    document.title = 'AccessForge · ' + (lang === 'ar' ? 'أدوات قراءة متاحة للجميع' : 'accessible reading toolkit');
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n]'), function (n) { var v = T(n.getAttribute('data-i18n')); if (typeof v === 'string') { n.textContent = v; } });
    Array.prototype.forEach.call(document.querySelectorAll('[data-i18n-ph]'), function (n) { n.setAttribute('placeholder', T(n.getAttribute('data-i18n-ph'))); });
    $('preview').setAttribute('title', lang === 'ar' ? 'معاينة الدرس' : 'Lesson preview');
    renderGlossary(); renderInsights(); updateMeta(); if (typeof renderReview === 'function') { renderReview(); }
  }

  // ----- state -------------------------------------------------------------
  var last = null;            // last successful /api/process result
  var seq = 0, timer = null;
  var glossary = [];
  try { glossary = JSON.parse(window.localStorage.getItem('accessforge.web.glossary.v1') || '[]'); if (!Array.isArray(glossary)) { glossary = []; } } catch (e) { glossary = []; }
  function saveGlossary() { try { window.localStorage.setItem('accessforge.web.glossary.v1', JSON.stringify(glossary)); } catch (e) { /* ignore */ } }

  function status(msg, cls) { var s = $('status'); s.textContent = msg || ''; s.className = 'muted' + (cls ? ' ' + cls : ''); }

  function payload() {
    return {
      text: $('input').value, title: $('title').value, language: $('language').value,
      section_size: parseInt($('section').value, 10),
      settings: { theme: $('theme').value, font: $('font').value, font_size: parseInt($('fsize').value, 10), line_spacing: parseFloat($('lspace').value) },
      glossary: glossary.filter(function (g) { return g.term; }).map(function (g) { return { term: g.term, definition: g.definition || '' }; })
    };
  }

  var STATIC = !!(window.AF_STATIC && window.AFEngine);
  var currentUrl = null;
  function callJson(path, body) {
    if (STATIC) {
      try { return Promise.resolve({ ok: true, j: path === '/api/analyze' ? window.AFEngine.analyze(body) : window.AFEngine.process(body) }); }
      catch (e) { return Promise.resolve({ ok: false, j: { error: String(e.message || e) } }); }
    }
    return post(path, body).then(function (res) { return res.json().then(function (j) { return { ok: res.ok, j: j }; }); });
  }
  function callBinary(kind, body) {
    if (STATIC) { try { return Promise.resolve(new Blob([kind === 'epub' ? window.AFEngine.epub(body) : window.AFEngine.pack(body)], { type: kind === 'epub' ? 'application/epub+zip' : 'application/zip' })); } catch (e) { return Promise.reject(e); } }
    return post(kind === 'epub' ? '/api/epub' : '/api/pack', body).then(function (r) { if (!r.ok) { throw new Error('failed'); } return r.blob(); });
  }
  function pageUrl(j) {
    if (!STATIC) { return j.preview_url; }
    if (currentUrl) { URL.revokeObjectURL(currentUrl); }
    currentUrl = URL.createObjectURL(new Blob([j.html], { type: 'text/html;charset=utf-8' }));
    return currentUrl;
  }
  function post(url, body) {
    return fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  }

  function schedule() { window.clearTimeout(timer); timer = window.setTimeout(run, 450); }

  function run() {
    var text = $('input').value;
    if (!text.trim()) { last = null; showEmpty(); status(''); renderInsights(); return; }
    var mine = ++seq;
    status(T('working'));
    callJson('/api/process', payload())
      .then(function (r) {
        if (mine !== seq) { return; }
        if (!r.ok) { status(T('error') + ': ' + (r.j.error || ''), 'bad'); return; }
        last = r.j;
        last.page_url = pageUrl(r.j);
        var frame = $('preview');
        if (STATIC) { frame.srcdoc = r.j.html; } else { frame.src = last.page_url; }
        frame.hidden = false; $('empty').hidden = true;
        var open = $('open-tab'); open.href = last.page_url; open.hidden = false;
        status(T('ready'), 'ok'); updateMeta(); renderInsights();
      }).catch(function () { if (mine === seq) { status(T('error'), 'bad'); } });
  }
  function showEmpty() { $('preview').hidden = true; $('empty').hidden = false; $('open-tab').hidden = true; $('preview-meta').textContent = ''; }
  function updateMeta() { $('preview-meta').textContent = last ? T('meta')(last) : ''; }

  // ----- inputs ------------------------------------------------------------
  ['input', 'title', 'language'].forEach(function (id) { $(id).addEventListener('input', schedule); });
  $('language').addEventListener('change', schedule);
  $('section').addEventListener('input', function () { $('section-out').textContent = $('section').value; schedule(); });
  ['theme', 'font'].forEach(function (id) { $(id).addEventListener('change', schedule); });
  $('fsize').addEventListener('input', function () { $('fsize-out').textContent = $('fsize').value; schedule(); });
  $('lspace').addEventListener('input', function () { $('lspace-out').textContent = parseFloat($('lspace').value).toFixed(1); schedule(); });
  $('clear').addEventListener('click', function () { $('input').value = ''; $('title').value = ''; $('file').value = ''; run(); $('input').focus(); });
  $('sample-ar').addEventListener('click', function () { loadSample('ar'); });
  $('sample-en').addEventListener('click', function () { loadSample('en'); });
  function loadSample(k) { $('input').value = SAMPLES[k].text; $('title').value = ''; $('language').value = 'auto'; run(); }
  $('lang-toggle').addEventListener('click', function () {
    lang = lang === 'ar' ? 'en' : 'ar';
    try { window.localStorage.setItem('accessforge.web.lang', lang); } catch (e) { /* ignore */ }
    applyLang();
  });

  // file upload (raw bytes so Arabic encodings such as cp1256 are detected by the server)
  var uploadName = '';
  function handleFile(file) {
    if (!file) { return; }
    if (file.size > 2 * 1024 * 1024) { status(T('too_big'), 'bad'); return; }
    var reader = new FileReader();
    reader.onerror = function () { status(T('file_err'), 'bad'); };
    reader.onload = function () {
      var bytes = new Uint8Array(reader.result);
      var job = STATIC ? extractLocal(bytes, file.name) : post('/api/extract', { content_b64: toBase64(bytes), filename: file.name }).then(function (r) { return r.json(); });
      job.then(function (j) {
        if (j.error) { status(T('error') + ': ' + j.error, 'bad'); return; }
        $('input').value = j.text; $('title').value = '';
        $('language').value = 'auto';
        run();
      }).catch(function () { status(T('file_err'), 'bad'); });
    };
    reader.readAsArrayBuffer(file);
  }
  // Static mode: decode in the browser (UTF-8, Windows-1256 fallback for older Arabic files, .docx via DecompressionStream)
  function extractLocal(bytes, name) {
    if (/\.docx$/i.test(name)) {
      return window.AFDocx.toMarkdown(bytes).then(function (text) { return { text: text }; }, function (e) { return { error: String(e.message || e) }; });
    }
    var text;
    try { text = new TextDecoder('utf-8', { fatal: true }).decode(bytes); }
    catch (e) {
      var guess = new TextDecoder('windows-1256').decode(bytes), ar = (guess.match(/[\u0600-\u06ff]/g) || []).length, letters = (guess.match(/\p{L}/gu) || []).length || 1;
      if (ar / letters < 0.6) { return Promise.resolve({ error: name + ': not valid UTF-8 text' }); }
      text = guess;
    }
    if (text.indexOf('\u0000') !== -1) { return Promise.resolve({ error: name + ': file looks binary' }); }
    return Promise.resolve({ text: text.replace(/^\uFEFF/, '') });
  }
  function toBase64(bytes) { var s = '', i, chunk = 0x8000; for (i = 0; i < bytes.length; i += chunk) { s += String.fromCharCode.apply(null, bytes.subarray(i, i + chunk)); } return window.btoa(s); }
  $('file').addEventListener('change', function () { handleFile($('file').files[0]); });
  var drop = $('drop');
  ['dragenter', 'dragover'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add('over'); }); });
  ['dragleave', 'drop'].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove('over'); }); });
  drop.addEventListener('drop', function (e) { handleFile(e.dataTransfer && e.dataTransfer.files[0]); });

  // ----- tabs ----------------------------------------------------------------
  var tabs = Array.prototype.slice.call(document.querySelectorAll('[role="tab"]'));
  function selectTab(tab, focus) {
    tabs.forEach(function (t) {
      var on = t === tab;
      t.setAttribute('aria-selected', on ? 'true' : 'false'); t.tabIndex = on ? 0 : -1;
      $(t.getAttribute('aria-controls')).hidden = !on;
    });
    if (focus) { tab.focus(); }
  }
  tabs.forEach(function (t, i) {
    t.addEventListener('click', function () { selectTab(t, false); });
    t.addEventListener('keydown', function (e) {
      var rtl = document.documentElement.dir === 'rtl', n = tabs.length, j = null;
      if (e.key === 'ArrowRight') { j = (i + (rtl ? -1 : 1) + n) % n; }
      else if (e.key === 'ArrowLeft') { j = (i + (rtl ? 1 : -1) + n) % n; }
      else if (e.key === 'Home') { j = 0; } else if (e.key === 'End') { j = n - 1; }
      if (j !== null) { e.preventDefault(); selectTab(tabs[j], true); }
    });
  });

  // ----- insights ----------------------------------------------------------------
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) { n.className = cls; } if (text !== undefined) { n.textContent = text; } return n; }
  function renderInsights() {
    var box = $('insights'); box.textContent = '';
    if (!last) { box.appendChild(el('p', 'muted', T('empty'))); return; }
    var a = last.analysis, st = a.statistics, cx = a.complexity;
    var stats = el('div', 'stats');
    [[st.words, 's_words'], [st.sentences, 's_sent'], [st.paragraphs, 's_par'], [st.estimated_reading_minutes, 's_min'], [st.avg_sentence_words, 's_avg'], [st.long_sentences, 's_long']].forEach(function (p) {
      var c = el('div', 'stat'); c.appendChild(el('b', '', String(p[0]))); c.appendChild(el('span', '', T(p[1]))); stats.appendChild(c);
    });
    box.appendChild(stats);

    box.appendChild(el('h3', 'panel-h', T('difficulty') + ': ' + T('lbl_' + cx.label) + ' (' + Math.round(cx.score) + '/100)'));
    var meter = el('div', 'meter'); meter.setAttribute('role', 'meter'); meter.setAttribute('aria-valuemin', '0'); meter.setAttribute('aria-valuemax', '100'); meter.setAttribute('aria-valuenow', String(Math.round(cx.score))); meter.setAttribute('aria-label', T('difficulty'));
    var fill = el('i'); fill.style.width = Math.max(2, Math.min(100, cx.score)) + '%'; meter.appendChild(fill); box.appendChild(meter);
    box.appendChild(el('p', 'note', tr(cx.method)));

    (a.warnings || []).forEach(function (w) { box.appendChild(el('p', 'warn', tr(w))); });

    box.appendChild(el('h3', 'panel-h', T('long_par')));
    if (!a.long_paragraphs.length) { box.appendChild(el('p', 'muted', T('long_none'))); }
    else {
      var ul = el('ul', 'list');
      a.long_paragraphs.forEach(function (p) {
        var li = el('li'); var t = el('div', 't'); t.appendChild(el('span', '', p.preview)); t.lastChild.setAttribute('dir', 'auto');
        t.appendChild(el('small', '', T('words_n')(p.words))); li.appendChild(t); ul.appendChild(li);
      });
      box.appendChild(ul);
    }

    box.appendChild(el('h3', 'panel-h', T('terms')));
    box.appendChild(el('p', 'hint', T('terms_hint')));
    var tl = el('ul', 'list');
    a.candidate_terms.slice(0, 15).forEach(function (c) {
      var li = el('li'); var t = el('div', 't'); var name = el('strong', '', c.term); name.setAttribute('dir', 'auto'); t.appendChild(name);
      t.appendChild(el('small', '', T('times')(c.count) + ' · ' + c.reasons.map(tr).join('، ')));
      li.appendChild(t);
      var have = glossary.some(function (g) { return g.term.toLowerCase() === c.term.toLowerCase(); });
      if (!have) { var b = el('button', 'btn', T('add_gloss')); b.type = 'button'; b.addEventListener('click', function () { prefillGlossary(c.term); }); li.appendChild(b); }
      tl.appendChild(li);
    });
    box.appendChild(tl);

    box.appendChild(el('h3', 'panel-h', T('outline')));
    var ol = el('ul', 'list outline');
    a.outline.forEach(function (o) {
      var li = el('li'); li.style.paddingInlineStart = ((o.level - 1) * 1.1) + 'rem';
      var s = el('span', '', o.title + ' · ' + T('words_n')(o.words) + (o.inferred ? ' ' + T('inferred') : '')); s.setAttribute('dir', 'auto'); li.appendChild(s); ol.appendChild(li);
    });
    box.appendChild(ol);
  }

  // ----- glossary ----------------------------------------------------------------
  var editing = -1;
  function renderGlossary() {
    var list = $('g-list'); list.textContent = '';
    var q = $('g-search').value.trim().toLowerCase();
    var shown = glossary.map(function (g, i) { return { g: g, i: i }; }).filter(function (x) { return !q || x.g.term.toLowerCase().indexOf(q) !== -1 || (x.g.definition || '').toLowerCase().indexOf(q) !== -1; });
    if (!shown.length) { list.appendChild(el('li', '', T('g_empty'))); return; }
    shown.forEach(function (x) {
      var li = el('li'); var tx = el('div', 'tx');
      var tm = el('div', 'tm', x.g.term); tm.setAttribute('dir', 'auto'); tx.appendChild(tm);
      var d = el('div', x.g.definition ? '' : 'muted', x.g.definition || T('g_no_def')); d.setAttribute('dir', 'auto'); tx.appendChild(d); li.appendChild(tx);
      var acts = el('div', 'acts');
      var e = el('button', 'btn', T('g_edit')); e.type = 'button'; e.addEventListener('click', function () { startEdit(x.i); });
      var del = el('button', 'btn', T('g_del')); del.type = 'button'; del.addEventListener('click', function () { glossary.splice(x.i, 1); saveGlossary(); renderGlossary(); renderInsights(); schedule(); status(T('g_deleted')); });
      acts.appendChild(e); acts.appendChild(del); li.appendChild(acts); list.appendChild(li);
    });
  }
  function startEdit(i) { editing = i; $('g-term').value = glossary[i].term; $('g-def').value = glossary[i].definition || ''; $('g-save').textContent = T('g_update'); $('g-cancel').hidden = false; $('g-def').focus(); }
  function resetForm() { editing = -1; $('gloss-form').reset(); $('g-save').textContent = T('g_add'); $('g-cancel').hidden = true; }
  function prefillGlossary(term) { selectTab($('tab-glossary'), false); resetForm(); $('g-term').value = term; $('g-def').focus(); }
  $('g-cancel').addEventListener('click', resetForm);
  $('g-search').addEventListener('input', renderGlossary);
  $('gloss-form').addEventListener('submit', function (e) {
    e.preventDefault();
    var term = $('g-term').value.trim(), def = $('g-def').value.trim();
    if (!term) { return; }
    if (editing >= 0) { glossary[editing] = { term: term, definition: def }; }
    else {
      var at = glossary.findIndex(function (g) { return g.term.toLowerCase() === term.toLowerCase(); });
      if (at >= 0) { glossary[at] = { term: term, definition: def }; } else { glossary.push({ term: term, definition: def }); }
    }
    saveGlossary(); resetForm(); renderGlossary(); renderInsights(); schedule(); status(T('g_added'), 'ok');
  });
  function download(name, blob) {
    var url = URL.createObjectURL(blob), a = document.createElement('a');
    a.href = url; a.download = name; document.body.appendChild(a); a.click(); a.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 2000);
  }
  $('g-export').addEventListener('click', function () {
    var data = { format: 'accessforge-glossary', version: 1, entries: glossary.map(function (g) { return { term: g.term, definition: g.definition || '', lessons: [], notes: '', source: 'manual' }; }) };
    download('glossary.json', new Blob([JSON.stringify(data, null, 2)], { type: 'application/json' }));
  });
  $('g-import').addEventListener('change', function () {
    var f = $('g-import').files[0]; if (!f) { return; }
    var r = new FileReader();
    r.onload = function () {
      try {
        var j = JSON.parse(r.result), entries = Array.isArray(j) ? j : j.entries, n = 0;
        if (!Array.isArray(entries)) { throw new Error('bad'); }
        entries.forEach(function (x) {
          if (!x || typeof x.term !== 'string' || !x.term.trim()) { return; }
          var d = typeof x.definition === 'string' ? x.definition : '';
          var at = glossary.findIndex(function (g) { return g.term.toLowerCase() === x.term.trim().toLowerCase(); });
          if (at >= 0) { glossary[at] = { term: x.term.trim(), definition: d }; } else { glossary.push({ term: x.term.trim(), definition: d }); }
          n++;
        });
        saveGlossary(); renderGlossary(); renderInsights(); schedule(); status(T('g_imported')(n), 'ok');
      } catch (e) { status(T('g_bad'), 'bad'); }
      $('g-import').value = '';
    };
    r.readAsText(f);
  });

  // ----- export ------------------------------------------------------------------
  function needText() { if (!last) { status(T('need_text'), 'bad'); return true; } return false; }
  $('dl-zip').addEventListener('click', function () {
    if (needText()) { return; }
    var body = payload(); body.epub = true;
    callBinary('pack', body).then(function (b) { download('accessforge-study-pack.zip', b); });
  });
  $('dl-epub').addEventListener('click', function () {
    if (needText()) { return; }
    callBinary('epub', payload()).then(function (b) { download('lesson.epub', b); });
  });
  $('dl-html').addEventListener('click', function () {
    if (needText()) { return; }
    fetch(last.page_url).then(function (r) { return r.blob(); }).then(function (b) { download('lesson.html', b); });
  });
  $('dl-txt').addEventListener('click', function () {
    if (needText()) { return; }
    download('notes.txt', new Blob([last.notes], { type: 'text/plain;charset=utf-8' }));
  });
  $('dl-print').addEventListener('click', function () { if (needText()) { return; } window.open(last.page_url, '_blank', 'noopener'); });

  // ----- review (Leitner boxes, stored only in this browser) ----------------------------
  var INTERVALS_DAYS = [0, 1, 3, 7, 16], DAY = 86400000;
  var progress = {};
  try { progress = JSON.parse(window.localStorage.getItem('accessforge.web.review.v1') || '{}') || {}; } catch (e) { progress = {}; }
  function saveProgress() { try { window.localStorage.setItem('accessforge.web.review.v1', JSON.stringify(progress)); } catch (e) { /* ignore */ } }
  function keyOf(g) { return g.term.trim().toLowerCase(); }
  function cards() { return glossary.filter(function (g) { return g.term && g.definition; }); }
  function stateOf(g) { return progress[keyOf(g)] || { box: 0, due: 0 }; }
  var currentCard = null, revealed = false;
  function dueCards() {
    var now = Date.now(), all = $('r-all').checked;
    return cards().filter(function (g) { return all || stateOf(g).due <= now; }).sort(function (a, b) { return stateOf(a).due - stateOf(b).due; });
  }
  function renderReview() {
    var all = cards(), due = dueCards();
    var stats = $('r-stats'), card = $('r-card'), empty = $('r-empty');
    stats.textContent = all.length ? T('r_stats')(dueCards().length, all.length) : '';
    revealed = false;
    if (!all.length) { card.hidden = true; empty.hidden = false; empty.textContent = T('r_none'); currentCard = null; return; }
    if (!due.length) { card.hidden = true; empty.hidden = false; empty.textContent = T('r_done'); currentCard = null; return; }
    empty.hidden = true; card.hidden = false;
    currentCard = due[0];
    var t2d = $('r-mode').value === 't2d';
    $('r-label').textContent = T(t2d ? 'r_label_t2d' : 'r_label_d2t');
    $('r-front').textContent = t2d ? currentCard.term : currentCard.definition;
    $('r-back').textContent = t2d ? currentCard.definition : currentCard.term;
    $('r-back').hidden = true; $('r-show').hidden = false; $('r-again').hidden = true; $('r-good').hidden = true;
  }
  function reveal() {
    if (!currentCard) { return; }
    revealed = true; $('r-back').hidden = false; $('r-show').hidden = true; $('r-again').hidden = false; $('r-good').hidden = false; $('r-good').focus();
  }
  function grade(good) {
    if (!currentCard || !revealed) { return; }
    var st = stateOf(currentCard);
    st.box = good ? Math.min(st.box + 1, INTERVALS_DAYS.length - 1) : 0;
    st.due = Date.now() + (good ? INTERVALS_DAYS[st.box] * DAY : 60 * 1000);
    if (!good) { st.due = Date.now() + 60 * 1000; }
    progress[keyOf(currentCard)] = st; saveProgress();
    var wasAll = $('r-all').checked;
    if (wasAll) { st.due = Date.now() + (good ? INTERVALS_DAYS[st.box] * DAY : 60 * 1000); }
    renderReview();
    if (!$('r-card').hidden) { $('r-show').focus(); }
  }
  $('r-show').addEventListener('click', reveal);
  $('r-good').addEventListener('click', function () { grade(true); });
  $('r-again').addEventListener('click', function () { grade(false); });
  $('r-mode').addEventListener('change', renderReview);
  $('r-all').addEventListener('change', renderReview);
  $('r-reset').addEventListener('click', function () { progress = {}; saveProgress(); renderReview(); });
  $('tab-review').addEventListener('click', renderReview);
  window.AFReview = { cards: cards, render: renderReview };

  // ----- start ------------------------------------------------------------------
  applyLang(); resetForm(); showEmpty();
  $('section').value = 250;
})();
