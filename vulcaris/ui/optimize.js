const tuning = (() => {
  const el = id => document.getElementById('opt' + id);
  const note = text => el('Note').textContent = text;
  const request = (action, args = {}) => localRequest('/api/optimize', {action,task:el('Task').value,...args});
  let timer, result, choice, recommendation, busy = false, generation = 0, needsEngine = false;
  const fmt = n => n == null ? 'Unavailable' : n.toLocaleString(undefined,{maximumFractionDigits:1});
  const settings = s => fmt(s.context_length) + ' tokens · ' + s.kv_quant + ' · ' + s._threads + ' threads';
  let target = null;
  function forModel(model, task) {
    target = model.id;
    el('Task').value = ['chat','coding'].includes(task) && model.capabilities.includes(task)
      ? task : model.capabilities.includes('coding') ? 'coding' : 'chat';
    switchView('optimize');
  }
  function machine(root, hw) {
    root.replaceChildren();
    const shared = hw.gpus?.some(g => g.shared_memory);
    for (const [name, total, available, label] of [
      [hw.cpu_name, hw.ram_total_gb, hw.ram_available_gb, 'RAM'],
      [hw.gpu_name, hw.gpu_vram_gb, hw.gpu_vram_free_gb, shared ? 'shared graphics memory' : 'VRAM']
    ]) {
      const part = document.createElement('section');
      const title = document.createElement('strong');
      title.textContent = name;
      part.append(title);
      const text = document.createElement('small');
      if (total > 0 && (hw.gpu_backend !== 'cpu' || label === 'RAM')) {
        const track = document.createElement('span');
        track.className = 'optTrack';
        const bar = document.createElement('i');
        bar.style.width = Math.max(0,Math.min(100,100*available/total)) + '%';
        track.append(bar);
        part.append(track);
        text.textContent = fmt(available) + ' of ' + fmt(total) + ' GiB ' + label + ' available';
      } else {
        text.textContent = label === 'RAM' ? 'Memory information unavailable' : 'CPU inference uses system RAM.';
      }
      part.append(text);
      root.append(part);
    }
  }
  function metrics(items) {
    const box = document.createElement('div');
    box.className = 'optMetrics';
    for (const [key,value] of items) {
      const field = document.createElement('span');
      const number = document.createElement('b');
      number.textContent = value;
      field.append(key,number);
      box.append(field);
    }
    return box;
  }
  function selection() {
    describe();
    render();
  }
  function describe() {
    const hasModel = el('Models').options.length > 1;
    el('Run').textContent = busy ? 'Stop comparison' : needsEngine ? 'Set up engine' :
      hasModel ? 'Run comparison' : 'Browse models';
    el('Hint').textContent = busy ? 'Keep Vulcaris open. Stopping leaves your last saved presets intact.' :
      needsEngine ? 'Download the local engine before measuring performance.' :
      !hasModel ? 'Install a local model for this workload to begin.' :
      (el('Models').value ? 'Tests one model.' : 'Tests up to two models selected by hardware fit.') +
      ' This stops the active model and may take several minutes. No downloads or uploads.';
    const preview = el('Preview');
    const selected = allModels.find(row => row.model.id === el('Models').value);
    const hasResult = result?.rows?.some(row => row.settings.model_id === selected?.model.id);
    preview.hidden = busy || hasResult || (!selected && (!!result?.winners || !recommendation || !!recommendation.measurement));
    if (!preview.hidden && selected) {
      const p = selected.plan;
      preview.innerHTML = '<strong>Estimated fit · ' + escapeHtml(p.fit_label) + '</strong>';
      preview.append(metrics([['Weights',fmt(selected.model.size_gb)+' GiB'],['GPU allocation',fmt(p.vram_allocated_gb)+' GiB'],
        ['System RAM',fmt(p.ram_allocated_gb)+' GiB'],['Context',fmt(p.recommended_context)+' tokens']]));
      return;
    }
    if (!preview.hidden) {
      const rec = recommendation;
      const label = rec.installed ? 'Installed pick' : 'Suggested download';
      preview.innerHTML = '<p>' + label + ' · Estimated fit</p><strong>' + escapeHtml(rec.model.name) +
        '</strong><p>' + escapeHtml(rec.plan.fit_label) + ' · ' + fmt(rec.plan.recommended_context) +
        ' tokens · ' + fmt(rec.model.size_gb) + ' GiB weights</p>';
      if (!rec.installed) {
        const browse = document.createElement('button');
        browse.className = 'btn';
        browse.textContent = 'View in Models';
        browse.onclick = () => {
          byId('modelQuery').value = rec.model.id;
          byId('modelTask').value = '';
          switchView('models');
        };
        preview.append(browse);
      }
    }
  }
  async function launch(options) {
    const st = await request(options.plan_id ? 'restore_preset' : 'apply',options);
    if (st.lifecycle === 'error') throw new Error(st.last_error);
    setRoutingMode('manual');
    selectedModelId = autoTuningModel = st.active_model.id;
    demoModelId = null;
    renderModelSelectors();
    updateStatusUI(st);
    switchView('chat');
  }
  function render() {
    const rows = result.rows || [];
    const root = el('Result');
    const expanded = new Set(Array.from(root.querySelectorAll('details[open]'),d => d.dataset.index));
    root.replaceChildren();
    const selected = el('Models').value;
    if (!busy && selected && rows.length && rows.some(row => row.settings.model_id !== selected)) {
      root.textContent = 'The last comparison used a different selection. Choose Automatic selection to review the entire run.';
      return;
    }
    if (result.previous) {
      const restore = document.createElement('button');
      restore.className = 'btn';
      restore.textContent = 'Show previous presets';
      restore.onclick = async () => {
        try {show(await request('previous'));} catch(e) {note(e.message);}
      };
      root.append(restore);
    }
    const winners = result.winners || {};
    if (winners[choice] !== undefined) {
      const shared = Object.keys(winners).filter(key => winners[key] === winners[choice]);
      const heading = document.createElement('div');
      heading.className = 'optSection';
      heading.innerHTML = '<h3>Saved presets</h3>';
      const tabs = document.createElement('div');
      tabs.setAttribute('role','group');
      tabs.setAttribute('aria-label','Choose a performance goal');
      tabs.className = 'optChoices';
      for (const key of Object.keys(winners)) {
        const b = document.createElement('button');
        b.className = 'btn';
        b.textContent = key;
        b.setAttribute('aria-pressed',String(key === choice));
        b.onclick = () => {choice = key; render(); root.querySelector('[aria-pressed=true]').focus();};
        tabs.append(b);
      }
      heading.append(tabs);
      root.append(heading);
      const r = rows[winners[choice]];
      const card = document.createElement('div');
      card.className = 'optWinner';
      const copy = {Fastest:'Highest measured decode speed',Balanced:'Quick replies with room for context','Context & Precision':'Favors longer context and higher cache precision'};
      card.innerHTML = '<div><strong>' + escapeHtml(r.name) + '</strong><p>' + copy[choice] +
        '</p><p>' + escapeHtml(settings(r.settings)) + '</p></div>';
      card.firstElementChild.append(metrics([['Generation',fmt(r.speed)+' tok/s'],['First token',fmt(r.first_ms)+' ms'],
        ['Startup',fmt(r.load_s)+' s'],['Screening checks',r.checks+' of 2']]));
      if (r.validation) {
        const v = r.validation, evidence = document.createElement('p');
        evidence.className = 'checkResult';
        evidence.textContent = 'Latest placement check · '+v.passed+'/10 with these settings · '+v.stock+'/10 with llama.cpp auto-fit.'+
          (v.missed.length ? ' Missed '+v.missed.join(', ')+'.' : '')+
          (v.passed < 10 || v.stock < 10 ? ' No speed conclusion.' : ' Screening only.');
        card.firstElementChild.append(evidence);
      }
      const start = document.createElement('button');
      start.className = 'btn primary';
      start.textContent = 'Start ' + choice;
      start.onclick = async () => {
        start.disabled = true;
        start.textContent = 'Checking settings…';
        try {
          const measured = recommendation?.measurement;
          if (measured?.preset === choice && measured.timestamp === result.timestamp) {
            await launch({choice, recommendation:measured, model_id:r.settings.model_id, reserve_gb:reserveValue()});
          } else {
            await launch({choice});
          }
        } catch(e) { note(e.message); }
        finally { start.disabled = false; start.textContent = 'Start ' + choice; }
      };
      if (recommendation?.measurement?.preset === choice && recommendation.measurement.timestamp === result.timestamp) {
        const matched = document.createElement('p');
        matched.textContent = 'Matches your current performance profile and available memory.';
        card.firstElementChild.append(matched);
      }
      if (shared.length > 1) {
        const same = document.createElement('p');
        same.textContent = shared.length === 3 ? 'All three presets selected these settings.' :
          'Also selected for ' + shared.find(key => key !== choice) + '.';
        card.firstElementChild.append(same);
      }
      const model = allModels.find(item=>item.model.id===r.settings.model_id)?.model;
      if (model?.sha256 && !model.mmproj_filename && model.capabilities.includes('chat')) {
        const compare = document.createElement('button');
        compare.className = 'btn';
        compare.textContent = 'Compare with baseline';
        compare.onclick = () => nativeBench.forPreset(r.settings, result.task, choice, result.timestamp);
        card.append(compare);
      }
      card.append(start);
      root.append(card);
    }
    if (!rows.length) return;
    const max = Math.max(1,...rows.map(r => r.speed || 0));
    const title = document.createElement('h3');
    title.textContent = 'Trial results · ' + rows.length;
    root.append(title);
    const help = document.createElement('p');
    help.textContent = 'Open a row for startup, placement and peak system memory.';
    root.append(help);
    rows.forEach((r,index) => {
      const d = document.createElement('details');
      d.className = 'optTrial';
      d.dataset.index = String(index);
      d.open = expanded.has(String(index));
      if (winners[choice] === index) d.dataset.picked = '';
      if (r.checks !== 2) d.dataset.missed = '';
      const s = document.createElement('summary');
      s.innerHTML = '<span><b>' + (winners[choice] === index ? 'Selected · ' : '') + escapeHtml(r.name) + '</b><small>' + escapeHtml(settings(r.settings)) +
        '</small></span>' + (r.failure ? '<span>Failed</span>' :
        '<span><b>' + fmt(r.speed) + ' tok/s</b><i class="optBar" style="width:' + (100*r.speed/max) +
        '%"></i></span><span>' + fmt(r.first_ms) + ' ms to first token<small class="optCheck">' + r.checks + ' of 2 checks passed</small></span>');
      const p = document.createElement('p');
      d.append(s);
      if (!r.failure) {
        const unit = n => n == null ? 'Unavailable' : fmt(n) + ' GiB';
        d.append(metrics([['Startup',fmt(r.load_s)+' s'],['Peak system RAM',unit(r.ram)],
          ['Peak GPU usage',unit(r.vram)],['GPU layers',r.layers],['Reserved',unit(r.settings.reserve_gb)]]));
      }
      p.textContent = r.failure || [r.quant, r.experts ? 'Hybrid experts' : r.tier.replaceAll('_',' '),
        'Decode samples ' + r.samples.map(pair => fmt(pair[1])).join(', ') + ' tok/s'].join(' · ');
      if (r.launch) {
        const actual = document.createElement('p'), a = r.launch;
        actual.textContent = 'Launched · '+a.context+' tokens · '+a.threads+' threads · K/V '+a.cache_k+'/'+a.cache_v+
          ' · layers '+a.layers+' · attention '+(a.attention || 'runtime default')+' · '+a.retries+' retries';
        d.append(actual);
      }
      if (r.outcomes) {
        const checks = document.createElement('p');
        checks.textContent = Object.entries(r.outcomes)
          .map(([label, passed]) => label + (passed ? ' passed' : ' missed the expected answer')).join(' · ');
        d.append(checks,p);
      } else {
        d.append(p);
      }
      root.append(d);
    });
  }
  function show(data) {
    result = data;
    busy = !!data.running;
    el('Busy').hidden = !busy;
    el('Task').disabled = el('Models').disabled = busy;
    el('Run').disabled = false;
    el('Progress').hidden = !busy;
    if (data.native) {
      el('Busy').hidden = el('Progress').hidden = true;
      el('Preview').hidden = true;
      el('Result').replaceChildren();
      el('Run').textContent = 'View benchmark';
      el('Hint').textContent = 'Tuning will be available when the benchmark finishes.';
      note(data.phase);
      timer = setTimeout(poll,1200);
      return;
    }
    if (busy) {
      if (el('Task').value !== data.task) {
        el('Task').value = data.task;
        el('Models').replaceChildren(new Option('Comparison in progress',''));
        recommendation = null;
      }
      el('Progress').max = data.total || 1;
      if (data.rows.length) el('Progress').value = data.rows.length;
      else el('Progress').removeAttribute('value');
      note(data.index ? 'Trial ' + data.index + ' of ' + data.total + ' · ' + data.phase + ' · ' + settings(data.settings) : data.phase);
      timer = setTimeout(poll,1200);
    } else {
      const matched = recommendation?.measurement;
      choice = matched && matched.timestamp === data.timestamp && data.winners?.[matched.preset] !== undefined
        ? matched.preset : 'Balanced';
      if (data.task === 'chat' && data.winners) refreshSetupRecommendation();
      note(data.message || (data.winners ? Object.keys(data.winners).length ?
        'Saved on this PC · ' + new Date(data.timestamp*1000).toLocaleString() :
        'No trial passed both checks. Open the rows for details or try another model. Previous presets are unchanged.' : ''));
    }
    describe();
    render();
  }
  async function poll() {
    const id = generation;
    try {
      const data = await request('status');
      if (id !== generation) return;
      if (!data.running && busy && el('Models').options[0]?.text === 'Comparison in progress') return open();
      show(data);
    } catch(e) { if (id === generation) {note(e.message); el('Run').disabled = false;} }
  }
  async function open() {
    clearTimeout(timer);
    const id = ++generation;
    busy = false;
    el('Run').disabled = true;
    el('Result').replaceChildren();
    el('Preview').hidden = true;
    note('Checking this PC…');
    try {
      const [hw,rec] = await Promise.all([localRequest('/api/hardware'),
        localRequest('/api/recommend?workload='+el('Task').value+'&reserve_gb='+reserveValue()).catch(() => null)]);
      if (id !== generation) return;
      needsEngine = !hw.llama_server_path;
      recommendation = rec?.can_start ? rec : null;
      machine(el('Machine'), hw);
      const models = allModels.map(r => r.model).filter(m => m.local_path && m.capabilities.includes(el('Task').value)
        && (!m.mmproj_filename || m.local_mmproj_path));
      el('Models').replaceChildren(new Option(models.length ? 'Automatic selection' : 'None installed',''),
        ...models.map(m => new Option(m.name,m.id)));
      if (target && models.some(m => m.id === target)) el('Models').value = target;
      target = null;
      await poll();
    } catch(e) {note(e.message);el('Run').disabled = false;}
  }
  async function run() {
    if (result?.native) return switchView('benchmark');
    if (!busy && needsEngine) {
      el('Run').disabled = true;
      note('Setting up the local engine…');
      await setupEngine();
      return open();
    }
    if (!busy && el('Models').options.length < 2) {
      byId('modelQuery').value = '';
      byId('modelTask').value = el('Task').value;
      return switchView('models');
    }
    clearTimeout(timer);
    generation++;
    el('Task').disabled = el('Models').disabled = el('Run').disabled = true;
    try {
      const mid = el('Models').value;
      const stopping = busy;
      show(await request(stopping ? 'cancel' : 'start',{models:mid ? [mid] : [],reserve_gb:reserveValue()}));
      if (stopping && busy) note('Stopping after the current request…');
    } catch(e) {
      note(e.message);
      el('Run').disabled = false;
      el('Task').disabled = el('Models').disabled = busy;
      if (busy) timer = setTimeout(poll,1200);
    }
  }
  return {open,run,selection,launch,forModel,machine};
})();

