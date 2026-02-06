/**
 * Verifiable Procurement Demo - Main Application Script
 *
 * Handles the presentation pipeline UI, including:
 * - SSE event handling for step progression
 * - Animation coordination for each step
 * - Card and action screen rendering
 * - Progress tracking
 */

(function () {
  'use strict';

  // DOM Elements
  var stageEl       = document.getElementById('stage');
  var welcomeWrap   = document.getElementById('welcomeWrap');
  var startBtn      = document.getElementById('startBtn');
  var playBtn       = document.getElementById('playBtn');
  var pauseBtn      = document.getElementById('pauseBtn');
  var progressStrip = document.getElementById('progressStrip');
  var topbarCenter  = document.getElementById('topbarCenter');

  var STEP_KEYS = ['quote','extract','enrich','classify','prove','snow'];
  var STEP_NUM  = {quote:0, extract:1, enrich:2, classify:3, prove:4, snow:5};

  // Timing constants (milliseconds)
  var FADE_DUR     = 550;
  var INTRO_DWELL  = 9000;
  var ACTION_DWELL = 5600;
  var CARD_DWELL   = 11000;
  var MIN_DWELL    = 3500;

  var ACTION_LABELS = {
    quote:    'Reading vendor quote\u2026',
    extract:  'Extracting structured fields\u2026',
    enrich:   'Querying internal databases\u2026',
    classify: 'Running policy-gate model\u2026',
    prove:    'Generating zero-knowledge proof\u2026',
    snow:     'Pushing to ServiceNow\u2026',
  };
  var ACTION_SUBS = {
    quote:    'AI document ingestion',
    extract:  '9 policy-relevant features',
    enrich:   'Vendor master \u00b7 Budget \u00b7 Contracts',
    classify: 'ONNX neural network inference',
    prove:    'SNARK cryptographic computation',
    snow:     'REST API \u2192 system of record',
  };

  // State
  var queue = [], paused = false, running = false;
  var timer = null, currentEl = null, eventSource = null, curScenario = -1;
  var pipeCtx = {};  // accumulates context across steps for API console

  // ── Loading Functions ───────────────────────────────────────────────
  function showLoading(message) {
    var overlay = document.getElementById('loadingOverlay');
    if (overlay) {
      var textEl = overlay.querySelector('.loading-text');
      if (textEl && message) {
        textEl.textContent = message;
      }
      overlay.classList.add('active');
    }
  }

  function hideLoading() {
    var overlay = document.getElementById('loadingOverlay');
    if (overlay) {
      overlay.classList.remove('active');
    }
  }

  // ── Controls ─────────────────────────────────────────────────────
  startBtn.addEventListener('click', start);
  playBtn.addEventListener('click', resume);
  pauseBtn.addEventListener('click', pause);

  function start() {
    welcomeWrap.classList.remove('visible');
    setTimeout(function() { welcomeWrap.style.display = 'none'; }, FADE_DUR);
    progressStrip.style.display = 'flex';
    startBtn.style.display = 'none';
    playBtn.style.display = 'inline-block';
    playBtn.disabled = true;
    pauseBtn.style.display = 'inline-block';
    pauseBtn.disabled = false;
    running = true; paused = false;
    queue = []; curScenario = -1; pipeCtx = {};

    eventSource = new EventSource('/run-all?prove=1&snow=1');

    eventSource.addEventListener('intro', function(e) {
      enqueue(JSON.parse(e.data));
    });
    eventSource.addEventListener('step', function(e) {
      var data = JSON.parse(e.data);
      // Push action phase then card phase
      var action = JSON.parse(JSON.stringify(data));
      action.type = 'action';
      queue.push(action);
      queue.push(data);
      if (!paused && !timer) processQueue();
    });
    eventSource.addEventListener('summary', function(e) {
      enqueue(JSON.parse(e.data));
    });
    eventSource.addEventListener('done', function() {
      eventSource.close(); eventSource = null;
    });
    eventSource.addEventListener('error', function() {
      if (eventSource) { eventSource.close(); eventSource = null; }
    });
  }

  function pause() {
    paused = true;
    pauseBtn.disabled = true;
    playBtn.disabled = false;
    if (timer) { clearTimeout(timer); timer = null; }
  }
  function resume() {
    paused = false;
    playBtn.disabled = true;
    pauseBtn.disabled = false;
    processQueue();
  }

  function enqueue(ev) {
    queue.push(ev);
    if (!paused && !timer) processQueue();
  }

  // ── Queue ────────────────────────────────────────────────────────
  function processQueue() {
    if (paused) return;
    if (queue.length === 0) {
      timer = null;
      if (!eventSource) {
        running = false;
        pauseBtn.style.display = 'none';
        playBtn.style.display = 'none';
        playBtn.disabled = true;
      }
      return;
    }

    var ev = queue.shift();
    var type = ev.type || 'step';
    var dwell, el;

    // Accumulate pipeline context for API console
    if (type === 'action' || type === 'step') {
      if (ev.data) {
        if (ev.step === 'quote')    { pipeCtx.vendor = ev.data.vendor; pipeCtx.amount = ev.data.amount; pipeCtx.description = ev.data.description; pipeCtx.category = ev.data.category; }
        if (ev.step === 'extract')  { pipeCtx.urgency = ev.data.urgency; pipeCtx.sole_source = ev.data.sole_source; }
        if (ev.step === 'enrich')   { pipeCtx.vendor_tier = ev.data.vendor_tier; pipeCtx.contract_status = ev.data.contract_status; pipeCtx.department = ev.data.department; pipeCtx.budget_remaining_pct = ev.data.budget_remaining_pct; pipeCtx.prior_violations = ev.data.prior_violations; pipeCtx.historical_spend_ytd = ev.data.historical_spend_ytd; }
        if (ev.step === 'classify') { pipeCtx.decision = ev.data.decision; pipeCtx.confidence = ev.data.confidence; pipeCtx.model_hash = ev.data.model_hash; pipeCtx.elapsed = ev.data.elapsed; }
        if (ev.step === 'prove')    { pipeCtx.proof_file = ev.data.proof_file; pipeCtx.proof_size_kb = ev.data.proof_size_kb; }
        if (ev.step === 'snow')     { pipeCtx.record_number = ev.data.record_number; pipeCtx.sys_id = ev.data.sys_id; pipeCtx.snow_url = ev.data.url; pipeCtx.instance = ev.data.instance; pipeCtx.approval = ev.data.approval; }
      }
    }

    if (type === 'intro') {
      updateProgress(ev);
      pipeCtx = {};  // reset per scenario
      el = wrap(buildIntroCard(ev));
      dwell = INTRO_DWELL;
    } else if (type === 'action') {
      updateProgress(ev);
      el = wrap(buildAction(ev));
      dwell = ACTION_DWELL;
    } else if (type === 'step') {
      el = wrap(buildStepCard(ev));
      dwell = CARD_DWELL;
    } else if (type === 'summary') {
      updateProgress(ev);
      el = wrap(buildSummaryCard(ev));
      dwell = 0;
    }

    // Enforce minimum display time (skip summary which stays indefinitely)
    if (dwell > 0 && dwell < MIN_DWELL) dwell = MIN_DWELL;

    // Guard against re-entry: mark timer as busy so incoming SSE events
    // don't call processQueue again before the dwell timer is set.
    timer = -1;
    transitionTo(el, function() {
      if (dwell > 0) {
        timer = setTimeout(processQueue, dwell);
      } else {
        timer = null;
        running = false;
        pauseBtn.style.display = 'none';
        playBtn.style.display = 'none';
        playBtn.disabled = true;
        showReplay();
      }
    });
  }

  // ── Crossfade ────────────────────────────────────────────────────
  function wrap(content) {
    var w = document.createElement('div');
    w.className = 'stage-el';
    w.appendChild(content);
    return w;
  }

  function transitionTo(newEl, onReady) {
    stageEl.appendChild(newEl);
    void newEl.offsetWidth;
    requestAnimationFrame(function() { newEl.classList.add('visible'); });

    if (currentEl) {
      var old = currentEl;
      // Clean up NN animation interval if present
      var oldNnSvg = old.querySelector('.nn-svg');
      if (oldNnSvg && oldNnSvg._nnInterval) {
        clearInterval(oldNnSvg._nnInterval);
        oldNnSvg._nnInterval = null;
      }
      setTimeout(function() {
        old.classList.remove('visible');
        setTimeout(function() { old.remove(); }, FADE_DUR);
      }, 80);
    }
    currentEl = newEl;

    var nnSvg = newEl.querySelector('.nn-svg');
    if (nnSvg) startNNAnimation(nnSvg);

    if (onReady) setTimeout(onReady, FADE_DUR + 80);
  }

  // ── Progress ─────────────────────────────────────────────────────
  function updateProgress(ev) {
    var type = ev.type || 'step';
    if (type === 'intro') {
      var idx = ev.scenario_idx; curScenario = idx;
      for (var i = 0; i < 6; i++) {
        var d = document.getElementById('pd' + i); if (d) d.className = 'pdot';
        var l = document.getElementById('pl' + i); if (l) l.className = 'pline';
      }
      for (var j = 0; j < 4; j++) {
        var sd = document.getElementById('sd' + j); if (!sd) continue;
        if (j < idx) sd.className = 'sdot done';
        else if (j === idx) sd.className = 'sdot now';
        else sd.className = 'sdot';
      }
      topbarCenter.innerHTML = 'Scenario <span class="scenario-label">' + (idx+1) + ' of ' + (ev.scenario_total||4) + '</span> &middot; ' + esc(ev.vendor);
    }
    if (type === 'action' || type === 'step') {
      var si = STEP_NUM[ev.step]; if (si === undefined) return;
      for (var k = 0; k < si; k++) {
        var pd = document.getElementById('pd' + k); if (pd) pd.className = 'pdot done';
        var pl = document.getElementById('pl' + k); if (pl) pl.className = 'pline done';
      }
      var cur = document.getElementById('pd' + si); if (cur) cur.className = 'pdot now';
    }
    if (type === 'summary') {
      for (var m = 0; m < 6; m++) {
        var dd = document.getElementById('pd'+m); if (dd) dd.className = 'pdot done';
        var ll = document.getElementById('pl'+m); if (ll) ll.className = 'pline done';
      }
      for (var n = 0; n < 4; n++) {
        var sdd = document.getElementById('sd'+n); if (sdd) sdd.className = 'sdot done';
      }
      topbarCenter.innerHTML = '<span class="scenario-label">All Scenarios Complete</span>';
    }
  }

  // ═══════════════════════════════════════════════════════════════════
  // API CONSOLE BUILDER
  // ═══════════════════════════════════════════════════════════════════
  function buildApiConsole(step, data) {
    var lines = buildApiLines(step, data);
    if (!lines.length) return '';
    var html = '<div class="api-console">';
    html += '<div class="api-console-hdr">';
    html += '<div class="api-dot r"></div><div class="api-dot y"></div><div class="api-dot g"></div>';
    html += '<span class="api-console-title">network</span>';
    html += '</div>';
    html += '<div class="api-console-body">';
    for (var i = 0; i < lines.length; i++) {
      var ln = lines[i];
      var delay = (i * 0.55 + 0.6).toFixed(2);
      html += '<div class="api-ln" style="animation-delay:'+delay+'s">';
      if (ln.method) {
        var cls = ln.mtype || 'cmd';
        html += '<span class="api-m '+cls+'">'+esc(ln.method)+'</span>';
        html += '<span class="api-u">'+esc(ln.url)+'</span>';
      } else if (ln.arrow) {
        var arrCls = ln.arrow === '\u2190' ? 'req' : 'res';
        var datCls = ln.arrow === '\u2190' ? '' : ' res';
        html += '<span class="api-arr '+arrCls+'">'+esc(ln.arrow)+'</span>';
        html += '<span class="api-d'+datCls+'">'+esc(ln.text)+'</span>';
      }
      html += '</div>';
    }
    html += '</div></div>';
    return html;
  }

  function buildApiLines(step, data) {
    var d = data || {};
    var c = pipeCtx;
    var vendor = c.vendor || d.vendor || 'Vendor';
    var vendorFile = vendor.toLowerCase().split(' ')[0].replace(/[^a-z]/g,'');

    switch (step) {
      case 'quote':
        return [
          {method:'FILE', url:'sample_quotes/quote_'+vendorFile+'.txt', mtype:'file'},
          {arrow:'\u2192', text:'Read '+((d.description||'').length||0)+' chars vendor quote document'},
          {arrow:'\u2192', text:'"'+(d.description||'\u2026').substring(0,70)+((d.description||'').length>70?'...':'')+'"'},
        ];
      case 'extract':
        return [
          {method:'POST', url:'api.anthropic.com/v1/messages', mtype:'post'},
          {arrow:'\u2190', text:'{"model":"claude-sonnet-4-20250514","system":"Extract procurement fields from vendor quote..."}'},
          {arrow:'\u2192', text:'200 OK  content_type: application/json'},
          {arrow:'\u2192', text:'{"vendor_name":"'+esc(d.vendor||vendor)+'","amount":'+(d.amount||0)+',"category":"'+(d.category||'')+'","urgency":"'+(d.urgency||'medium')+'"}'},
        ];
      case 'enrich':
        return [
          {method:'SQL', url:"SELECT * FROM vendors WHERE vendor_name = '"+vendor+"'", mtype:'sql'},
          {arrow:'\u2192', text:'Row: vendor_tier='+(d.vendor_tier||'unrated')+', contract_status='+(d.contract_status||'none')+', prior_violations='+(d.prior_violations||0)+', ytd_spend=$'+Number(d.historical_spend_ytd||0).toLocaleString()},
          {method:'SQL', url:"SELECT * FROM departments WHERE dept_id = '"+(d.department||'it_ops')+"'", mtype:'sql'},
          {arrow:'\u2192', text:'Row: budget_remaining='+(d.budget_remaining_pct||50).toFixed(1)+'%'},
        ];
      case 'classify':
        return [
          {method:'CMD', url:'zkML check --model network.onnx --action procurement_request', mtype:'cmd'},
          {arrow:'\u2190', text:'--context [64-dim one-hot vector, SCALE=128]  cwd=jolt-atlas/'},
          {arrow:'\u2192', text:'exit '+(d.decision==='BLOCK'?'1':'0')+'  ('+(d.decision==='BLOCK'?'BLOCK':'approve/route')+')'},
          {arrow:'\u2192', text:'{"decision":"'+(d.decision||'?')+'","confidence":'+(d.confidence||0).toFixed(4)+',"model_hash":"'+((d.model_hash||'').substring(0,16)||'...')+'..."}'},
        ];
      case 'prove':
        var pf = d.proof_file || c.proof_file;
        var pk = d.proof_size_kb || c.proof_size_kb || '~40';
        return [
          {method:'CMD', url:'zkML prove --model network.onnx --action procurement_request', mtype:'cmd'},
          {arrow:'\u2190', text:'--context [64-dim vector]  Jolt SNARK prover'},
          {arrow:'\u2192', text:'Generating structured reference string...'},
          {arrow:'\u2192', text:'Proof complete: '+(pf ? pf.toString().split('/').pop() : 'proof.json')+' ('+pk+' KB)  status=VALID'},
        ];
      case 'snow':
        var inst = c.instance || d.instance || 'dev204727.service-now.com';
        var approval = d.approval || c.approval || 'requested';
        return [
          {method:'POST', url:inst+'/api/now/table/sc_req_item', mtype:'post'},
          {arrow:'\u2190', text:'{"short_description":"Procurement: '+vendor+' \u2014 $'+Number(c.amount||0).toLocaleString()+'","approval":"'+approval+'","work_notes":"[zkML Policy Gate]..."}'},
          {arrow:'\u2192', text:'201 Created  {"number":"'+(d.record_number||c.record_number||'RITM00100XX')+'","sys_id":"'+((d.sys_id||c.sys_id||'a1b2c3d4e5f6').substring(0,12))+'..."}'},
          {method:'POST', url:inst+'/api/now/attachment/file?table_name=sc_req_item&table_sys_id='+((d.sys_id||c.sys_id||'a1b2c3d4').substring(0,8))+'...', mtype:'post'},
          {arrow:'\u2190', text:'[binary]  procurement_proof.json  Content-Type: application/json'},
          {arrow:'\u2192', text:'201 Created  attachment uploaded'},
        ];
    }
    return [];
  }

  // ═══════════════════════════════════════════════════════════════════
  // ACTION ANIMATION BUILDERS
  // ═══════════════════════════════════════════════════════════════════
  function buildAction(ev) {
    var step = ev.step || 'quote';
    var el = document.createElement('div');
    el.className = 'action-screen';

    var vizHtml = '';
    switch (step) {
      case 'quote':    vizHtml = buildScanViz(); break;
      case 'extract':  vizHtml = buildExtractViz(ev); break;
      case 'enrich':   vizHtml = buildEnrichViz(); break;
      case 'classify': vizHtml = buildNNViz(); break;
      case 'prove':    vizHtml = buildProveViz(); break;
      case 'snow':     vizHtml = buildCloudViz(); break;
    }

    el.innerHTML =
      '<div class="action-content">' +
        vizHtml +
        '<div class="action-label">' + esc(ACTION_LABELS[step] || '') + '</div>' +
        '<div class="action-sub">' + esc(ACTION_SUBS[step] || '') + '</div>' +
        '<div class="action-dots"><span></span><span></span><span></span></div>' +
      '</div>' +
      buildApiConsole(step, ev.data);
    return el;
  }

  // 1. Document Scanner
  function buildScanViz() {
    var widths = [72, 88, 55, 82, 68, 45, 78, 60];
    var rows = '';
    for (var i = 0; i < widths.length; i++) {
      rows += '<div class="scan-row" style="width:'+widths[i]+'%;animation-delay:'+(i*0.35+0.3).toFixed(2)+'s"></div>';
    }
    return '<div class="viz-scan">' + rows + '<div class="scan-beam"></div></div>';
  }

  // 2. Field Extraction
  function buildExtractViz(ev) {
    var d = ev.data || {};
    var fields = [
      {n:'Vendor',   v: d.vendor   || '\u2026'},
      {n:'Amount',   v: d.amount   ? '$'+Number(d.amount).toLocaleString() : '\u2026'},
      {n:'Category', v: d.category ? d.category.replace(/_/g,' ') : '\u2026'},
      {n:'Urgency',  v: d.urgency  || '\u2026'},
      {n:'Sourcing', v: d.sole_source || '\u2026'},
    ];
    var html = '<div class="viz-extract">';
    for (var i = 0; i < fields.length; i++) {
      var delay = (i * 0.9).toFixed(2);
      var chkDelay = (i * 0.9 + 0.5).toFixed(2);
      html += '<div class="ext-row" style="animation-delay:'+delay+'s">' +
        '<span class="ext-name">'+esc(fields[i].n)+'</span>' +
        '<span class="ext-bar"><span class="ext-val">'+esc(fields[i].v)+'</span></span>' +
        '<span class="ext-chk" style="animation-delay:'+chkDelay+'s"><svg viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span>' +
      '</div>';
    }
    html += '</div>';
    return html;
  }

  // 3. Database Enrichment
  function buildEnrichViz() {
    // Coordinates: center=(120,70), s1=(40,21), s2=(200,21), s3=(120,126)
    return '<div class="viz-enrich">' +
      '<svg class="enr-svg" viewBox="0 0 240 140">' +
        '<line x1="120" y1="70" x2="40" y2="21" class="enr-line" style="animation-delay:0.5s"/>' +
        '<line x1="120" y1="70" x2="200" y2="21" class="enr-line" style="animation-delay:1.9s"/>' +
        '<line x1="120" y1="70" x2="120" y2="126" class="enr-line" style="animation-delay:3.3s"/>' +
      '</svg>' +
      '<div class="enr-center"></div>' +
      '<div class="enr-sat s1" style="animation-delay:0.8s"></div>' +
      '<div class="enr-sat-label l1" style="animation-delay:1.2s">Vendor DB</div>' +
      '<div class="enr-sat s2" style="animation-delay:2.2s"></div>' +
      '<div class="enr-sat-label l2" style="animation-delay:2.6s">Budget</div>' +
      '<div class="enr-sat s3" style="animation-delay:3.6s"></div>' +
      '<div class="enr-sat-label l3" style="animation-delay:4.0s">Contracts</div>' +
    '</div>';
  }

  // 4. Neural Network
  function buildNNViz() {
    var layers = [
      {x:25,  ys:[14,34,54,74,94]},
      {x:75,  ys:[8,28,48,68,88,108]},
      {x:125, ys:[8,28,48,68,88,108]},
      {x:175, ys:[27,51,75,99]},
    ];
    var svg = '<svg viewBox="0 0 200 120" class="nn-svg">';
    for (var l = 0; l < layers.length - 1; l++) {
      for (var i = 0; i < layers[l].ys.length; i++) {
        for (var j = 0; j < layers[l+1].ys.length; j++) {
          svg += '<line x1="'+layers[l].x+'" y1="'+layers[l].ys[i]+
                 '" x2="'+layers[l+1].x+'" y2="'+layers[l+1].ys[j]+
                 '" class="nn-line" data-layer="'+l+'"/>';
        }
      }
    }
    for (var l2 = 0; l2 < layers.length; l2++) {
      for (var i2 = 0; i2 < layers[l2].ys.length; i2++) {
        var isOut = (l2 === layers.length - 1);
        svg += '<circle cx="'+layers[l2].x+'" cy="'+layers[l2].ys[i2]+
               '" r="4.5" class="nn-node" data-layer="'+l2+'" data-idx="'+i2+
               '" data-out="'+(isOut?1:0)+'"/>';
      }
    }
    svg += '</svg>';
    return '<div class="viz-nn">' + svg + '</div>';
  }

  function startNNAnimation(svgEl) {
    var nodes = svgEl.querySelectorAll('.nn-node');
    var lines = svgEl.querySelectorAll('.nn-line');
    var nodesByLayer = {};
    nodes.forEach(function(n) {
      var l = n.getAttribute('data-layer');
      if (!nodesByLayer[l]) nodesByLayer[l] = [];
      nodesByLayer[l].push(n);
    });
    var linesByLayer = {};
    lines.forEach(function(ln) {
      var l = ln.getAttribute('data-layer');
      if (!linesByLayer[l]) linesByLayer[l] = [];
      linesByLayer[l].push(ln);
    });

    var layerCount = Object.keys(nodesByLayer).length;

    function runWave() {
      // Reset all nodes and lines
      nodes.forEach(function(n) {
        n.classList.remove('nn-node-fire', 'nn-node-out');
      });
      lines.forEach(function(ln) {
        ln.classList.remove('nn-line-fire');
      });

      for (var l = 0; l < layerCount; l++) {
        (function(layer) {
          var baseDelay = layer * 700;
          if (layer > 0 && linesByLayer[layer - 1]) {
            linesByLayer[layer - 1].forEach(function(ln, idx) {
              setTimeout(function() {
                ln.classList.add('nn-line-fire');
              }, baseDelay + Math.random() * 100);
            });
          }
          if (nodesByLayer[layer]) {
            nodesByLayer[layer].forEach(function(node, idx) {
              setTimeout(function() {
                var isOut = node.getAttribute('data-out') === '1';
                node.classList.add(isOut ? 'nn-node-out' : 'nn-node-fire');
              }, baseDelay + 75 + idx * 40);
            });
          }
        })(l);
      }
    }

    // Delay first wave so parent .stage-el has faded in (550ms)
    setTimeout(function() {
      runWave();
      svgEl._nnInterval = setInterval(runWave, 4000);
    }, 300);
  }

  // 5. zkML Proof
  function buildProveViz() {
    // Use real model hash from pipeline context if available
    var modelHash = pipeCtx.model_hash || '';
    var hex = modelHash ? modelHash.replace('sha256:', '') : randomHex(80);
    // Ensure enough length for scrolling by repeating
    while (hex.length < 160) hex += hex;
    return '<div class="viz-prove">' +
      '<div class="prove-hash-wrap"><div class="prove-hash">' + esc(hex) + '</div></div>' +
      '<div class="prove-bar-wrap"><div class="prove-bar-fill"></div></div>' +
      '<div class="prove-lock"><svg viewBox="0 0 24 24" fill="none" stroke="#a16207" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"><rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/></svg></div>' +
    '</div>';
  }

  // 6. Cloud Upload
  function buildCloudViz() {
    return '<div class="viz-cloud">' +
      '<div class="cloud-packet"></div>' +
      '<div class="cloud-trail"></div>' +
      '<div class="cloud-dest">SN</div>' +
      '<div class="cloud-check"><svg viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></div>' +
    '</div>';
  }

  function randomHex(len) {
    var c = '0123456789abcdef', s = '';
    for (var i = 0; i < len; i++) s += c[Math.floor(Math.random()*16)];
    return s;
  }

  // ═══════════════════════════════════════════════════════════════════
  // CARD BUILDERS
  // ═══════════════════════════════════════════════════════════════════
  function buildIntroCard(ev) {
    var card = document.createElement('div');
    card.className = 'card intro-card';
    var dec = ev.expected || '';
    var narrative = ev.narrative || '';
    card.innerHTML =
      '<div class="card-body" style="padding:2rem 1.5rem;">' +
        '<div class="intro-label">Scenario '+(ev.scenario_idx+1)+' of '+(ev.scenario_total||4)+'</div>' +
        '<div class="intro-vendor">'+esc(ev.vendor)+'</div>' +
        '<div class="intro-amount">$'+Number(ev.amount).toLocaleString()+'</div>' +
        '<div class="intro-desc">'+esc(ev.description)+'</div>' +
        '<div class="intro-expected badge badge-'+dec+'">Expected: '+esc(dec)+'</div>' +
        (narrative ? '<div class="intro-narrative">'+esc(narrative)+'</div>' : '') +
      '</div>';
    return card;
  }

  function buildStepCard(ev) {
    var card = document.createElement('div');
    card.className = 'card';
    card.setAttribute('data-color', ev.color || 'intake');
    var body = '';
    body += '<div class="step-header">';
    body += '<div class="step-title">'+esc(ev.title)+'</div>';
    body += '<span class="step-tag">STEP '+((STEP_NUM[ev.step]||0)+1)+' / 6</span>';
    body += '</div>';
    body += '<div class="step-detail">'+esc(ev.detail)+'</div>';
    if (ev.metric && ev.metric !== '\u2014') {
      body += '<div class="metric-hero">';
      body += '<span class="metric-val">'+esc(ev.metric)+'</span>';
      body += '<span class="metric-lbl">'+esc(ev.metricLabel||'')+'</span>';
      body += '</div>';
    }
    if (ev.step === 'classify' && ev.data && ev.data.decision) {
      body += '<div class="badge badge-'+esc(ev.data.decision)+'">'+esc(ev.data.decision)+'</div>';
      if (ev.data.guarantees && ev.data.guarantees.length && ev.data.decision !== 'BLOCK') {
        body += '<div class="guarantees"><div class="guarantees-hd">What This Proof Guarantees</div>';
        ev.data.guarantees.forEach(function(g) {
          body += '<div class="guarantee-row"><span class="chk"><svg viewBox="0 0 24 24" fill="none" stroke="#16a34a" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg></span>'+esc(g)+'</div>';
        });
        body += '</div>';
      }
    }
    if (ev.step === 'prove' && ev.data) {
      var proofFile = ev.data.proof_file || pipeCtx.proof_file;
      var proofSize = ev.data.proof_size_kb || pipeCtx.proof_size_kb;
      var mHash = pipeCtx.model_hash || '';
      var decision = pipeCtx.decision || '';
      var conf = pipeCtx.confidence ? (pipeCtx.confidence * 100).toFixed(1) + '%' : '';
      body += '<div style="margin-top:0.55rem;padding:0.6rem 0.8rem;background:rgba(202,138,4,0.05);border:1px solid rgba(202,138,4,0.15);border-radius:8px;font-size:0.74rem;color:#475569;line-height:1.7;">';
      if (proofFile) {
        var fname = proofFile.toString().split('/').pop();
        body += '<div><span style="font-weight:600;color:#1e293b;">Proof file:</span> <span style="font-family:\'JetBrains Mono\',monospace;font-size:0.7rem;">'+esc(fname)+'</span></div>';
      }
      if (proofSize) {
        body += '<div><span style="font-weight:600;color:#1e293b;">Proof size:</span> '+esc(proofSize.toFixed ? proofSize.toFixed(1) : proofSize)+' KB</div>';
      }
      if (mHash) {
        body += '<div><span style="font-weight:600;color:#1e293b;">Model hash:</span> <span style="font-family:\'JetBrains Mono\',monospace;font-size:0.7rem;">'+esc(mHash.substring(0,24))+'...</span></div>';
      }
      if (decision) {
        body += '<div><span style="font-weight:600;color:#1e293b;">Decision proved:</span> '+esc(decision)+' at '+esc(conf)+' confidence</div>';
      }
      if (pipeCtx.elapsed) {
        body += '<div><span style="font-weight:600;color:#1e293b;">Inference + proof:</span> '+pipeCtx.elapsed.toFixed(2)+'s</div>';
      }
      body += '<div style="margin-top:0.3rem;color:#16a34a;font-weight:600;">Verification: VALID</div>';
      body += '</div>';
    }
    if (ev.step === 'snow' && ev.data && ev.data.record_number) {
      body += '<div class="snow-hero">';
      body += '<div class="snow-num">'+esc(ev.data.record_number)+'</div>';
      body += '<a class="snow-url" href="'+esc(ev.data.url)+'" target="_blank">'+esc(ev.data.url)+'</a>';
      body += '<div class="snow-tag">Decision, proof, and audit trail in your system of record.</div>';
      body += '</div>';
    }
    var html = '<div class="card-body">'+body+'</div>';
    if (ev.annotation && ev.annotation.title) {
      html += '<div class="ann-bar">';
      html += '<div class="ann-title">'+esc(ev.annotation.title)+'</div>';
      html += '<div class="ann-text">'+esc(ev.annotation.takeaway)+'</div>';
      html += '</div>';
    }
    card.innerHTML = html;
    return card;
  }

  function buildSummaryCard(ev) {
    var card = document.createElement('div');
    card.className = 'card summary-card';
    var scenarios = ev.scenarios || [];
    var html = '<div class="card-body" style="padding:1.5rem;">';
    html += '<div class="summary-hd"><h2>All Scenarios Complete</h2>';
    html += '<p>'+scenarios.length+' procurement scenarios evaluated by the same policy gate</p></div>';
    html += '<div class="summary-grid">';
    scenarios.forEach(function(s) {
      var dec = s.decision || '?';
      var conf = s.confidence ? (s.confidence*100).toFixed(0)+'%' : '?';
      html += '<div class="s-cell">';
      html += '<div class="s-vendor">'+esc(s.vendor)+'</div>';
      html += '<div class="s-amount">$'+Number(s.amount).toLocaleString()+'</div>';
      html += '<div class="s-decision badge-'+esc(dec)+'">'+esc(dec)+'</div>';
      html += '<div class="s-conf">'+conf+' confidence</div>';
      html += '</div>';
    });
    html += '</div>';
    html += '<div class="summary-tagline">One model, one policy, four correct decisions &mdash; each cryptographically provable.</div>';
    html += '</div>';
    card.innerHTML = html;
    return card;
  }

  // ── Replay ───────────────────────────────────────────────────────
  function showReplay() {
    startBtn.style.display = 'inline-block';
    startBtn.innerHTML = '&#8635; Replay';
  }

  function esc(s) {
    if (!s) return '';
    var el = document.createElement('span');
    el.textContent = String(s);
    return el.innerHTML;
  }

  // Expose loading functions globally
  window.showLoading = showLoading;
  window.hideLoading = hideLoading;
})();