const nativeBench = (() => {
  const el = key => document.getElementById('bench' + key);
  const fmt = n => n == null ? 'Unknown' : n.toLocaleString(undefined,{maximumFractionDigits:1});
  let timer, generation = 0, busy = false, ready = false, retry = false, stopping = false;
  let target = null, retest = false, requestedModel = null;
  function forModel(modelId) {
    target = null;
    requestedModel = modelId || null;
    el('Duration').value = '0';
    switchView('benchmark');
  }
  function forPreset(settings,task,choice,timestamp) {
    target = {settings,task,choice,timestamp};
    switchView('benchmark');
  }
  function reset() {
    target = null;
    return refresh();
  }
  function tune() {
    const model = allModels.find(row=>row.model.id===el('Model').value)?.model;
    if (model) tuning.forModel(model,target?.task || 'chat');
    else switchView('optimize');
  }
  function comparison(r, before) {
    const grid = el('Compare');
    grid.replaceChildren();
    grid.hidden = !before;
    const config = x => fmt(x.context_length)+' tokens, '+x.kv_quant+', '+x.threads+' threads';
    el('Context').textContent = r.preset
      ? 'Baseline used '+config(before)+'. '+r.preset+' used '+config(r)+'. Both ran the same chat test. Lower times and memory use are better. Memory includes other apps.'
      : 'Baseline used '+config(r)+'. '+(target ? 'Retest the selected preset to compare results.' : 'Choose Optimize My PC, then Compare with baseline on a saved preset.');
    if (!before) return;
    metricsTable(grid,r,before,r.preset?'Baseline':'Previous',r.preset?'Tuned':'Latest');
  }
  function metricsTable(grid,r,before,reference,selected) {
    grid.replaceChildren();
    const head = grid.createTHead(), body = grid.createTBody();
    function row(...values) {
      const heading = !head.rows.length;
      const line = (heading ? head : body).insertRow();
      values.forEach((text,index) => {
        const cell = document.createElement(heading || !index ? 'th' : 'td');
        if (heading || !index) cell.scope = heading ? 'col' : 'row';
        cell.textContent = text;
        line.append(cell);
      });
    }
    row('Metric',reference,selected,'Change');
    for (const [name,key] of [['Speed (tok/s)','decode_tok_s'],['First token (ms)','first_token_ms'],
        ['Startup (s)','load_s'],['RAM (GiB)','peak_system_ram_gib'],['VRAM (GiB)','peak_system_vram_gib'],
        ['Checks (/2)','chat_checks_passed']]) {
      const a = before[key], b = r[key];
      const delta = a == null || b == null ? null : Number((b-a).toFixed(2));
      row(name,a ?? 'N/A',b ?? 'N/A',delta == null ? 'N/A' : (delta>0?'+':'')+delta);
    }
  }
  function advice(findings) {
    const panel = el('Advice');
    panel.replaceChildren();
    panel.hidden = !findings.length;
    const routes = {
      models: ['Browse smallest models', () => {
        byId('modelQuery').value = '';
        byId('modelTask').value = 'chat';
        byId('modelOrder').value = 'size';
        switchView('models');
      }],
      tune: ['Compare settings', tune],
      setup: ['Review setup', () => openSetupWizard()]
    };
    const more = document.createElement('details');
    const summary = document.createElement('summary');
    summary.textContent = findings.length === 2 ? 'One more finding' : (findings.length-1)+' more findings';
    more.append(summary);
    findings.forEach((item,i) => {
      const block = document.createElement('section');
      const heading = document.createElement('h4');
      const evidence = document.createElement('p');
      const step = document.createElement('div');
      heading.textContent = item.title;
      evidence.textContent = item.evidence;
      step.textContent = item.next_step;
      block.append(heading,evidence,step);
      if (item.route && routes[item.route]) {
        const button = document.createElement('button');
        button.className = 'btn';
        [button.textContent,button.onclick] = routes[item.route];
        block.append(button);
      }
      (i ? more : panel).append(block);
    });
    if (findings.length > 1) panel.append(more);
  }
  function phases(root,r) {
    root.replaceChildren();
    root.hidden = !r.phases;
    if (!r.phases) return;
    const title = document.createElement('strong'), table = document.createElement('table');
    title.textContent = r.replies+' replies in '+fmt(r.elapsed_s)+' s of sustained generation';
    table.className = 'phaseTable';
    table.setAttribute('aria-label','Medians by third of the timed workload');
    const head = table.createTHead().insertRow();
    for (const name of ['Metric','Early','Middle','Late']) {
      const th = document.createElement('th');
      th.scope = 'col';
      th.textContent = name;
      head.append(th);
    }
    const body = table.createTBody();
    for (const [name,key] of [['Replies','replies'],['Speed (tok/s)','decode_tok_s'],['First token (ms)','first_token_ms'],
        ['RAM (GiB)','system_ram_gib'],['VRAM (GiB)','system_vram_gib']]) {
      const row = body.insertRow(), label = document.createElement('th');
      label.scope = 'row';
      label.textContent = name;
      row.append(label);
      for (const phase of r.phases) row.insertCell().textContent = phase[key] ?? 'N/A';
    }
    const note = document.createElement('p');
    const passed = checks => Object.values(checks).filter(Boolean).length;
    note.textContent = 'Medians by third of the test. Memory includes other apps. Checks passed before '+
      passed(r.initial_checks)+'/2 and after '+passed(r.final_checks)+'/2. Only checks passed both times count.';
    const early = r.phases[0], late = r.phases[2];
    const change = document.createElement('p');
    if (Math.min(early.replies, late.replies) >= 3 && early.decode_tok_s) {
      const speed = 100*(late.decode_tok_s/early.decode_tok_s-1);
      const delay = late.first_token_ms-early.first_token_ms;
      change.textContent = 'Late vs early speed '+(speed>0?'+':'')+speed.toFixed(1)+'%, first-token delay '+
        (delay>0?'+':'')+fmt(delay)+' ms.';
    } else change.textContent = 'Too few early or late replies to judge a speed change.';
    root.append(title,change,table,note);
  }
  function versionLabel(side) {
    return 'Vulcaris '+(side.app || '?')+(side.build ? ' · engine '+side.build : '');
  }
  function updateCheck(result, pending, latest) {
    const box = el('Update'), notice = el('UpdatePending');
    box.replaceChildren();
    notice.replaceChildren();
    const shown = result && latest;
    box.hidden = !shown;
    box.classList.toggle('slower', result?.verdict === 'slower');
    notice.hidden = !pending || shown;
    if (pending && !shown) {
      const title = document.createElement('h4'), text = document.createElement('p');
      title.textContent = 'Check this setup after the update';
      text.textContent = 'You last measured this model on Vulcaris '+pending.app+(pending.build ? ' with engine '+pending.build : '')+
        ' at '+fmt(pending.decode_tok_s)+' tok/s. Run the same test now to see whether anything changed.';
      notice.append(title,text);
    }
    if (!shown) return;
    const title = document.createElement('h4'), text = document.createElement('p');
    title.textContent = {slower:'Slower than before the update', faster:'Faster than before the update', same:'Same speed as before the update'}[result.verdict];
    text.textContent = result.summary;
    const table = document.createElement('table'), head = table.createTHead().insertRow();
    for (const name of ['', versionLabel(result.before), versionLabel(result.now)]) {
      const th = document.createElement('th'); th.scope = 'col'; th.textContent = name; head.append(th);
    }
    const body = table.createTBody();
    const rows = [['Generation (tok/s)','decode_tok_s'],['First token (ms)','first_token_ms'],['Model load (s)','load_s'],['Chat checks (/2)','chat_checks_passed']];
    for (const [name,key] of rows) {
      const row = body.insertRow(), th = document.createElement('th');
      th.scope = 'row'; th.textContent = name; row.append(th);
      row.insertCell().textContent = result.before[key] ?? 'N/A';
      row.insertCell().textContent = result.now[key] ?? 'N/A';
    }
    for (const [key,change] of Object.entries(result.planned_changes || {})) {
      const row = body.insertRow(), th = document.createElement('th');
      th.scope = 'row'; th.textContent = key.replace(/_/g,' ').replace(/^./, c => c.toUpperCase());
      row.append(th);
      row.insertCell().textContent = change.before ?? 'N/A';
      row.insertCell().textContent = change.now ?? 'N/A';
    }
    box.append(title,text,table);
  }
  function results([r, previous], findings=[]) {
    el('Results').hidden = !r;
    el('Guide').hidden = !!r;
    if (!r) return;
    comparison(r,previous);
    advice(findings);
    el('Heading').textContent = r.preset ? r.preset+' ('+r.tuning_task+') vs baseline'
      : r.duration_s ? (r.duration_s/60)+'-minute baseline' : 'Quick baseline';
    const change = previous && (r.decode_tok_s / previous.decode_tok_s - 1) * 100;
    el('Delta').textContent = previous
      ? (change > 0 ? '+' : '') + fmt(change) + '% speed vs '+(r.preset?'baseline':'previous run')+' (' + fmt(previous.decode_tok_s) + ' tok/s)'
      : r.chat_checks_passed === 2 ? 'Both checks passed' : 'Review missed checks';
    el('Metrics').hidden = !!previous;
    el('Metrics').replaceChildren();
    for (const [label,value] of [
      ['Median speed',fmt(r.decode_tok_s)+' tok/s'], ['First token',fmt(r.first_token_ms)+' ms'],
      ['Model load',fmt(r.load_s)+' s'], ['Chat checks',r.chat_checks_passed+' / '+r.chat_checks_total]
    ]) {
      const item = document.createElement('span'), number = document.createElement('b');
      number.textContent = value;
      item.append(label,number);
      el('Metrics').append(item);
    }
    phases(el('Phases'),r);
    el('Plot').hidden = el('Trend').hidden = !!r.phases;
    const max = Math.max(0,...(r.samples||[]).map(s => s.decode_tok_s));
    el('Plot').replaceChildren();
    (r.samples||[]).forEach((s,i) => {
      const col = document.createElement('div'), bar = document.createElement('i'), label = document.createElement('small');
      bar.style.height = (70*s.decode_tok_s/max)+'px';
      label.textContent = '#'+(i+1);
      col.append(s.decode_tok_s >= 100 ? Math.round(s.decode_tok_s) : fmt(s.decode_tok_s),bar,label);
      el('Plot').append(col);
    });
    el('Trend').textContent = 'Median speed in tokens per second · First three '+fmt(r.first_three_tok_s)+' · Last three '+fmt(r.last_three_tok_s)+'. Short runs cannot establish long-term stability.';
    el('Quality').textContent = Object.entries(r.checks).map(([k,v])=> {
      if (!r.phases) return k+(v?' passed':' missed');
      if (v) return k+' passed twice';
      if (r.initial_checks[k]) return k+' missed at the end';
      return k+(r.final_checks[k]?' missed at the start':' missed twice');
    }).join(' · ') + '. Two exact answers test only basic accuracy.';
    el('Memory').textContent = 'System peaks including other apps · '+(r.peak_system_ram_gib == null ? 'RAM unavailable' : fmt(r.peak_system_ram_gib)+' GiB RAM')+' · '+
      (r.peak_system_vram_gib == null ? 'VRAM unavailable' : fmt(r.peak_system_vram_gib)+' GiB VRAM');
    el('Form').hidden = !!r.preset || !!r.phases;
    el('JSON').dataset.suffix = (r.duration_s ? '-'+r.duration_s+'s' : '')+(r.preset?'-comparison':'');
    el('Summary').textContent = r.preset ? 'Save both results' : r.phases ? 'Save stability report' : 'Save or share results';
    el('Privacy').textContent = r.phases ? 'Review the local report below. Community submissions use the quick baseline.' : r.preset
      ? 'Review the baseline and retest below. This comparison is for your own records. Only standalone baselines are accepted on the community form.'
      : 'Review before sharing. Device names, paths and conversations are excluded. GitHub submissions are public.';
    el('JSON').textContent = JSON.stringify(r.preset ? {baseline:previous,tuned:r} : r,null,2);
    card.show(r.preset ? null : r);
  }
  // A result card drawn on this PC from the allowlisted report plus hardware model names only.
  const card = (() => {
    let report = null, info = null, blob = null, lines = [], wired = false, drawn = 0;
    const W = 1200, H = 630;
    const PLACES = {gpu_only: 'Full GPU', hybrid_gpu_ram: 'GPU and system memory', cpu_ram: 'CPU only',
                    tiered_gpu_ram_ssd: 'GPU, memory and disk'};
    const pretty = v => PLACES[v] || String(v || '').replace(/_/g,' ').replace(/^./, c => c.toUpperCase());
    async function details() {
      if (info) return info;
      const [hw, ver] = await Promise.all([fetch('/api/hardware').then(r => r.json()).catch(() => ({})),
                                           fetch('/api/update-check').then(r => r.json()).catch(() => ({}))]);
      info = {gpu: hw.gpu_name && hw.gpu_backend !== 'cpu' ? hw.gpu_name : null, cpu: hw.cpu_name || null,
              app: ver.app || null, build: ver.build || null};
      return info;
    }
    function text(r, names) {
      const model = (allModels.find(m => m.model.id === r.model_id)?.model.name || r.model_id).replace(/\s+Instruct$/i, '');
      const run = r.duration_s ? (r.duration_s/60)+'-minute run' : 'Quick baseline, one run';
      const gpu = r.detected_vram_gib ? `${names && info.gpu ? info.gpu + ' · ' : 'GPU · '}${fmt(r.detected_vram_gib)} GB VRAM` : 'No GPU used';
      const cpu = `${names && info.cpu ? info.cpu.replace(/\s+\d+-Core Processor$/i,'') + ' · ' : ''}${r.ram_gib} GB RAM · ${r.os}`;
      const cache = r.kv_quant === 'f16' ? 'FP16' : String(r.kv_quant || '').toUpperCase();
      return {model, speed: fmt(r.decode_tok_s), run,
        stats: [['First token', fmt(r.first_token_ms)+' ms'], ['Model load', fmt(r.load_s)+' s'],
                ['Chat checks', r.chat_checks_passed+' / '+r.chat_checks_total]],
        hardware: [gpu, cpu],
        settings: `${pretty(r.placement)} · ${Number(r.context_length).toLocaleString()}-token context · ${cache} cache · ${r.threads} threads` +
          (r.image_projector_loaded ? ' · image projector loaded' : ''),
        footer: [run, info.app ? 'Vulcaris '+info.app : 'Vulcaris', info.build ? 'llama.cpp '+info.build : null,
                 new Date().toLocaleDateString(undefined,{month:'short',year:'numeric'})].filter(Boolean).join(' · ')};
    }
    function draw(t) {
      const c = document.createElement('canvas'); c.width = W; c.height = H;
      const g = c.getContext('2d');
      const css = getComputedStyle(document.documentElement);
      const accent = css.getPropertyValue('--accent').trim() || '#c2521f';
      const font = (w, px) => `${w} ${px}px "Segoe UI", system-ui, sans-serif`;
      g.fillStyle = '#fbf8f4'; g.fillRect(0,0,W,H);
      g.fillStyle = accent; g.fillRect(0,0,W,10);
      g.fillStyle = '#1d2327'; g.font = font(700,26); g.fillText('Vulcaris', 64, 74);
      g.fillStyle = '#5b666c'; g.font = font(400,22); g.fillText('Local AI on this PC · measured, not estimated', 190, 74);
      g.fillStyle = '#1d2327'; g.font = font(650,44);
      let model = t.model; while (g.measureText(model).width > W - 128 && model.length > 4) model = model.slice(0,-2);
      g.fillText(model === t.model ? model : model+'…', 64, 150);
      g.fillStyle = accent; g.font = font(750,120); g.fillText(t.speed, 60, 290);
      const sw = g.measureText(t.speed).width;
      g.fillStyle = '#1d2327'; g.font = font(600,34); g.fillText('tokens/s', 76 + sw, 290);
      g.fillStyle = '#5b666c'; g.font = font(400,22); g.fillText('median writing speed', 76 + sw, 254);
      t.stats.forEach(([label, value], i) => {
        const x = 64 + i * 260;
        g.fillStyle = '#5b666c'; g.font = font(400,22); g.fillText(label, x, 360);
        g.fillStyle = '#1d2327'; g.font = font(650,36); g.fillText(value, x, 402);
      });
      g.fillStyle = '#e6e0d8'; g.fillRect(64, 440, W - 128, 2);
      g.fillStyle = '#1d2327'; g.font = font(600,26);
      t.hardware.forEach((line, i) => g.fillText(line, 64, 486 + i * 36));
      g.fillStyle = '#5b666c'; g.font = font(400,21); g.fillText(t.settings, 64, 570);
      g.font = font(400,19); g.fillText(t.footer, 64, 604);
      g.textAlign = 'right'; g.fillText('github.com/bryanbans/Vulcaris', W - 64, 604);
      return c;
    }
    async function render() {
      const id = ++drawn;
      const t = text(report, el('CardNames').checked);
      lines = [`${t.model}: ${t.speed} tokens/s median writing speed`, t.stats.map(s => s.join(' ')).join(' · '),
               ...t.hardware, t.settings, t.footer, 'Measured with Vulcaris Benchmark My PC · github.com/bryanbans/Vulcaris'];
      const canvas = draw(t);
      const out = await new Promise(resolve => canvas.toBlob(resolve, 'image/png'));
      if (id !== drawn) return;
      blob = out;
      URL.revokeObjectURL(el('CardImg').src);
      el('CardImg').src = URL.createObjectURL(blob);
      el('CardImg').alt = 'Result card: ' + lines.slice(0, 3).join('. ');
    }
    function wire() {
      wired = true;
      el('CardNames').onchange = render;
      el('CardSave').onclick = () => {
        const a = document.createElement('a');
        a.href = URL.createObjectURL(blob);
        a.download = 'vulcaris-result-'+report.model_id+'.png';
        a.click();
        setTimeout(() => URL.revokeObjectURL(a.href), 30000);
      };
      el('CardCopy').onclick = async () => {
        try { await navigator.clipboard.write([new ClipboardItem({'image/png': blob})]); el('CardStatus').textContent = 'Image copied.'; }
        catch { el('CardStatus').textContent = 'Copying images is not available here. Use Save image.'; }
      };
      el('CardText').onclick = async () => {
        try { await navigator.clipboard.writeText(lines.join('\n')); el('CardStatus').textContent = 'Text copied.'; }
        catch { el('CardStatus').textContent = 'Copying is not available here.'; }
      };
    }
    return {
      async show(r) {
        report = r && !r.phases && r.decode_tok_s ? r : null;
        el('Card').hidden = !report;
        if (!report) return;
        if (!wired) wire();
        el('CardStatus').textContent = '';
        await details();
        await render();
      },
    };
  })();
  function screening(screen) {
    el('Screen').hidden = !screen;
    el('Arms').replaceChildren();
    el('Trace').textContent = '';
    el('Answers').replaceChildren();
    el('Tasks').open = false;
    el('Confidence').textContent = '';
    if (!screen) return;
    const when = screen.recorded ? new Date(screen.recorded*1000).toLocaleString()+' · ' : '';
    const coding = screen.workload === 'coding-placement-v1';
    const current = coding || screen.workload === 'chat-placement-v2';
    const tuning = screen.protocol?.tuning;
    const candidate = tuning ? tuning.preset+' / '+(coding?'Coding':'Chat') : 'Vulcaris default';
    el('Verdict').textContent = when + screen.verdict + (current ? '. Five pairs · ten distinct checks per policy.' : '. Earlier protocol · two checks repeated five times.');
    if (tuning) el('Verdict').textContent += coding ? ' All ten Python checks were held out of tuning.' : ' Eight checks were held out of tuning.';
    el('Tasks').hidden = !current;
    if (current) {
      for (const pair of screen.pairs) {
        for (const i of [0,1]) {
          const tr = el('Answers').insertRow(), label = document.createElement('th');
          label.scope = 'row';
          label.textContent = pair.stock.events[i].check;
          tr.append(label);
          for (const arm of ['stock','candidate']) {
            const e = pair[arm].events[i];
            const result = {pass:'Pass',truncated:'Token limit',incomplete:'Incomplete',extra_text:'Extra text',mismatch:'Mismatch'};
            const cell = tr.insertCell();
            cell.textContent = (result[e.result] || (e.passed ? 'Pass' : e.finish === 'stop' ? 'Miss' : 'Incomplete'))+' · '+fmt(e.total_ms)+' ms';
            cell.toggleAttribute('data-missed',!e.passed);
          }
        }
      }
    }
    const h = screen.history;
    let confidence = 'Screening only. One session cannot establish a speed gain.';
    if (h?.invalid || h?.incomplete) {
      confidence = 'No speed conclusion. '+[
        h.invalid ? h.invalid+' '+(h.invalid===1?'run':'runs')+' missed screening requirements' : '',
        h.incomplete ? h.incomplete+' interrupted or failed' : ''
      ].filter(Boolean).join(' · ')+'.';
    } else if (h?.interval_ms) {
      const [lo,hi] = h.interval_ms;
      confidence = h.sessions+' sessions · 95% interval for warm time saved per reply: '+fmt(lo)+' to '+fmt(hi)+' ms. '+
        (lo<=0 && hi>=0 ? 'Includes zero. Direction uncertain.' : 'Positive values favor Vulcaris. Screening only.');
    } else if (h) {
      confidence = h.sessions+' of 6 qualifying sessions. Repeat after restarting Studio under comparable conditions to estimate a timing interval.';
    }
    el('Confidence').textContent = confidence;
    for (const [label,row] of [['Stock auto-fit',screen.stock],[candidate,screen.candidate]]) {
      const card = document.createElement('section'), title = document.createElement('b');
      const arm = row === screen.stock ? 'stock' : 'candidate';
      const a = screen.pairs[screen.pairs.length-1][arm].launch;
      const policy = a.fit === 'on' ? 'Auto-fit' : a.experts ? 'CPU expert split' : 'Planner';
      title.textContent = label;
      const score = document.createElement('p');
      score.className = 'checkResult';
      score.toggleAttribute('data-missed',row.passed<10);
      score.textContent = row.passed+'/10 checks passed'+(row.missed?.length?' · Missed '+row.missed.join(', '):'');
      card.append(title,score);
      for (const line of [
        ...(current ? [
          (row.correct_ms == null ? 'No correct answers' : fmt(row.correct_ms)+' ms median for correct answers')+
            (row.failed_ms ? ' · '+fmt(row.failed_ms)+' ms total on misses' : ''),
          row.min_available_gib == null ? 'Available RAM unknown' : fmt(row.min_available_gib)+' GiB minimum available RAM'+
            (row.min_available_gib<1.5 ? ' · Below desktop reserve' : '')
        ] : []),
        policy+' · '+a.context+' tokens · '+a.threads+' threads · K/V '+a.cache_k+'/'+a.cache_v,
        'Warm median '+fmt(row.median_ms)+' ms · range '+fmt(row.low_ms)+'–'+fmt(row.high_ms)+' ms'+(row.mad_ms == null ? '' : ' · MAD '+fmt(row.mad_ms)+' ms'),
        fmt(row.visible_ms)+' ms to visible text · '+fmt(row.decode)+' tok/s',
        'Peak system use · '+(row.ram == null ? 'RAM unknown' : fmt(row.ram)+' GiB RAM')+
          ' · '+(row.vram == null ? 'VRAM unknown' : fmt(row.vram)+' GiB VRAM')
      ]) {
        const p = document.createElement('p');
        p.textContent = line;
        card.append(p);
      }
      el('Arms').append(card);
    }
    el('Trace').textContent = JSON.stringify(screen,null,2);
  }
  async function refresh(action='native_status') {
    clearTimeout(timer);
    const id = ++generation;
    el('Pair').disabled = true;
    screening(null);
    if (action === 'native_cancel') stopping = true;
    if (!busy || stopping) el('Run').disabled = true;
    el('Duration').disabled = el('Model').disabled = true;
    el('Review').open = false;
    results([]);
    updateCheck(null, null);
    try {
      const preset = target && (action === 'paired' || (action === 'native' && retest))
        ? {task:target.task,choice:target.choice,timestamp:target.timestamp} : undefined;
      const data = await localRequest('/api/optimize',{action:action==='paired'?'native':action,paired:action==='paired',model_id:el('Model').value,preset,duration_s:Number(el('Duration').value)});
      if (id !== generation) return;
      retry = false;
      busy = data.running;
      if (!busy) stopping = false;
      if (busy) el('Model').value = data.model_id;
      el('Busy').hidden = el('Progress').hidden = !busy;
      const seconds = data.duration_s || 0;
      el('Duration').value = String(seconds);
      el('Duration').disabled = busy;
      el('Protocol').textContent = seconds ? 'Repeat replies under continuous load and recheck accuracy at the end.' :
        'Time nine short replies and compare early and late speeds.';
      el('Progress').max = seconds || 11;
      el('Progress').setAttribute('aria-label',seconds?'Seconds of sustained generation':'Completed checks and replies');
      if (seconds && data.elapsed_s) el('Progress').value = Math.min(seconds,data.elapsed_s);
      else if (!seconds && data.completed) el('Progress').value = data.completed;
      else el('Progress').removeAttribute('value');
      el('Model').disabled = busy || !el('Model').value;
      const setup = !ready || !el('Model').value;
      el('Run').disabled = data.tuning || stopping;
      if (target && target.settings.model_id !== el('Model').value) target = null;
      el('Pair').hidden = !!seconds || !!allModels.find(r => r.model.id === el('Model').value)?.model.mmproj_filename;
      el('Pair').textContent = target ? 'Compare '+target.choice+' with llama.cpp · 5 pairs' : 'Compare stock and Vulcaris · 5 pairs';
      el('Pair').disabled = busy || setup || data.tuning;
      if (!busy && !seconds) {
        const tuning = data.screen?.protocol?.tuning;
        const matches = !target || (tuning?.timestamp === target.timestamp && tuning.preset === target.choice &&
          data.screen.workload === (target.task === 'coding' ? 'coding-placement-v1' : 'chat-placement-v2'));
        screening(matches ? data.screen : null);
      }
      retest = !!target && !!data.history.length;
      el('Plan').hidden = !target || busy;
      if (target) {
        const s = target.settings;
        el('Target').textContent = target.choice+' ('+target.task+') / '+fmt(s.context_length)+' tokens / '+s.kv_quant+
          ' / '+s._threads+' threads / '+fmt(s.reserve_gb)+' GiB reserved';
      }
      el('Hint').textContent = (seconds ? 'Timing starts after setup and initial checks. The last reply can finish after the timer.' : '')+
        ' '+(retest ? 'Retest the preset against the same length baseline.'
        : target ? 'Run a baseline to retest the preset. For a direct llama.cpp comparison, choose five pairs. Both sides use the preset settings.'
        : 'Baseline uses 2,048 tokens and f16 cache.')+' Starting unloads the active model. Close heavy apps first.';
      el('Run').textContent = busy ? 'Stop benchmark' : setup ? 'Open setup guide'
        : retest ? 'Retest '+target.choice : data.history.length ? 'New baseline' : 'Run baseline';
      el('Note').textContent = stopping ? 'Stopping after the current operation finishes...' : data.tuning ? 'Finish the tuning comparison before benchmarking.'
        : setup && !busy ? 'Set up the engine and install a chat-capable catalog text model.'
        : data.phase || (seconds ? 'Ready for '+seconds+' seconds of continuous generation.' : 'Ready for two checks and nine timed replies.');
      if (busy && seconds && data.elapsed_s && !stopping) {
        el('Note').textContent = Math.min(seconds,data.elapsed_s)+' / '+seconds+' s - '+data.phase;
      }
      if (busy || data.tuning) timer = setTimeout(()=>refresh(),700);
      if (!busy) results(data.history,data.findings);
      if (!busy) updateCheck(data.update_check, data.update_pending, data.history?.[0]);
    } catch(e) {
      if (id !== generation) return;
      stopping = false;
      retry = true;
      el('Note').textContent = e.message;
      el('Duration').disabled = el('Model').disabled = false;
      el('Run').disabled = false;
      el('Run').textContent = 'Refresh status';
    }
  }
  async function open() {
    benchHistory.close(false);
    clearTimeout(timer);
    const id = ++generation;
    el('Run').disabled = true;
    try {
      const hw = await localRequest('/api/hardware');
      if (id !== generation) return;
      ready = !!hw.llama_server_path;
      tuning.machine(el('Machine'),hw);
      // Image models run their baseline with the projector loaded; tuned comparisons stay text-only.
      const models = allModels.map(r=>r.model).filter(m=>m.local_path && m.sha256 && m.capabilities.includes('chat')
        && (!m.mmproj_filename || (m.local_mmproj_path && !target)));
      const last = requestedModel || target?.settings.model_id || el('Model').value;
      requestedModel = null;
      el('Model').replaceChildren(...(models.length ? models.map(m=>new Option(m.name,m.id)) : [new Option('No eligible models','')]));
      const found = models.some(m=>m.id===last);
      if (found) el('Model').value = last;
      await refresh();
      if (id+1===generation && !busy && last && !found && models.length) {
        el('Note').textContent = 'That model is unavailable for this test. Choose an installed catalog text model above.';
      }
    } catch(e) {
      stopping = false;
      retry = true;
      el('Note').textContent = e.message;
      el('Run').disabled = false;
      el('Run').textContent = 'Retry';
    }
  }
  function run() {
    if (retry) return open();
    if (!busy && (!ready || !el('Model').value)) return openSetupWizard();
    return refresh(busy ? 'native_cancel' : 'native');
  }
  function save() {
    const a = document.createElement('a');
    a.href = URL.createObjectURL(new Blob([el('JSON').textContent],{type:'application/json'}));
    a.download = 'vulcaris-'+el('Model').value+el('JSON').dataset.suffix+'.json';
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  return {open,reset,tune,forPreset,forModel,run,save,metricsTable,phases,refresh};
})();

const benchHistory = (() => {
  const el = name => document.getElementById('history'+name);
  const view = document.getElementById('view-benchmark');
  const dashboard = document.getElementById('benchDashboard');
  const live = document.getElementById('benchLive');
  const date = r => new Date(r.recorded*1000).toLocaleString();
  const label = r => (r.duration_s ? r.duration_s/60+' min ' : 'Quick ')+(r.preset ? r.preset+' ('+r.tuning_task+')' : 'baseline');
  const option = r => new Option('#'+r.id+' · '+r.model_id+' · '+label(r)+' · '+date(r),r.id);
  const current = name => runs.find(r=>r.id===Number(el(name).value));
  const config = r => (r.duration_s ? r.duration_s/60+' min' : 'Quick')+' / '+r.context_length.toLocaleString()+' tokens · '+r.kv_quant+' · '+r.threads+' threads · '+
    (r.reserve_gib || 0)+' GiB reserved · '+r.planned_backend+' · '+r.gpu_layers+' GPU layers · Vulcaris '+r.app+' · '+(r.build || 'Engine build unknown');
  const matches = (a,b) => (a.duration_s||0)===(b.duration_s||0) && ['version','model_id','sha256','machine','planned_backend','context_length','kv_quant',
    'threads','gpu_layers','placement'].every(k=>a[k]===b[k]) && (a.reserve_gib||0)===(b.reserve_gib||0);
  let runs = [], generation = 0;
  function close(focus=true) {
    generation++;
    runs = [];
    for (const name of ['List','Selected','Reference','Compare','Filter','Before','After','Insight','Status','Note','Bars','Phases']) el(name).replaceChildren();
    dashboard.hidden = true;
    live.hidden = false;
    view.setAttribute('aria-labelledby','benchTitle');
    if (focus) document.getElementById('benchHistoryBtn').focus();
  }
  async function open() {
    const id = ++generation;
    dashboard.hidden = false;
    live.hidden = true;
    view.setAttribute('aria-labelledby','historyTitle');
    view.scrollTop = 0;
    el('Title').focus();
    el('Plans').hidden = true;
    el('Choices').replaceChildren();
    el('Feedback').textContent = '';
    el('Status').textContent = 'Loading local runs…';
    el('Archive').hidden = el('Selection').hidden = true;
    try {
      const data = await localRequest('/api/optimize',{action:'history'});
      if (generation !== id) return;
      runs = data.runs;
      el('Plans').hidden = !data.plans?.length;
      for (const [i,plan] of (data.plans || []).entries()) {
        const section = document.createElement('section'), label = document.createElement('p');
        const button = document.createElement('button'), s = plan.settings;
        label.textContent = plan.choice+' · '+plan.task+' · '+modelLabel(s.model_id)+' · '+s.context_length+' tokens · '+s.kv_quant+' · '+s._threads+' threads · '+s.reserve_gb+' GiB reserve';
        button.className = 'btn';
        button.textContent = i ? 'Restore previous preset' : 'Restart last preset';
        button.onclick = async () => {
          const buttons = el('Choices').querySelectorAll('button');
          buttons.forEach(b=>b.disabled=true);
          el('Feedback').textContent = 'Verifying the file and starting the model…';
          try { await tuning.launch({plan_id:plan.id}); }
          catch(e) { el('Feedback').textContent = e.message; }
          finally { buttons.forEach(b=>b.disabled=false); }
        };
        section.append(label,button);
        el('Choices').append(section);
      }
      el('Status').textContent = data.private ? 'History is off in Private Session.' : !runs.length
        ? 'No saved runs yet. Run a baseline to start tracking performance on this PC.'
        : runs.length+' of 100 local runs · Choose a run to see its closest earlier match. Private runs are excluded.';
      if (!runs.length) return;
      const models = [...new Set(runs.map(r=>r.model_id))];
      el('Filter').replaceChildren(new Option('All models',''),...models.map(name=>new Option(name,name)));
      el('Archive').hidden = el('Selection').hidden = false;
      filter();
    } catch(e) {if (generation===id) el('Status').textContent = e.message;}
  }
  function filter() {
    const model = el('Filter').value;
    const rows = runs.filter(r=>!model || model===r.model_id);
    el('Selected').replaceChildren(...rows.map(option));
    const max = Math.max(1,...rows.map(r=>r.decode_tok_s));
    el('List').replaceChildren();
    for (const r of rows) {
      const button = document.createElement('button');
      button.dataset.run = r.id;
      const cell = (main,sub) => {
        const col = document.createElement('span'), top = document.createElement('strong'), small = document.createElement('small');
        top.textContent = main;
        small.textContent = sub;
        col.append(top,small);
        button.append(col);
        return col;
      };
      cell(r.model_id,'#'+r.id+' · '+date(r));
      cell(label(r),r.context_length+' tokens · '+r.kv_quant);
      const speed = cell(r.decode_tok_s+' tok/s','');
      const track = document.createElement('span'), bar = document.createElement('i');
      track.className = 'optTrack';
      bar.style.width = (100*r.decode_tok_s/max)+'%';
      track.append(bar);
      speed.append(track);
      cell(r.chat_checks_passed+'/2','Checks');
      button.onclick = () => {
        el('Selected').value = r.id;
        choose();
        el('Selected').focus();
        el('Selection').scrollIntoView({block:'start'});
      };
      el('List').append(button);
    }
    choose();
  }
  function choose() {
    const r = current('Selected');
    for (const b of el('List').children) b.setAttribute('aria-pressed',String(Number(b.dataset.run)===r.id));
    nativeBench.phases(el('Phases'),r);
    trend(r);
    const others = runs.filter(x=>x.id!==r.id && (x.duration_s||0)===(r.duration_s||0));
    const best = others.find(x=>x.id<r.id && matches(x,r)) ||
      others.find(x=>x.id<r.id && x.model_id===r.model_id) || others[0];
    el('Reference').replaceChildren(...(others.length ? others.map(option) : [new Option('No matching test length','')]));
    el('Reference').disabled = !best;
    if (best) el('Reference').value = best.id;
    el('Restore').disabled = r.chat_checks_passed!==2;
    el('Note').textContent = r.chat_checks_passed===2
      ? 'Starting these settings replaces the active model after a compatibility check.'
      : 'Starting saved settings requires both chat checks to pass.';
    compare();
  }
  function trend(r) {
    const rows = runs.filter(x=>matches(r,x));
    const index = rows.indexOf(r);
    const start = Math.max(0,index-5);
    const recent = rows.slice(start,start+10).reverse();
    const bars = el('Bars');
    bars.replaceChildren();
    el('Trend').hidden = recent.length<3;
    if (recent.length<3) return;
    const max = Math.max(...recent.map(x=>x.decode_tok_s));
    for (const x of recent) {
      const button = document.createElement('button'), bar = document.createElement('i');
      bar.style.height = Math.round(54*x.decode_tok_s/max)+'px';
      button.dataset.id = x.id;
      button.disabled = x.id===r.id;
      button.title = date(x)+' / '+x.decode_tok_s+' tok/s'+(x.id===r.id?' (selected)':'');
      button.setAttribute('aria-label','Run '+x.id+' / '+button.title);
      button.append(x.decode_tok_s.toFixed(1),bar,'#'+x.id);
      button.onclick = () => {el('Reference').value=x.id;compare();};
      bars.append(button);
    }
  }
  function compare() {
    const r = current('Selected'), ref = current('Reference');
    for (const bar of el('Bars').children) bar.setAttribute('aria-pressed',String(Number(bar.dataset.id)===ref?.id));
    el('Before').textContent = ref ? config(ref) : '';
    const a = r.evidence?.launch;
    el('After').textContent = config(r) + (a
      ? ' · Launched '+a.threads+' threads · K/V '+a.cache_k+'/'+a.cache_v+' · GPU layers observed '+(a.observed_layers ?? 'unknown')
      : ' · Launch details unavailable');
    const table = el('Compare'), insight = el('Insight');
    table.hidden = !ref;
    insight.removeAttribute('data-alert');
    if (!ref) {
      insight.textContent = r.decode_tok_s+' tok/s · '+r.first_token_ms+' ms to first token · '+r.chat_checks_passed+'/2 checks. Repeat this test length for a comparison.';
      return;
    }
    nativeBench.metricsTable(table,r,ref,'Reference','Selected');
    const delta = 100*(r.decode_tok_s/ref.decode_tok_s-1);
    const same = matches(r,ref);
    const regression = same && r.id>ref.id && (r.decode_tok_s<=ref.decode_tok_s*.9 || r.chat_checks_passed<ref.chat_checks_passed);
    insight.toggleAttribute('data-alert',regression);
    insight.textContent = (regression ? 'Possible regression. ' : '') +
      (delta>0?'+':'')+delta.toFixed(1)+'% generation speed compared with the reference. '+
      (!same ? 'Test length, model, hardware or settings differ. Treat this as a trade-off comparison.'
       : regression ? 'Repeat under similar load to check whether the drop persists.'
       : 'Same model, hardware profile and settings. Background load can still affect results.');
  }
  async function restore() {
    const r = current('Selected');
    el('Restore').disabled = true;
    el('Note').textContent = 'Checking the model, engine and available memory…';
    try {await tuning.launch({run_id:r.id});}
    catch(e) {el('Note').textContent = e.message;}
    finally {if (current('Selected')===r) el('Restore').disabled = r.chat_checks_passed!==2;}
  }
  function privateMode() {
    if (!dashboard.hidden) close(false);
  }
  return {open,close,choose,compare,filter,restore,privateMode};
})();
