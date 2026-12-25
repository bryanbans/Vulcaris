/* Local source workspace shared by ordinary chats and the festival walkthrough. */
let pendingSources = 0;
const byId = id => document.getElementById(id);
function reserveValue() { return Number(byId('reserveInput').value) || 0; }
byId('reserveInput').value = localStorage.getItem('vulcaris_reserve') || '0';
function setReserve(value) {
  localStorage.setItem('vulcaris_reserve', value);
  onTuningChanged();
  byId('reserveNote').textContent = 'Apply tuning to launch with this target.';
}
function updateReserveNote(free) {
  const goal = reserveValue();
  byId('reserveNote').textContent = free == null ? 'Live headroom unavailable.' :
    Number(free).toFixed(1) + ' GiB free now' + (goal && free < goal ? ' · Below target. Reduce GPU offload or close another GPU app.' : '.');
}

function sourceNotice(message = '', action = null) {
  const box = byId('sourceNotice');
  box.textContent = message;
  if (!action) return;
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'btn';
  btn.style.cssText = 'margin-left:8px;padding:2px 10px;font-size:12px';
  btn.textContent = action.label;
  btn.onclick = action.run;
  box.append(' ', btn);
}

// A way forward when an image needs a model that reads images.
function imageModelAction() {
  const vm = allModels.map(r => r.model).find(m => m.local_path && m.capabilities.includes('vision')
    && (!m.mmproj_filename || m.local_mmproj_path));
  if (vm) return {label: 'Use ' + vm.name.replace(/\s+Instruct$/i, ''), run: () => {
    selectedModelId = vm.id;
    renderModelSelectors();
    sourceNotice(vm.name.replace(/\s+Instruct$/i, '') + ' is selected. Send again when ready.');
  }};
  return {label: 'Set up a model for images', run: () => setupGuide.open({task: 'vision',
    reason: 'Reading images needs a model that reads them.'})};
}

async function localRequest(path, body) {
  const response = await fetch(path, body === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok || data.error) {
    const error = new Error(data.error || response.statusText);
    error.code = data.code;
    throw error;
  }
  return data;
}

function dataUrl(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('Could not read ' + file.name));
    reader.readAsDataURL(file);
  });
}

function allSources() {
  const spaceSources = (typeof activeSpace === 'object' && activeSpace?.sources) ? activeSpace.sources : [];
  const msgSources = chatHistory.flatMap(message => message.sources || []);
  const byName = new Map();
  for (const s of [...spaceSources, ...msgSources]) {
    if (s && s.name && !byName.has(s.name)) byName.set(s.name, s);
  }
  return Array.from(byName.values());
}

async function handleFiles(fileList, targetSpaceId = null, replacements = new Map()) {
  const session = chatId;
  const files = Array.from(fileList);
  const results = [];
  switchView('chat');
  pendingSources++;
  sourceNotice(targetSpaceId ? 'Adding files to your Private Space…' : 'Reading local files…');
  const errors = [];
  try {
    for (const file of files) {
      try {
        if (file.size > 20 * 1024 * 1024) throw new Error('Choose a file smaller than 20 MiB.');
        if (/[\r\n\[\]]/.test(file.name)) throw new Error('Rename this file without brackets or line breaks.');
        const isPdf = file.name.toLowerCase().endsWith('.pdf');
        if (isPdf && session === chatId) sourceNotice('Reading ' + file.name + ' locally. Scanned pages may take longer.');
        const url = await dataUrl(file);
        let extracted;
        if (isPdf && routingMode() !== 'manual') {
          const body = {name:file.name, data:url.split(',')[1]};
          try {
            extracted = await localRequest('/api/extract-document', {...body, probe_scan:true});
          } catch (error) {
            if (error.code !== 'scan_needs_vision') throw error;
          }
          if (session !== chatId) return [];
          if (!extracted || extracted.needs_vision) {
            sourceNotice('Scanned pages detected. Choosing a local vision model…');
            try { await routeChat('', [], true, true); }
            catch (error) { error.code = 'scan_needs_vision'; throw error; }
            extracted = null;
          }
        }
        if (targetSpaceId) {
          const payload = file.type.startsWith('image/')
            ? {space_id: targetSpaceId, name: file.name, image_data_url: url}
            : {space_id: targetSpaceId, name: file.name, data: url.split(',')[1]};
          const updatedSpace = await localRequest('/api/spaces/sources/add', payload);
          if (typeof setActiveSpaceObject === 'function') setActiveSpaceObject(updatedSpace);
          const added = updatedSpace.sources?.find(source => source.name === file.name);
          if (added?.scan_notice) errors.push(file.name + ' — ' + added.scan_notice);
          continue;
        }
        const source = file.type.startsWith('image/')
          ? {name: file.name, kind: 'image', content: url}
          : extracted || await localRequest('/api/extract-document', {name: file.name, data: url.split(',')[1]});
        if (isPdf) source.pdf = url.split(',')[1];
        if (session !== chatId) return [];
        const replaced = replacements.get(file.name);
        const index = attachedContextFiles.indexOf(replaced);
        if (index === -1 && [...allSources(), ...attachedContextFiles].some(s => s.name === source.name)) {
          throw new Error('This filename is already in this chat or active Space. Rename the new copy to distinguish its citations.');
        }
        if (index === -1) attachedContextFiles.push(source);
        else attachedContextFiles[index] = source;
        results.push({file, source, needsVision: Boolean(source.needs_vision)});
        if (source.scan_notice) errors.push(file.name + ' — ' + source.scan_notice);
      } catch (error) {
        results.push({file, error: error.message, needsVision: error.code === 'scan_needs_vision'});
        errors.push(file.name + ' — ' + error.message);
      }
    }
  } finally {
    pendingSources--;
    if (targetSpaceId && typeof refreshSpacesList === 'function') {
      await refreshSpacesList();
    }
    if (session === chatId) {
      sourceNotice(errors.join(' '));
      renderContextChips();
    }
  }
  return results;
}

let taskGuideKind;
let taskGuideRevision = 0;
let guidedFiles = [];
let guidedFileSession;
let guideFileBusy = false;
let guideCases = [];
let guideConnection;
let guideBenchmarkBusy = false;

function guideStatus(message = '') { byId('guideStatus').textContent = message; }

let guidePreferred = null;
function openTaskGuide(kind, preferred = null) {
  taskGuideKind = kind;
  if (kind === 'benchmark') guidePreferred = preferred;
  taskGuideRevision++;
  const titles = {coding:'Connect a coding tool', files:'Ask about files', benchmark:'Run a benchmark'};
  for (const [name, id] of Object.entries({coding:'guideCoding', files:'guideFiles', benchmark:'guideBenchmark'})) {
    byId(id).hidden = kind !== name;
  }
  byId('taskGuideTitle').textContent = titles[kind];
  guideStatus();
  byId('taskGuide').showModal();
  byId('taskGuideTitle').focus();
  if (kind === 'coding') prepareCodingGuide();
  if (kind === 'files') {
    switchView('chat');
    if (guidedFileSession !== chatId) {
      guidedFiles = [];
      guidedFileSession = chatId;
    }
    byId('guideFilePicker').accept = byId('contextFilePicker').accept;
    renderGuidedFiles();
  }
  if (kind === 'benchmark') {
    if (guideBenchmarkBusy) guideStatus('Benchmark running…');
    else loadGuideBenchmark();
  }
}

async function openGuideAdvanced(view) {
  byId('taskGuide').close();
  switchView(view);
  if (view === 'finder') {
    await loadLibrary(byId('guideCase').value);
    for (const [target, guided] of [['caseModel','guideBenchModel'], ['caseCompare','guideBenchCompare']]) {
      const picker = byId(target);
      const id = byId(guided).value;
      if (Array.from(picker.options).some(option => option.value === id)) picker.value = id;
    }
    if (currentView === 'finder') byId('libraryCase').scrollIntoView({block:'center'});
  }
}

function guideModelReady(status, workload) {
  return status.backend_mode === 'llama-server' && status.lifecycle === 'ready' &&
    status.active_model?.capabilities.includes(workload) && (workload !== 'vision' || status.mmproj_path);
}

async function guideRecommendation(workload) {
  return localRequest('/api/recommend?workload=' + workload + '&reserve_gb=' + reserveValue());
}

async function startGuideModel(model, workload) {
  if (activeAbort || preparingSources || launchInProgress || replaying || guideBenchmarkBusy) {
    throw new Error('Wait for the current task to finish before starting another model.');
  }
  await selectAndLaunchModel(model.id, false, true);
  for (let time = 0; time < 120; time++) {
    const status = await localRequest('/api/status');
    if (status.active_model?.id === model.id && guideModelReady(status, workload)) return status;
    if (status.lifecycle !== 'loading') throw new Error(status.last_error || 'Model did not start. Use the recovery controls in chat.');
    await new Promise(resolve => setTimeout(resolve, 1000));
  }
  throw new Error('The model is still starting. Check the model in chat, then return here.');
}

async function prepareCodingGuide() {
  const revision = ++taskGuideRevision;
  const action = byId('guideModelAction');
  const info = byId('guideModelInfo');
  const client = byId('guideClient').value;
  guideConnection = null;
  byId('guideKey').value = '';
  byId('guideConfigSection').hidden = true;
  action.hidden = true;
  guideStatus();
  info.textContent = 'Checking your local model…';
  try {
    const status = await localRequest('/api/status');
    if (revision !== taskGuideRevision) return;
    if (!guideModelReady(status, 'coding')) {
      const rec = await guideRecommendation('coding');
      if (revision !== taskGuideRevision) return;
      info.textContent = rec.can_start
        ? rec.model.name + (rec.installed ? ' · Installed' : ' · ' + rec.download_gb + ' GiB download') + ' · ' + rec.plan.fit_label
        : 'Vulcaris could not find a coding model that fits this computer. Open Models to review available options.';
      action.hidden = false;
      action.disabled = false;
      const hasEngine = Boolean(hwInfo?.llama_server_path);
      action.textContent = !hasEngine ? 'Open engine setup' : !rec.can_start ? 'Browse models' : rec.installed ? 'Start recommended model' : 'Download recommended model';
      action.onclick = async () => {
        if (!hasEngine || !rec.can_start) {
          byId('taskGuide').close();
          if (!hasEngine) openSetupWizard();
          else switchView('models');
          return;
        }
        action.disabled = true;
        try {
          if (rec.installed) {
            guideStatus('Starting ' + rec.model.name + '…');
            await startGuideModel(rec.model, 'coding');
            if (revision === taskGuideRevision) await prepareCodingGuide();
          } else {
            await pullModelById(rec.model.id);
            if (revision !== taskGuideRevision) return;
            action.textContent = 'Check download again';
            action.onclick = prepareCodingGuide;
            guideStatus('Check again when the download is ready. You can review progress in Models.');
          }
        } catch (error) {
          if (revision === taskGuideRevision) guideStatus(error.message);
        } finally {
          action.disabled = false;
        }
      };
      return;
    }
    const model = status.active_model;
    const data = await localRequest('/api/integrations?model_id=' + encodeURIComponent(model.id));
    if (revision !== taskGuideRevision) return;
    const codex = client === 'Codex CLI';
    const snippet = data.snippets[codex ? 'Codex CLI (OpenAI Responses)' : 'Claude Code (Anthropic API)'];
    const modelArgument = "'" + model.id.replaceAll("'", "''") + "'";
    const clientKey = data.requires_api_key ? 'YOUR_VULCARIS_API_KEY' : 'vulcaris-local';
    const powershell = [
      "$env:ANTHROPIC_BASE_URL = '" + data.anthropic_url + "'",
      "$env:ANTHROPIC_AUTH_TOKEN = '" + clientKey + "'",
      'claude --model ' + modelArgument,
    ].join('\n');
    byId('guideConfig').textContent = codex ? snippet : powershell;
    info.textContent = model.name + ' is running locally.';
    byId('guideConfigHelp').textContent = codex
      ? 'Merge these settings into ~/.codex/config.toml, then run codex from your project.'
      : 'Run these commands from your project in PowerShell. Replace the placeholder if you set an API key.';
    if (data.requires_api_key) {
      byId('guideConfigHelp').textContent += codex ? ' Set VULCARIS_API_KEY in that terminal.' : '';
    }
    byId('guideKeyLabel').hidden = !data.requires_api_key;
    guideConnection = {client, model:model.id, endpoint:codex ? '/v1/responses' : '/v1/messages', baseline:null};
    if (!data.requires_api_key) {
      const activity = await guideActivity();
      if (revision !== taskGuideRevision) return;
      guideConnection.baseline = activity.recent[0]?.id || 0;
    }
    byId('guideConfigSection').hidden = false;
    guideStatus(data.requires_api_key ? 'Enter your Vulcaris key and check once before sending the test prompt.' : '');
  } catch (error) {
    if (revision === taskGuideRevision) {
      info.textContent = 'Could not prepare the connection.';
      guideStatus(error.message);
    }
  }
}

async function guideActivity() {
  const key = byId('guideKey').value;
  const response = await fetch('/api/activity', key ? {headers:{Authorization:'Bearer ' + key}} : {});
  if (response.status === 401) throw new Error('Enter the Vulcaris API key to check for a client response.');
  if (!response.ok) throw new Error('Could not read local API activity.');
  return response.json();
}

async function checkGuidedClient(button) {
  const check = guideConnection;
  if (!check) return;
  button.disabled = true;
  try {
    if (check.baseline == null) {
      const data = await guideActivity();
      if (check !== guideConnection) return;
      check.baseline = data.recent[0]?.id || 0;
      guideStatus('Ready to check. Send the test prompt in ' + check.client + ', then check again.');
      return;
    }
    guideStatus('Checking for a completed local response…');
    let request;
    for (let attempt = 0; attempt < 4; attempt++) {
      const data = await guideActivity();
      if (check !== guideConnection) return;
      request = data.recent.find(row => row.id > check.baseline && row.endpoint === check.endpoint &&
        row.client === check.client && row.model === check.model && !row.demo);
      if (request || attempt === 3) break;
      await new Promise(resolve => setTimeout(resolve, 600));
    }
    guideStatus(request?.outcome === 'ok'
      ? check.client + ' connected. Vulcaris served a local response.'
      : request?.outcome === 'error' ? 'The client reached Vulcaris, but the request failed. Open Advanced coding tools to inspect activity.'
      : 'No completed local response from ' + check.client + ' yet. Check the client configuration, send the test prompt, then try again.');
  } catch (error) {
    if (check === guideConnection) guideStatus(error.message);
  } finally {
    button.disabled = false;
  }
}

async function copyGuideConfig() {
  try {
    await navigator.clipboard.writeText(byId('guideConfig').textContent);
    guideStatus('Setup copied.');
  } catch {
    byId('guideConfig').focus();
    guideStatus('Clipboard unavailable. Select and copy the setup text.');
  }
}

function renderGuidedFiles() {
  const result = byId('guideFileResults');
  result.replaceChildren(...guidedFiles.map(({file,source,error}) => {
    const row = document.createElement('li');
    const ocr = source?.ocr_pages?.length || 0;
    row.textContent = file.name + ' — ' + (error || source.scan_notice ||
      (ocr ? ocr + ' scanned page(s) read. Original pages available from citations.' : 'Ready to use in chat.'));
    return row;
  }));
  result.hidden = !result.childElementCount;
  byId('guideAsk').hidden = !attachedContextFiles.length;
  byId('guideAsk').disabled = guideFileBusy;
  byId('guideScanRetry').hidden = !guidedFiles.some(file => file.needsVision);
  byId('guideVisionModels').hidden = byId('guideScanRetry').hidden;
  byId('guideScanRetry').disabled = guideFileBusy;
  byId('guidePickFiles').disabled = guideFileBusy;
}

async function addGuidedFiles(input) {
  const files = Array.from(input.files);
  input.value = '';
  if (!files.length || guideFileBusy) return;
  await importGuidedFiles(files);
}

async function importGuidedFiles(files, replacements) {
  const session = chatId;
  guideFileBusy = true;
  guideStatus('Reading files on this computer…');
  renderGuidedFiles();
  try {
    const results = await handleFiles(files, null, replacements);
    if (session !== chatId) return;
    for (const item of results) {
      const index = guidedFiles.findIndex(previous => previous.file === item.file);
      if (index === -1) guidedFiles.push(item);
      else if (item.error && guidedFiles[index].source) guidedFiles[index] = {...item, source:guidedFiles[index].source};
      else guidedFiles[index] = item;
    }
    if (taskGuideKind === 'files') guideStatus();
  } finally {
    guideFileBusy = false;
    renderGuidedFiles();
  }
}

async function retryGuidedScans() {
  if (guideFileBusy) return;
  const session = chatId;
  guideFileBusy = true;
  renderGuidedFiles();
  try {
    const status = await localRequest('/api/status');
    if (!guideModelReady(status, 'vision')) {
      const rec = await guideRecommendation('vision');
      if (!rec.can_start || !rec.installed) {
        guideStatus(rec.can_start
          ? 'Download ' + rec.model.name + ' and its projector in Models. Return here to retry with the same files.'
          : 'No compatible vision model was recommended for this computer. Check the available options in Models.');
        return;
      }
      guideStatus('Starting ' + rec.model.name + '…');
      await startGuideModel(rec.model, 'vision');
    }
    if (session !== chatId) return;
    const scans = guidedFiles.filter(item => item.needsVision);
    await importGuidedFiles(scans.map(item => item.file), new Map(scans.filter(item => item.source).map(item => [item.file.name,item.source])));
  } catch (error) {
    guideStatus(error.message);
  } finally {
    guideFileBusy = false;
    renderGuidedFiles();
  }
}

function askAboutGuidedFiles() {
  const input = byId('promptInput');
  if (!input.value.trim()) {
    input.value = 'Summarize the attached files. Cite the pages that support each key point.';
    input.dispatchEvent(new Event('input'));
  }
  byId('taskGuide').close();
  input.focus();
}

async function loadGuideBenchmark() {
  const revision = taskGuideRevision;
  byId('guideBenchRun').disabled = true;
  guideStatus('Loading benchmark cases and installed models…');
  try {
    const data = await localRequest('/api/cases');
    if (revision !== taskGuideRevision) return;
    guideCases = data.cases;
    const cases = byId('guideCase');
    const previous = guidePreferred?.caseId || cases.value;
    cases.replaceChildren(...guideCases.map(item => new Option(item.name + (item.category ? ' · ' + item.category : ''),item.id)));
    if (guideCases.some(item => item.id === previous)) cases.value = previous;
    renderGuideBenchmark();
    guideStatus();
    correctionChecks.refreshLists();
  } catch (error) {
    if (revision === taskGuideRevision) guideStatus(error.message);
  }
}

function renderGuideBenchmark() {
  const test = guideCases.find(item => item.id === byId('guideCase').value);
  if (!test) return;
  const models = allModels.map(row => row.model).filter(model => model.local_path &&
    (!test.vision || model.capabilities.includes('vision') && model.local_mmproj_path));
  for (const id of ['guideBenchModel','guideBenchCompare']) {
    const picker = byId(id);
    const previous = (id === 'guideBenchModel' && guidePreferred?.modelId) || picker.value ||
      (id === 'guideBenchModel' ? latestStatus?.active_model?.id : '');
    const available = models.filter(model => id === 'guideBenchModel' || model.id !== byId('guideBenchModel').value);
    picker.replaceChildren(...available.map(model => new Option(model.name, model.id)));
    if (id === 'guideBenchCompare') picker.prepend(new Option('One model only', ''));
    // A second model is opt-in: it means another load and more time.
    picker.value = available.some(model => model.id === previous) ? previous :
      id === 'guideBenchCompare' ? '' : picker.value;
  }
  const model = byId('guideBenchModel').value;
  const compare = byId('guideBenchCompare').value;
  const count = compare ? 2 : 1;
  const estimates = [model,compare].filter(Boolean).map(id => test.runs.find(row => row.model_id === id &&
    row.passed && row.total_elapsed_ms != null)?.total_elapsed_ms);
  const duration = estimates.length && estimates.every(Number.isFinite)
    ? ' Previous passing runs took about ' + Math.ceil(estimates.reduce((a,b)=>a+b,0)/1000) + ' seconds total.'
    : ' Duration depends on model load and hardware.';
  byId('guideBenchPlan').textContent = !model
    ? 'Install ' + (test.vision ? 'a vision model with its projector' : 'a local model') + ' in Models to run this case.'
    : (test.kind === 'coding' ? 'Checks a code edit in the isolated sandbox.' : 'Checks an answer against known source facts.') +
      ' Vulcaris will load and test ' + count + (count === 1 ? ' model.' : ' models in sequence.') + duration;
  byId('guideBenchRun').disabled = !model || guideBenchmarkBusy;
  byId('guideBenchModels').hidden = Boolean(model);
  guidePreferred = null;
  if (guideBenchmarkBusy) return;
  // Reopen the latest saved result for each selected model, read from local history.
  const result = byId('guideBenchResults');
  result.replaceChildren();
  for (const id of [model,compare].filter(Boolean)) {
    const saved = test.runs?.find(row => row.model_id === id && row.card);
    if (saved) result.append(reportCard(saved.card,'Last saved result'));
  }
  if (compare && result.children.length === 2) showComparison(test.id,model,compare,result);
  else if (!compare && result.children.length === 1) offerSecondModel(result);
  result.hidden = !result.children.length;
}

function offerSecondModel(result) {
  const picker = byId('guideBenchCompare');
  const other = [...picker.options].find(option => option.value);
  if (!other) return;
  const box = document.createElement('p');
  box.className = 'rcOffer';
  box.append('Check whether another installed model also gets this right. ');
  const button = document.createElement('button');
  button.type = 'button';
  button.className = 'btn';
  button.textContent = 'Compare with ' + other.textContent;
  button.onclick = () => {picker.value = other.value; renderGuideBenchmark(); byId('guideBenchRun').focus();};
  box.append(button);
  result.append(box);
}

async function showComparison(caseId, a, b, result) {
  const revision = taskGuideRevision;
  let data;
  try {
    data = await localRequest('/api/cases/compare?case_id=' + encodeURIComponent(caseId) +
      '&a=' + encodeURIComponent(a) + '&b=' + encodeURIComponent(b));
  } catch {return;}
  if (revision !== taskGuideRevision || byId('guideCase').value !== caseId ||
      byId('guideBenchModel').value !== a || byId('guideBenchCompare').value !== b) return;
  result.querySelector('.rcCompare')?.remove();
  const box = document.createElement('section');
  box.className = 'rcCompare ' + data.verdict;
  box.setAttribute('aria-label','Comparison');
  const title = document.createElement('strong');
  title.textContent = {one_passes:'One setup passed every check', neither_passes:'Neither passed every check',
    both_pass:'Both passed every check', inconclusive:'Not comparable yet', not_comparable:'Not comparable'}[data.verdict];
  const text = document.createElement('p');
  text.textContent = data.headline;
  box.append(title, text);
  if (data.changes.length) {
    const changed = document.createElement('p');
    changed.className = 'rcEvidence';
    changed.textContent = 'What changed · ' + data.changes.join(' · ');
    box.append(changed);
  }
  for (const note of data.notes) {
    const p = document.createElement('p');
    p.className = 'rcEvidence';
    p.textContent = note;
    box.append(p);
  }
  result.prepend(box);
}

function reportCard(card, label = '') {
  const node = (parent, tag, text, cls) => {
    const el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text != null) el.textContent = text;
    parent.append(el);
    return el;
  };
  const box = document.createElement('article');
  box.className = 'reportCard ' + card.outcome;
  const head = node(box,'header');
  node(head,'strong',card.model_name);
  node(head,'span',(label ? label + ' · ' : '') + card.task);
  const score = card.outcome === 'incomplete' ? 'Not scored · the run did not finish' :
    card.passed + ' of ' + card.attempted + (card.attempted === 1 ? ' check passed' : ' checks passed');
  const line = node(box,'p',null,'rcScore');
  node(line,'b',score);
  if (card.missed.length) line.append(' · Missed: ' + card.missed.join(', '));
  if (card.stale) node(box,'p','Outdated · the case changed after this run.','rcWarn');
  if (card.explanation) node(box,'p',card.explanation.reason,'rcExplain ' + (card.explanation.passed ? 'pass' : 'miss'));
  node(box,'p',card.next_action);
  const t = card.timing, num = v => v == null ? 'Not measured' : v.toLocaleString(undefined,{maximumFractionDigits:1}) + ' s';
  const list = node(box,'dl');
  const settings = card.settings || {};
  for (const [k,v] of [['Answer time',num(t.answer_s)],['First word',num(t.first_token_s)],
    ['Model load (separate)',num(t.load_s)],['Peak GPU memory',card.memory.label.replace(' peak GPU memory','')],
    ['Settings',[settings.context_length && settings.context_length.toLocaleString() + ' context',
      settings.kv_quant && String(settings.kv_quant).toUpperCase() + ' cache'].filter(Boolean).join(' · ') || 'Not recorded'],
    ['Recorded',card.recorded_at_utc ? new Date(card.recorded_at_utc).toLocaleString() : 'Unknown']]) {
    node(list,'dt',k);
    node(list,'dd',v);
  }
  node(box,'p',card.evidence,'rcEvidence');
  if (card.checks.length || card.answer || card.test_output) {
    const more = node(box,'details');
    node(more,'summary','Expected and received');
    if (card.checks.length) {
      const table = node(more,'table');
      const top = node(node(table,'thead'),'tr');
      for (const h of ['Check','Expected','Received','Result']) node(top,'th',h);
      const rows = node(table,'tbody');
      for (const c of card.checks) {
        const tr = node(rows,'tr',null,c.passed ? 'pass' : 'miss');
        node(tr,'td',c.field);
        node(tr,'td',typeof c.expected === 'string' ? c.expected : JSON.stringify(c.expected));
        node(tr,'td',typeof c.received === 'string' ? c.received : JSON.stringify(c.received));
        node(tr,'td',c.passed ? 'Passed' : 'Missed');
      }
    }
    // Model output is shown as text only.
    if (card.answer) {node(more,'small','Full answer'); node(more,'pre',card.answer);}
    if (card.test_output) {node(more,'small','Test output'); node(more,'pre',card.test_output);}
  }
  return box;
}

async function runGuideBenchmark() {
  if (guideBenchmarkBusy || replaying || launchInProgress || activeAbort || preparingSources) {
    guideStatus('Wait for the current task to finish before starting a benchmark.');
    return;
  }
  guideBenchmarkBusy = true;
  replaying = true;
  const revision = taskGuideRevision;
  const result = byId('guideBenchResults');
  const fields = ['guideCase','guideBenchModel','guideBenchCompare'].map(byId);
  const [caseId,model,compare] = fields.map(field => field.value);
  const settings = {reserve_gb:reserveValue(),context_length:Number(byId('ctxSelect').value),kv_quant:byId('kvSelect').value};
  for (const field of fields) field.disabled = true;
  byId('guideBenchRun').disabled = true;
  result.replaceChildren();
  result.hidden = true;
  try {
    for (const id of [model,compare].filter(Boolean)) {
      const title = allModels.find(row => row.model.id === id)?.model.name || id;
      if (revision === taskGuideRevision) guideStatus('Running ' + title + '…');
      const {card} = await localRequest('/api/cases/run',{case_id:caseId,model_id:id,...settings});
      result.append(reportCard(card,'Just now'));
      result.hidden = false;
    }
    if (revision === taskGuideRevision) guideStatus('Finished. Results are saved on this PC. Open Advanced benchmarks to export.');
  } catch (error) {
    if (revision === taskGuideRevision) guideStatus(error.message);
  } finally {
    guideBenchmarkBusy = false;
    replaying = false;
    for (const field of fields) field.disabled = false;
    const kept = [...result.children].filter(node => node.classList.contains('reportCard'));
    try {
      const data = await localRequest('/api/cases');
      if (revision === taskGuideRevision) guideCases = data.cases;
    } catch {}
    renderGuideBenchmark();
    if (kept.length) {
      result.replaceChildren(...kept);
      result.hidden = false;
      if (kept.length === 2) showComparison(caseId,model,compare,result);
      else if (!compare) offerSecondModel(result);
    }
    await pollStatus();
  }
}

byId('taskGuide').addEventListener('close', () => {
  taskGuideRevision++;
  byId('guideKey').value = '';
  guideConnection = null;
});
byId('guideFiles').addEventListener('dragover', event => event.preventDefault());
byId('guideFiles').addEventListener('drop', event => {
  event.preventDefault();
  if (!guideFileBusy && event.dataTransfer.files.length) importGuidedFiles(Array.from(event.dataTransfer.files));
});

function sourceLabel(source) {
  if (!source.pages) return source.name + ' · image';
  const ocr = source.ocr_pages?.length ? ' · ' + source.ocr_pages.length + ' OCR' : '';
  return source.name + ' · ' + source.pages.length + ' pg' + ocr + ' · ~' + source.estimated_tokens.toLocaleString() + ' tokens';
}

function renderContextChips() {
  const box = byId('attachedChips');
  box.replaceChildren();
  box.classList.toggle('hidden', !attachedContextFiles.length);
  attachedContextFiles.forEach((source, index) => {
    const chip = document.createElement('span');
    chip.className = 'att-chip';
    const inspect = document.createElement('button');
    inspect.textContent = sourceLabel(source);
    inspect.onclick = () => inspectSource(source, 1);
    const remove = document.createElement('button');
    remove.textContent = '×';
    remove.setAttribute('aria-label', 'Remove ' + source.name);
    remove.onclick = () => { attachedContextFiles.splice(index, 1); renderContextChips(); };
    chip.append(inspect, remove);
    box.append(chip);
  });
}

let sourceRevision = 0;
function inspectSource(source, page, claim = '') {
  const dialog = byId('sourceDialog');
  byId('sourceHeading').textContent = source.name;
  const textLabel = source.ocr_pages?.includes(page) ? 'OCR text' : 'Extracted text';
  byId('sourcePage').textContent = source.pages ? textLabel + ' · Page ' + page + ' of ' + source.pages.length : 'Original image';
  const body = byId('sourceBody');
  body.replaceChildren();
  const revision = ++sourceRevision;
  byId('originalContent').replaceChildren();
  const original = byId('originalPage');
  const canRenderPdf = Boolean(source.pdf || (source.has_pdf && source.space_id));
  original.hidden = !canRenderPdf;
  original.disabled = false;
  original.textContent = 'View original PDF page';
  original.onclick = async () => {
    original.disabled = true;
    try {
      const data = source.pdf
        ? await localRequest('/api/document-page', {data:source.pdf, page})
        : await localRequest('/api/spaces/document-page', {space_id:source.space_id, name:source.name, page});
      if (revision !== sourceRevision) return;
      const image = document.createElement('img');
      image.alt = source.name + ', page ' + page;
      image.src = data.image;
      byId('originalContent').append(image);
      original.hidden = true;
      image.scrollIntoView({block:'nearest'});
    } catch (e) { if (revision === sourceRevision) {original.textContent = e.message; original.disabled = false;} }
  };
  if (source.pages) {
    const text = source.pages[page-1] || 'No readable text on this page.';
    const terms = [...claim.matchAll(/["“]([^"”]{4,140})["”]|\b(\d{1,2}:\d{2})\b/g)].map(m => m[1] || m[2]);
    const exact = terms.find(term => text.includes(term));
    if (exact) {
      const at = text.indexOf(exact);
      const mark = document.createElement('mark'); mark.textContent = exact;
      body.append(document.createTextNode(text.slice(0,at)), mark, document.createTextNode(text.slice(at+exact.length)));
    } else body.textContent = text;
  }
  else {
    const image = document.createElement('img');
    image.alt = source.name;
    image.src = source.content;
    const bounds = source.region;
    if (bounds && claim.includes(bounds.label) && source.name === 'Board.png') {
      const figure = document.createElement('div');
      figure.className = 'board-region';
      const outline = document.createElement('span');
      outline.setAttribute('aria-label', 'Printed start time');
      figure.append(image, outline);
      body.append(figure);
    } else body.append(image);
  }
  for (const [id, offset] of [['prevSource', -1], ['nextSource', 1]]) {
    byId(id).hidden = !source.pages || page + offset < 1 || page + offset > source.pages.length;
    byId(id).onclick = () => inspectSource(source, page + offset);
  }
  body.scrollTop = 0;
  if (!dialog.open) dialog.showModal();
}

// Only issue labels for pages passed to this turn. Never repair a guessed filename.
function pageCitations(pages, sources) {
  const names = new Map();
  const labels = new Map();
  for (const {name, page} of pages) {
    if (!Number.isSafeInteger(page) || page < 1 || !name || /[\[\]\r\n]/.test(name)) continue;
    const candidates = sources.filter(s => s.name === name && (!s.ref || s.page === page));
    if (candidates.length !== 1) continue;
    const source = candidates[0];
    if (!source.ref && (!Array.isArray(source.pages) || page > source.pages.length)) continue;
    if (!names.has(name)) names.set(name, names.size + 1);
    labels.set('[D' + names.get(name) + 'P' + page + ']', '[Source: ' + name + ', p. ' + page + ']');
  }
  return {
    instruction: labels.size ? '\nAfter each document fact, copy the supporting page ID including square brackets. Use only the relevant IDs from this list: ' + [...labels.keys()].join(' ') + '. Never cite unrelated pages.' : '',
    header({name, page}) {
      const key = '[D' + names.get(name) + 'P' + page + ']';
      return labels.has(key) ? key + ' ' + name : 'Unlabeled passage';
    },
    expand(text) {
      if (!labels.size) return text;
      // Keep examples, code and existing source tags literal. Never expand partial streamed labels.
      return text.replace(/```[\s\S]*?(?:```|$)|`[^`\n]*(?:`|$)|\[Source:[^\]\n]*\]|\[D\d+P\d+\]/g,
        token => labels.get(token) || token);
    }
  };
}

function appendCitations(parent, text, sources) {
  for (const token of text.split(/(\[Source:\s*[^\]\n]+\]|\[D\d+P\d+\])/gi)) {
    const match = /^\[Source:\s*(.+?)(?:,\s*p\.\s*(\d+))?\]$/i.exec(token);
    const matches = match && sources.filter(s => s.name === match[1] && (!s.ref || s.page === Number(match[2])));
    const source = matches?.length === 1 ? matches[0] : null;
    const page = Number(match?.[2] || 1);
    if (source?.ref && match[2] && page === source.page) {
      const b = document.createElement('button');
      b.className = 'source-link';
      b.textContent = token;
      b.onclick = () => knowledge.inspect(source, parent.textContent.replace(token, ''));
      parent.append(b);
    } else if (source && !source.ref && (source.pages ? match[2] && page >= 1 && page <= source.pages.length : !match[2])) {
      const button = document.createElement('button');
      button.className = 'source-link';
      button.textContent = token;
      button.onclick = () => {
        const line = parent.textContent.split('\n').find(line => line.includes(token)) || '';
        inspectSource(source, page, line.replace(token, ''));
      };
      parent.append(button);
    } else if (sources.length && (match || /^\[D\d+P\d+\]$/i.test(token))) {
      const unresolved = document.createElement('span');
      unresolved.className = 'unresolved-source';
      unresolved.textContent = token + ' (unverified reference)';
      parent.append(unresolved);
    } else parent.append(document.createTextNode(token));
  }
}

// A reply the user stopped is kept as the partial text it showed. The model is told it was cut short.
const STOP_NOTES = {
  partial: '[Reply stopped by user before it finished.]',
  empty: '[Reply stopped by user before any text appeared.]'
};
function stoppedText(content) {
  return content.trim() ? content + '\n\n' + STOP_NOTES.partial : STOP_NOTES.empty;
}

function modelMessage(message) {
  const {role, sources} = message;
  const content = message.stopped && typeof message.content === 'string' ? stoppedText(message.content) : message.content;
  if (!sources?.length) return {role, content};
  const parts = [{type: 'text', text: content}];
  for (const source of sources) {
    if (source.pages) {
      source.pages.forEach((text, i) => parts.push({type: 'text', text: '\n[Source: ' + source.name + ', p. ' + (i+1) + ']\n' + text}));
    } else {
      parts.push({type: 'text', text: '\n[Source: ' + source.name + ']'}, {type: 'image_url', image_url: {url: source.content}});
    }
  }
  return {role, content: parts};
}

async function exportMarkdown(latest, redact = false) {
  const messages = latest ? chatHistory.filter(m => m.role === 'assistant').slice(-1) : chatHistory;
  if (!messages.length) return sourceNotice('Send a message first to export an answer.');
  const blocks = messages.map(m => {
    const text = typeof m.content === 'string' ? m.content : m.content.filter(p => p.type === 'text').map(p => p.text).join('\n');
    return '## ' + (m.role === 'user' ? 'You' : 'Vulcaris') + '\n\n' + text;
  });
  const sources = allSources();
  if (sources.length) blocks.push('## Sources\n\n' + sources.map(s => '- ' + s.name + (s.pages ? ' (' + s.pages.length + ' pages)' : ' (image)')).join('\n'));
  let fullMd = '# ' + getActiveChatTitle() + '\n\n' + blocks.join('\n\n') + '\n';
  if (redact) {
    try {
      const scrubbed = await localRequest('/api/redact', {text: fullMd});
      fullMd = scrubbed.redacted_text;
      sourceNotice(scrubbed.total_redactions
        ? `Exported with ${scrubbed.total_redactions} personal identifier(s) masked locally.`
        : 'Exported (no SSNs, account IDs, emails, or phone numbers detected).');
    } catch (e) {
      return sourceNotice('Could not mask personal IDs: ' + e.message);
    }
  }
  const blob = new Blob([fullMd], {type: 'text/markdown;charset=utf-8'});
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  const suffix = redact ? '-redacted.md' : '.md';
  a.download = (latest ? 'Vulcaris-answer' : 'Vulcaris-chat') + suffix;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}

const routingHelp = {
  automatic: 'Match each message to an installed model using the task, memory fit and local tests.',
  fastest: 'Prefer GPU residency and measured generation speed. Unmeasured models use a size estimate.',
  quality: 'Favor passing coding results, model capacity and cache precision, even if responses take longer.',
  manual: 'Keep the model selected at the top of Chat. Select a vision model before importing scans.'
};
// Manual mode warns about scans only when the chosen model cannot read images.
function routingText(mode) {
  const model = mode === 'manual' && typeof selectedEntry === 'function' ? selectedEntry()?.model : null;
  const sees = model?.capabilities?.includes('vision') && (!model.mmproj_filename || model.local_mmproj_path);
  return sees ? 'Keep the model selected at the top of Chat.' : routingHelp[mode];
}
function routingMode() { return byId('routingMode').value; }
function initRouting() {
  const value = localStorage.getItem('vulcaris_routing');
  const local = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  byId('routingMode').value = local && Object.hasOwn(routingHelp, value) ? value : local ? 'automatic' : 'manual';
  byId('routingMode').disabled = !local;
  byId('routingMode').title = routingHelp[routingMode()];
}
function setRoutingMode(mode) {
  const menu = byId('routingMode');
  menu.value = mode;
  menu.title = routingText(mode);
  localStorage.setItem('vulcaris_routing', mode);
  byId('routeInfo').hidden = false;
  byId('routeInfo').open = false;
  byId('routeSummary').textContent = menu.selectedOptions[0].textContent + ' · ' + routingText(mode);
  byId('routeReason').textContent = 'Applies to Studio Chat. Choose a model in the header to switch to Manual. Projects keeps its assigned model.';
}
function chatTokens(question) {
  const chars = chatHistory.reduce((n, m) => n + (typeof m.content === 'string' ? m.content.length : 0) + 16,
    question.length + byId('sysPrompt').value.length + (activeSpace?.assistant_instructions?.length || 0));
  return Math.ceil(chars / 3);
}
// Empirical Qwen2.5-VL grid on the Windows runtime. Other projectors can differ.
function visionGridTokens(width, height) {
  const x = width / 28, y = height / 28;
  const area = x * y;
  if (area < 8 || area > 2048) {
    const scale = Math.sqrt((area < 8 ? 8 : 2048) / area);
    return Math.ceil(x * scale) * Math.ceil(y * scale) + 2;
  }
  return Math.max(1, Math.round(x)) * Math.max(1, Math.round(y)) + 2;
}

async function imageBudget(url, modelId) {
  if (!modelId.startsWith('qwen2.5-vl-') || !/^data:image\/(png|jpeg|webp|gif|bmp);base64,/i.test(url))
    return {tokens:1024, rough:true};
  const image = new Image();
  image.src = url;
  try {
    await image.decode();
    if (image.naturalWidth && image.naturalHeight)
      return {tokens:visionGridTokens(image.naturalWidth, image.naturalHeight), rough:false};
  } catch {}
  return {tokens:1024, rough:true};
}

async function routeChat(question, sources, vision, scan = false, memory = '', preview = false) {
  if (activeAbort || guideBenchmarkBusy || launchInProgress || byId('routingMode').disabled) throw Error('Wait for the current task before changing models.');
  const session = chatId, menu = byId('routingMode'), mode = menu.value;
  const info = byId('routeInfo');
  const docs = sources.filter(s => s.kind !== "image").reduce((n, s) => n + (Number(s.estimated_tokens) ||
    (s.pages || []).reduce((total, page) => total + Math.ceil(page.length / 4), 0)), 0);
  if (!preview) {
    menu.disabled = true;
    info.hidden = true;
  }
  try {
    let visual = 0;
    for (const source of sources) {
      if (source.kind === 'image') {
        const estimate = await imageBudget(source.content, visionModel()?.id || '');
        visual += estimate.tokens;
      }
    }
    if (session !== chatId || mode !== routingMode()) throw Error('Routing changed. Try again.');
    const route = await localRequest('/api/route', {
      mode, start:!preview, preset:scan ? 'vision' : byId('presetSelect').value,
      prompt:question.slice(0, 8000), vision, documents:!!sources.length, reserve_gb:reserveValue(),
      code_context:sources.some(s => /\.(py|js|ts|tsx|cpp|rs|go|java|sql)$/i.test(s.name)) ||
        (/\b(test|fix|change|update|rewrite|optimise|optimize|modify|extend)\b/i.test(question) &&
          /\x60{3}/.test(chatHistory.at(-1)?.content || '')),
      input_tokens:scan ? 2048 : chatTokens(question + memory) + (vision ? Math.max(1024, visual) : 0) + (sources.length ? 1200 : 0),
      document_tokens:docs
    });
    if (preview) return route;
    const name = allModels.find(r => r.model.id === route.model_id)?.model.name || route.model_id;
    if (session !== chatId) throw Error('Chat changed during model selection.');
    sourceNotice((route.reused ? 'Using ' : 'Starting ') + name + ' locally…');
    const deadline = Date.now() + 180000;
    let st = await localRequest('/api/status');
    while (st.lifecycle === 'loading' && Date.now() < deadline && session === chatId) {
      await new Promise(resolve => setTimeout(resolve, 300));
      st = await localRequest('/api/status');
    }
    if (session !== chatId || st.active_model?.id !== route.model_id || st.lifecycle !== 'ready' ||
        st.backend_mode !== 'llama-server' || (vision && !st.mmproj_path)) {
      throw Error(st.last_error || 'Model changed or is unavailable. Check Models and retry.');
    }
    selectedModelId = route.model_id;
    demoModelId = null;
    autoTuningModel = route.model_id;
    lastLaunchRequest = {model_id:route.model_id, context_length:route.context_length,
      reserve_gb:route.reserve_gb, runtime_profile:route.runtime_profile};
    updateStatusUI(st);
    renderModelSelectors();
    info.hidden = false;
    byId('routeSummary').textContent = name.replace(/ Instruct$/i, '') + ' · ' + route.reason;
    const plan = st.active_plan;
    const free = route.free_vram_gb == null ? 'Live VRAM unavailable' : route.free_vram_gb + ' GiB free before routing';
    byId('routeReason').textContent = [menu.selectedOptions[0].textContent, route.task,
      plan.fit_label, plan.recommended_context.toLocaleString() + ' tokens', plan.kv_quant + ' cache', free,
      plan.vram_allocated_gb + ' GiB planned on GPU',
      route.measured_tps && mode !== 'fastest' ? route.measured_tps.toFixed(1) + ' tokens/s measured' : '',
      'Local only'].filter(Boolean).join(' · ');
    return st;
  } finally {
    if (!preview) menu.disabled = false;
  }
}

function visionModel() {
  const installed = allModels.map(row => row.model).filter(m => m.local_path && m.capabilities.includes('vision'));
  return installed.find(m => m.id === selectedModelId) || installed[0];
}

async function readyForSources(images) {
  let status = await localRequest('/api/status');
  const model = status.active_model?.id === selectedModelId ? status.active_model
    : allModels.map(row => row.model).find(m => m.id === selectedModelId);
  if (images && !model?.capabilities.includes('vision'))
    throw Object.assign(Error('Manual mode keeps your model, and it does not read images.'), {action: imageModelAction()});
  if (!model?.local_path) throw Object.assign(new Error('Open Models and download ' + (images ? 'a vision model and its projector.' : 'a local model.')),
    images ? {action: imageModelAction()} : {});
  if (status.active_model?.id !== model.id || ['idle', 'error'].includes(status.lifecycle) || status.active_plan?.reserve_gb !== reserveValue() || status.backend_mode === 'demo') {
    selectedModelId = model.id;
    renderModelSelectors();
    status = await localRequest('/api/launch', {model_id: model.id, context_length: Number(byId('ctxSelect').value), kv_quant: byId('kvSelect').value, reserve_gb: reserveValue(), gpu_offload: byId('gpuToggle').checked});
  }
  const deadline = Date.now() + 120000;
  while (status.lifecycle === 'loading' && Date.now() < deadline) {
    await new Promise(resolve => setTimeout(resolve, 250));
    status = await localRequest('/api/status');
  }
  if (status.active_model?.id !== model.id || status.lifecycle !== 'ready' || status.backend_mode !== 'llama-server' || (images && !status.mmproj_path)) {
    throw new Error(status.last_error || 'Check the engine and downloaded model files in Models, then try again.');
  }
  selectedModelId = model.id;
  updateStatusUI(status);
  return status;
}

async function tryFestival() {
  if (pendingSources || activeAbort) return;
  try {
    const fixture = await localRequest('/api/festival-case');
    if (attachedContextFiles.length || byId('promptInput').value.trim()) {
      return sourceNotice('Start an empty chat to try the festival without replacing your draft.');
    }
    attachedContextFiles = fixture.sources;
    byId('promptInput').value = fixture.prompt;
    renderContextChips();
    await sendMessage();
  } catch (error) { sourceNotice(error.message); }
}

async function runVisionEvalUI() {
  const button = byId('visionEvalBtn');
  button.disabled = true;
  const note = byId('visionNote');
  note.textContent = 'Loading the vision model and checking both sources of schedule information…';
  try {
    const data = await localRequest('/api/eval-vision', {model_id: visionModel()?.id || 'qwen2.5-vl-7b', variant: byId('caseVariant').value, reserve_gb:reserveValue()});
    note.textContent = data.report.error || 'Completed on this PC.';
    await Promise.all([loadEvalHistory(), loadLibrary()]);
  } catch (error) { note.textContent = error.message; }
  finally { button.disabled = false; }
}

function renderVisionHistory(reports) {
  const list = byId('visionHistory');
  list.replaceChildren();
  for (const r of reports.filter(e => e.task === 'night-signals-v1').slice(0, 6)) {
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    const hits = Object.values(r.checks).filter(Boolean).length;
    summary.textContent = (r.passed ? 'Passed' : 'Failed') + ' · ' + hits + '/7 · ' + r.model_name + ' · ' + r.variant;
    const result = document.createElement('p');
    result.textContent = 'Total ' + (r.total_elapsed_ms / 1000).toFixed(2) + ' s · Load ' + (r.setup_ms ?? '—') + ' ms · First token ' + (r.ttft_ms ?? '—') + ' ms · Sampled peak ' + (r.peak_vram_gb ?? '—') + ' GiB VRAM';
    const checks = document.createElement('p');
    checks.textContent = Object.entries(r.checks).map(([k,v]) => (v ? '✓ ' : '× ') + k.replaceAll('_',' ')).join(' · ');
    details.append(summary, result, checks);
    if (r.error) details.append(document.createTextNode(r.error));
    list.append(details);
  }
  if (!list.children.length) list.textContent = 'No festival runs recorded yet.';
}
let caseLibrary = {cases:[], community:[]};
let replaying = false;

const pythonCaseFilename = /^[A-Za-z_][A-Za-z0-9_]{0,60}\.py$/;
let caseDraftVersion = 0;

function caseFileRows() {
  return Array.from(byId('caseFileRows').children);
}

function setCaseStatus(message, error = false) {
  const status = byId('caseError');
  status.style.color = error ? 'var(--danger)' : 'var(--accent-text)';
  status.textContent = message;
}

function updateCaseFileCount() {
  const rows = caseFileRows();
  const editable = rows.filter(row => row.querySelector('select').value === 'editable').length;
  byId('caseFileCount').textContent = rows.length + ' of 6 files · ' + editable + ' editable (1–4 required)';
  byId('addCaseFileBtn').disabled = rows.length >= 6;
}

function appendCaseFile(name, content, editable, starter) {
  const row = document.createElement('div');
  row.className = 'case-file-row';
  row.dataset.starter = starter ? 'yes' : 'no';
  row.innerHTML = '<div class="case-file-fields"><label>Filename<input maxlength="64" placeholder="solution.py"></label>'
    + '<label>Model access<select><option value="editable">Editable by model</option>'
    + '<option value="readonly">Read-only caller / helper</option></select></label>'
    + '<button type="button" class="btn">Remove</button></div>'
    + '<details><summary>Edit starter code</summary><label>Python source<textarea rows="5" maxlength="32768"></textarea></label></details>';
  const filename = row.querySelector('input');
  filename.value = name;
  row.querySelector('textarea').value = content;
  row.querySelector('select').value = editable ? 'editable' : 'readonly';
  const remove = row.querySelector('button');
  remove.setAttribute('aria-label', 'Remove ' + (name || 'file'));
  filename.addEventListener('input', () => remove.setAttribute('aria-label', 'Remove ' + (filename.value || 'file')));
  row.addEventListener('change', updateCaseFileCount);
  remove.onclick = () => {
    row.remove();
    caseDraftVersion++;
    setCaseStatus('');
    updateCaseFileCount();
    byId('addCaseFileBtn').focus();
  };
  byId('caseFileRows').append(row);
  updateCaseFileCount();
  return filename;
}

function resetCaseFiles(sources = []) {
  caseDraftVersion++;
  byId('caseFileRows').replaceChildren();
  if (sources.length) {
    sources.forEach((source, index) => appendCaseFile(source.name, source.pages.join('\n'), index === 0, true));
  } else {
    appendCaseFile('solution.py', '', true, false);
  }
}

function addBlankCaseFile() {
  if (caseFileRows().length >= 6) return;
  const canEdit = caseFileRows().filter(row => row.querySelector('select').value === 'editable').length < 4;
  caseDraftVersion++;
  appendCaseFile('', '', canEdit, false).focus();
}

async function attachCaseFiles(files) {
  const version = caseDraftVersion;
  const rows = caseFileRows();
  const placeholder = rows.length === 1 && rows[0].dataset.starter === 'no'
    && rows[0].querySelector('input').value === 'solution.py'
    && !rows[0].querySelector('textarea').value
    && rows[0].querySelector('select').value === 'editable';
  const existing = placeholder ? [] : rows;
  try {
    if (existing.length + files.length > 6) throw new Error('Choose up to six Python files in total.');
    const names = new Set(existing.map(row => row.querySelector('input').value.trim().toLowerCase()));
    const loaded = [];
    for (const file of files) {
      if (!pythonCaseFilename.test(file.name)) throw new Error('Use Python module filenames such as solution.py.');
      if (names.has(file.name.toLowerCase())) throw new Error('A file named ' + file.name + ' already exists.');
      if (file.size > 128 * 1024) throw new Error(file.name + ' exceeds the starter code limit.');
      const content = new TextDecoder('utf-8', {fatal: true}).decode(await file.arrayBuffer());
      if (content.length > 32768) throw new Error(file.name + ' exceeds the starter code limit.');
      loaded.push({name: file.name, content});
      names.add(file.name.toLowerCase());
    }
    if (version !== caseDraftVersion || !byId('caseDialog').open) return;
    if (placeholder) rows[0].remove();
    const needsEditable = !existing.some(row => row.querySelector('select').value === 'editable');
    loaded.forEach((file, index) => appendCaseFile(file.name, file.content, needsEditable && index === 0, true));
    caseDraftVersion++;
    setCaseStatus('Files attached. Review which files the model may edit.');
  } catch (e) {
    if (version === caseDraftVersion) setCaseStatus(e.message, true);
  }
}

byId('caseFilePicker').onchange = event => {
  const files = Array.from(event.target.files);
  event.target.value = '';
  if (files.length) attachCaseFiles(files);
};
const caseDropZone = byId('codingCaseFields');
caseDropZone.ondragover = event => {
  if (!event.dataTransfer.types.includes('Files')) return;
  event.preventDefault();
  caseDropZone.classList.add('dragging');
};
caseDropZone.ondragleave = event => {
  if (!caseDropZone.contains(event.relatedTarget)) caseDropZone.classList.remove('dragging');
};
caseDropZone.ondrop = event => {
  event.preventDefault();
  caseDropZone.classList.remove('dragging');
  const files = Array.from(event.dataTransfer.files);
  if (files.length) attachCaseFiles(files);
};
byId('caseForm').addEventListener('input', () => {
  caseDraftVersion++;
  setCaseStatus('');
});

async function dryRunCaseUI() {
  const version = caseDraftVersion;
  const button = byId('dryRunCaseBtn');
  button.disabled = true;
  setCaseStatus('Running checks in the isolated sandbox…');
  try {
    const result = await localRequest('/api/cases/dry-run', buildCasePayloadFromDialog());
    if (version !== caseDraftVersion || !byId('caseDialog').open) return;
    const checks = Object.entries(result.checks);
    const title = result.status === 'completed'
      ? checks.filter(([, passed]) => passed).length + ' of ' + checks.length + ' checks passed.'
      : result.detail;
    setCaseStatus(title, result.status !== 'completed');
    if (checks.length) {
      const list = document.createElement('ul');
      for (const [label, passed] of checks) {
        const item = document.createElement('li');
        item.textContent = (passed ? 'PASS  ' : 'FAIL  ') + label;
        list.append(item);
      }
      byId('caseError').append(list);
    }
  } catch (e) {
    if (version === caseDraftVersion) setCaseStatus(e.message, true);
  } finally {
    button.disabled = false;
  }
}

function syncCaseEditorMode() {
  caseDraftVersion++;
  const isCoding = byId('newCaseKind').value === 'coding';
  byId('codingCaseFields').classList.toggle('hidden', !isCoding);
  byId('verifyCaseSyntaxBtn').classList.toggle('hidden', !isCoding);
  byId('dryRunCaseBtn').classList.toggle('hidden', !isCoding);
  byId('newCaseChecksLabel').textContent = isCoding ? 'Python assertions (hidden during generation)' : 'Answer checks';
  byId('newCaseChecks').placeholder = isCoding
    ? 'parse_duration("1h 30m") == 90\nparse_duration("45m") == 45\nraises ValueError: parse_duration("-5m")'
    : 'Revised start time = 18:40\nScreen assignment = unconfirmed';
  byId('newCaseChecksHelp').textContent = isCoding
    ? 'Enter one Python check per line (expr == expected, assert ..., or raises ValueError: ...). Vulcaris withholds checks during inference and runs them inside the isolated sandbox.'
    : 'Enter one field = expected answer per line. Vulcaris asks for the fields and keeps the expected answers hidden during the run.';
  byId('caseSources').hidden = isCoding;
  byId('caseError').textContent = '';
}

function buildCasePayloadFromDialog() {
  const kind = byId('newCaseKind').value;
  if (kind === 'coding') {
    const starter_files = [];
    const editable_files = [];
    const names = new Set();
    for (const row of caseFileRows()) {
      const name = row.querySelector('input').value.trim();
      if (!pythonCaseFilename.test(name)) throw new Error('Use Python module filenames such as solution.py.');
      if (names.has(name.toLowerCase())) throw new Error('Duplicate filename: ' + name);
      names.add(name.toLowerCase());
      const content = row.querySelector('textarea').value;
      const editable = row.querySelector('select').value === 'editable';
      if (editable) editable_files.push(name);
      if (!editable || row.dataset.starter === 'yes' || content.trim()) starter_files.push({name, content});
    }
    if (editable_files.length < 1 || editable_files.length > 4) {
      throw new Error('Choose between one and four editable Python files.');
    }
    const assertions = byId('newCaseChecks').value
      .split('\n')
      .map(s => s.trim())
      .filter(s => s && !s.startsWith('#'));
    return {
      kind: 'coding',
      name: byId('newCaseName').value,
      prompt: byId('newCasePrompt').value,
      editable_files,
      starter_files,
      assertions,
    };
  }
  const checks = Object.create(null);
  for (const line of byId('newCaseChecks').value.split('\n').filter(s=>s.trim())) {
    const at = line.indexOf('=');
    const field = line.slice(0,at).trim();
    if (at <= 0 || !line.slice(at+1).trim() || Object.hasOwn(checks,field)) throw new Error('Use a distinct field = expected answer on each line.');
    checks[field] = line.slice(at+1).trim();
  }
  return {name:byId('newCaseName').value, prompt:byId('newCasePrompt').value, checks, sources:allSources()};
}

async function validateCaseDraftUI() {
  const version = caseDraftVersion;
  try {
    await localRequest('/api/cases/validate', buildCasePayloadFromDialog());
    if (version === caseDraftVersion) setCaseStatus('Checks parsed cleanly and are ready for sandboxed grading.');
  } catch (e) {
    if (version === caseDraftVersion) setCaseStatus(e.message, true);
  }
}

function openCaseEditor() {
  const question = chatHistory.filter(m => m.role === 'user').at(-1);
  if (!question) return sourceNotice('Ask a question before saving a case.');
  const prompt = typeof question.content === 'string' ? question.content : question.content.filter(p => p.type === 'text').map(p => p.text).join('\n');
  const pythonSources = [...new Map(allSources().filter(s => s.pages && pythonCaseFilename.test(s.name))
    .map(s => [s.name.toLowerCase(), s])).values()];
  const looksLikeCoding = pythonSources.length > 0 || /```(?:python|py)\b/i.test(chatHistory.map(m => typeof m.content === 'string' ? m.content : '').join('\n'));
  byId('caseHeading').textContent = 'Make a personal benchmark';
  byId('newCaseKind').value = looksLikeCoding && !allSources().some(s => s.kind === 'image' || s.name.toLowerCase().endsWith('.pdf')) ? 'coding' : 'qa';
  byId('newCasePrompt').value = prompt;
  byId('newCaseName').value = prompt.slice(0, 66);
  resetCaseFiles(pythonSources.slice(0, 6));
  byId('newCaseChecks').value = '';
  byId('caseSources').textContent = 'Saved locally with this case: ' + (allSources().map(s=>s.name).join(', ') || 'question only');
  syncCaseEditorMode();
  byId('caseDialog').showModal();
  if (pythonSources.length > 6 && byId('newCaseKind').value === 'coding') {
    setCaseStatus('Loaded six chat files. Remove a file to attach a different one.');
  }
}

function openStandaloneCodingCaseEditor() {
  byId('caseHeading').textContent = 'New personal coding case';
  byId('newCaseKind').value = 'coding';
  byId('newCaseName').value = '';
  byId('newCasePrompt').value = '';
  resetCaseFiles();
  byId('newCaseChecks').value = '';
  byId('caseSources').textContent = '';
  syncCaseEditorMode();
  byId('caseDialog').showModal();
}

byId('caseForm').onsubmit = async event => {
  event.preventDefault();
  const save = byId('saveCaseBtn');
  save.disabled = true;
  try {
    const payload = buildCasePayloadFromDialog();
    const data = await localRequest('/api/cases/save', payload);
    byId('caseDialog').close();
    switchView('finder');
    await loadLibrary(data.id);
    byId('caseNote').textContent = payload.kind === 'coding'
      ? 'Personal coding case saved locally. Choose one or two models to run it inside the isolated sandbox.'
      : 'Saved locally. Choose a model to replay this case.';
    byId('libraryCase').scrollIntoView({block:'center'});
  } catch(e) { setCaseStatus(e.message, true); }
  finally { save.disabled = false; }
};

let libraryRequest = 0;
async function loadLibrary(preferred) {
  const request = ++libraryRequest;
  try {
    const data = await localRequest('/api/cases');
    if (request !== libraryRequest) return;
    caseLibrary = data;
    const picker = byId('libraryCase');
    const selected = preferred || picker.value;
    picker.replaceChildren(...data.cases.map(c => {
      const tag = c.kind === 'coding' ? ' [Coding]' : (c.vision ? ' [Vision]' : ' [Doc]');
      return new Option(c.name + tag, c.id);
    }));
    if (data.cases.some(c=>c.id === selected)) picker.value = selected;
    renderLibraryCase();
  } catch (e) { byId('caseNote').textContent = e.message; }
}

function currentCase() { return caseLibrary.cases.find(c=>c.id===byId('libraryCase').value); }

function renderLibraryCase() {
  const c = currentCase();
  if (!c) return;
  const kindBadge = byId('caseKindBadge');
  if (kindBadge) {
    if (c.kind === 'coding') {
      kindBadge.className = 'badge accent';
      kindBadge.textContent = 'Coding · Isolated sandbox';
    } else if (c.vision) {
      kindBadge.className = 'badge';
      kindBadge.textContent = 'Vision & Docs';
    } else {
      kindBadge.className = 'badge';
      kindBadge.textContent = 'Document Q&A';
    }
  }
  const models = allModels.map(row=>row.model).filter(m=>m.local_path && (!c.vision || m.capabilities.includes('vision')));
  for (const id of ['caseModel','caseCompare']) {
    const picker = byId(id);
    const selected = picker.value;
    picker.replaceChildren(...models.map(m=>new Option(m.name,m.id)));
    if (id === 'caseCompare') picker.prepend(new Option('One model only',''));
    picker.value = models.some(m=>m.id===selected) ? selected : id==='caseCompare' ? '' : models[0]?.id || '';
  }
  byId('runCase').disabled = replaying || !models.length;
  byId('caseNote').textContent = models.length ? '' : 'Download a compatible model in Models to run this case.';
  byId('includeLabel').hidden = c.id.startsWith('night-signals-v1/');
  byId('includeCase').checked = false;
  if (byId('includeCaseText')) {
    byId('includeCaseText').textContent = c.kind === 'coding'
      ? 'Include prompt, starter code, and Python checks'
      : 'Include question, checks and source contents';
  }

  const compBox = byId('caseCompareSummary');
  if (compBox) {
    compBox.replaceChildren();
    if (c.comparison?.headline) {
      compBox.classList.remove('hidden');
      const strong = document.createElement('div');
      strong.className = 'coding-compare-headline';
      strong.textContent = c.comparison.headline;
      compBox.appendChild(strong);
    } else {
      compBox.classList.add('hidden');
    }
  }

  const best = byId('caseBest');
  best.replaceChildren();
  if (c.recommendation) {
    const r = c.recommendation;
    const heading = document.createElement('strong');
    heading.textContent = 'Lowest measured memory on this case · ' + modelLabel(r.model_id);
    const evidence = document.createElement('div');
    evidence.textContent = r.count + (r.count === 1 ? ' passing run' : ' passing runs') + ' · Median peak ' + r.peak.toFixed(2) + ' GiB · Median time ' + (r.ms/1000).toFixed(2) + ' s';
    best.append(heading,evidence);
    const use = document.createElement('button'); use.className='btn'; use.textContent='Use this setup';
    use.onclick = async () => {
      try {
        selectedModelId = r.model_id;
        byId('ctxSelect').value = String(r.settings.context_length);
        byId('kvSelect').value = r.settings.kv_quant;
        byId('reserveInput').value = String(r.settings.reserve_gb);
        setReserve(String(r.settings.reserve_gb));
        byId('gpuToggle').checked = true;
        byId('ggufInput').value = '';
        await selectAndLaunchModel(r.model_id);
      } catch(e) { byId('caseNote').textContent = e.message; }
    };
    best.append(use);
  }
  const runs = byId('caseRuns'); runs.replaceChildren();
  for (const r of c.runs) {
    const details = document.createElement('details');
    const summary = document.createElement('summary');
    const vramTxt = (typeof r.peak_vram_gb === 'number' && isFinite(r.peak_vram_gb)) ? r.peak_vram_gb.toFixed(2) + ' GiB peak' : 'VRAM unmeasured';
    const verdictTxt = r.execution_available === false ? 'Sandbox unavailable' : (r.passed ? 'Passed' : 'Failed');
    summary.textContent = verdictTxt + ' · ' + modelLabel(r.model_id) + ' · ' + ((r.total_elapsed_ms || 0)/1000).toFixed(2) + ' s · ' + vramTxt;
    const checks = document.createElement('p');
    checks.textContent = Object.entries(r.checks || {}).map(([key,ok])=>(ok?'✓ ':'× ')+key).join(' · ');
    const answer = document.createElement('pre');
    answer.textContent = [r.error, r.answer, r.test_output ? ('--- Sandbox unittest output ---\n' + r.test_output) : ''].filter(Boolean).join('\n\n');
    details.append(summary,checks,answer);
    if (r.settings?.reserve_gb) details.append(document.createTextNode('Headroom target ' + r.settings.reserve_gb + ' GiB · ' + (r.reserve_met === null ? 'unmeasured' : r.reserve_met ? 'met in samples' : 'below target in samples')));
    runs.append(details);
  }
  const community = byId('communityRuns'); community.replaceChildren();
  for (const r of caseLibrary.community) {
    const p = document.createElement('p');
    const title = caseLibrary.cases.find(x => x.id===r.case_id)?.name || 'Private case ' + r.case_id.slice(0,10);
    p.textContent = title + ' · ' + r.gpu + ' (' + (r.vram_gb ?? '—') + ' GiB) · ' + modelLabel(r.model_id) + ' · ' + (r.passed ? 'Passed' : 'Failed') + ' · ' + (r.total_elapsed_ms == null ? 'time unavailable' : (r.total_elapsed_ms/1000).toFixed(2)+' s') + ' · Imported, unverified';
    community.append(p);
  }
  if (!community.children.length) community.textContent = 'Import a bundle to see results from another PC.';
}

async function replayCase() {
  if (replaying) return;
  const id = byId('libraryCase').value;
  const ids = [...new Set([byId('caseModel').value,byId('caseCompare').value].filter(Boolean))];
  replaying = true;
  byId('runCase').disabled = true;
  const settings = {reserve_gb:reserveValue(),context_length:Number(byId('ctxSelect').value),kv_quant:byId('kvSelect').value};
  try {
    for (const [index,model] of ids.entries()) {
      byId('caseNote').textContent = 'Running ' + model + ' (' + (index+1) + ' of ' + ids.length + ')…';
      await localRequest('/api/cases/run',{case_id:id,model_id:model,...settings});
    }
    await Promise.all([loadLibrary(id),loadEvalHistory(),pollStatus()]);
    byId('caseNote').textContent = 'Finished. Open a run to inspect its checks and answer.';
  } catch(e) { byId('caseNote').textContent=e.message; }
  finally { replaying=false; byId('runCase').disabled=!byId('caseModel').value; }
}

async function exportCaseFile() {
  try {
    const bundle = await localRequest('/api/cases/export',{case_id:byId('libraryCase').value,include_sources:byId('includeCase').checked});
    const url = URL.createObjectURL(new Blob([JSON.stringify(bundle,null,2)],{type:'application/json'}));
    const a = document.createElement('a'); a.href=url;a.download='Vulcaris-case-'+bundle.case_id.replace('/','-').slice(0,24)+'.json';a.click();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    byId('caseNote').textContent = bundle.case ? 'Export includes the question, checks and source contents.' : 'Export contains the case ID and redacted measurements.';
  } catch(e) { byId('caseNote').textContent=e.message; }
}

async function importCaseFile(input) {
  try {
    const file = input.files[0];
    if (!file) return;
    if (file.size>48*1024*1024) throw new Error('Choose a bundle smaller than 48 MiB.');
    const record = await localRequest('/api/cases/import',JSON.parse(await file.text()));
    await loadLibrary(record.case_id);
    byId('caseNote').textContent = record.runs + ' community run(s) imported. ' + (record.runnable ? 'Case available to replay.' : 'The fixture was private; these measurements are reference only.');
  } catch(e) { byId('caseNote').textContent=e.message; }
  finally {input.value='';}
}

let activityBusy = false;
let activityRowsSignature = '';
let connectionRowsSignature = '';

function clearConnectionActivity() {
  byId('connectionRecent').hidden = true;
  byId('connectionRecentRows').replaceChildren();
  connectionRowsSignature = '';
}

function renderApiActivity(data) {
  const recent = data.recent || [];
  const lastExternal = recent.find(row => row.client !== 'Desktop UI' && row.outcome === 'ok');
  const connection = data.active ? data.active + ' API request(s) in flight'
    : lastExternal ? 'Last external response · ' + lastExternal.client
        + (lastExternal.demo ? ' · Demo' : '') + ' · ' + activityTime(lastExternal.timestamp)
      : 'No external responses recorded';
  byId('apiConnectionSummary').textContent = connection + ' · ' + data.requests + ' recent requests';
  if (currentView === 'connect') {
    const rows = recent.slice(0,5);
    const signature = JSON.stringify(rows);
    byId('connectionRecent').hidden = !rows.length;
    if (connectionRowsSignature !== signature) {
      connectionRowsSignature = signature;
      byId('connectionRecentRows').replaceChildren(...rows.map(buildActivityRow));
    }
  }
  byId('activityMetrics').textContent = [
    data.requests + ' recent · ' + data.active + ' in flight',
    'Median TTFT ' + (data.median_ttft_ms == null ? '—' : data.median_ttft_ms + ' ms'),
    'Median prompt ' + (data.median_prompt_tok_s == null ? '—' : data.median_prompt_tok_s + ' tok/s'),
    'Median generation ' + (data.median_generation_tok_s == null ? '—' : data.median_generation_tok_s + ' tok/s'),
    data.tool_calls + ' tool calls',
  ].join('  /  ');
  const state = recent.length
    ? 'Retains up to 50 requests in memory. Expand a request for timing and GPU headroom.'
    : 'Send a request from a coding client or Vulcaris chat to see activity here.';
  if (byId('activityState').textContent !== state) byId('activityState').textContent = state;
  byId('clearActivityBtn').disabled = !data.requests && !data.active;

  window.latestActivityRows = recent;
  const signature = JSON.stringify(recent);
  if (signature === activityRowsSignature) return;
  activityRowsSignature = signature;
  const list = byId('activityRows');
  const previous = new Map(Array.from(list.children, el => [el.dataset.id, el]));
  const wanted = new Set(recent.map(row => String(row.id)));
  for (const node of Array.from(list.children)) {
    if (!wanted.has(node.dataset.id)) node.remove();
  }
  recent.forEach((row, index) => {
    const id = String(row.id);
    if (list.children[index]?.dataset.id === id) return;
    const details = previous.get(id) || buildActivityRow(row);
    list.insertBefore(details, list.children[index] || null);
  });
}

function activityTime(timestamp) {
  return new Date(timestamp).toLocaleTimeString([], {hour: 'numeric', minute: '2-digit', second: '2-digit'});
}

function buildActivityRow(row) {
  const details = document.createElement('details');
  details.dataset.id = row.id;
  details.className = 'activity-row';
  const heading = document.createElement('summary');
  const protocols = { openai: 'OpenAI', responses: 'OpenAI Responses', anthropic: 'Anthropic' };
  const protocol = protocols[row.protocol] || row.protocol;
  const outcome = {ok: 'OK', cancelled: 'Cancelled', error: 'Error'}[row.outcome];
  heading.textContent = [activityTime(row.timestamp), row.client, protocol, outcome,
    row.tool_calls ? row.tool_calls + ' tool calls' : null,
    row.recovered_tool_calls ? row.recovered_tool_calls + ' recovered from text' : null, row.demo ? 'Demo' : null].filter(Boolean).join(' · ');
  const request = document.createElement('p');
  request.textContent = [row.endpoint, row.model || 'Model unavailable', row.stream ? 'Stream' : 'JSON',
    row.messages + ' messages', (row.input_tokens_estimated ? '≈' : '') + row.input_tokens + ' input tokens',
    row.declared_tools + ' tools declared'].join(' · ');
  const timings = document.createElement('p');
  timings.textContent = [
    'TTFT ' + (row.ttft_ms == null ? '—' : row.ttft_ms + ' ms'),
    row.prompt_tok_s == null ? 'Prompt —' : 'Prompt ' + row.prompt_tok_s + ' tok/s',
    row.generation_tok_s == null ? 'Generation —'
      : (row.generation_estimated ? '≈' : '') + row.generation_tok_s + ' tok/s',
    row.draft_tokens ? 'Speculative ' + row.draft_accepted + '/' + row.draft_tokens + ' accepted ('
      + Math.round(row.draft_accepted / row.draft_tokens * 100) + '%)' : null,
    row.elapsed_ms + ' ms total',
    row.vram_free_gib == null ? 'VRAM unavailable' : row.vram_free_gib.toFixed(2) + ' GiB free',
  ].filter(Boolean).join(' · ');
  details.append(heading, request, timings);
  return details;
}

async function refreshApiActivity() {
  if (activityBusy || !['monitor', 'connect'].includes(currentView)) return;
  activityBusy = true;
  try {
    const key = currentView === 'connect' ? byId('connectionKey').value : '';
    if (currentView === 'connect' && connectionData?.requires_api_key) {
      if (!key) {
        clearConnectionActivity();
        byId('apiConnectionSummary').textContent = 'Enter your API key to see local activity';
        return;
      }
      const response = await fetch('/api/activity',{headers:{Authorization:'Bearer '+key}});
      if (!response.ok) throw new Error(response.status === 401 ? 'API key rejected' : 'Could not read API activity');
      renderApiActivity(await response.json());
    } else renderApiActivity(await localRequest('/api/activity'));
  } catch (e) {
    if (currentView === 'connect') clearConnectionActivity();
    const message = 'API activity unavailable. ' + e.message;
    if (byId('activityState').textContent !== message) byId('activityState').textContent = message;
    byId('apiConnectionSummary').textContent = currentView === 'connect' ? message : 'API activity unavailable';
  } finally {
    activityBusy = false;
  }
}

async function clearApiActivity() {
  if (activityBusy) return;
  activityBusy = true;
  byId('clearActivityBtn').disabled = true;
  try {
    renderApiActivity(await localRequest('/api/activity/clear', {}));
  } catch (e) {
    byId('activityState').textContent = 'Could not clear activity. ' + e.message;
    byId('clearActivityBtn').disabled = false;
  } finally {
    activityBusy = false;
  }
}

/* ==========================================================================
   Airlock Offline Shield, Private Spaces, Working Brief & Second Opinion
   ========================================================================== */
let airlockState = {
  airlock_locked: false,
  ephemeral_mode: false,
  device_offline: false,
  loopback_only: true,
  bound_host: '127.0.0.1',
  external_chat_bytes: 0,
};
let savedSpaces = [];
let activeSpace = null;
let editingSpaceId = null;
let mcpSpaceId = null;
let mcpEntries = [];
let mcpResult = null;
let mcpBusy = false;
let samplePacks = [];
let briefMaskIds = false;

async function refreshAirlockUI() {
  try {
    const snap = await localRequest('/api/airlock');
    if (snap.ephemeral_mode !== airlockState.ephemeral_mode && chatHistory.length) temporaryChat = true;
    airlockState = snap;
    renderAirlockBadge(snap);
  } catch {}
}

function renderAirlockBadge(snap) {
  if (typeof hubPrivacy === "function") hubPrivacy(snap);
  if (snap.ephemeral_mode) benchHistory.privateMode();
  memoryPanel.privateMode(snap.ephemeral_mode);
  workflows.privacy(snap);
  knowledge.privateMode(snap.ephemeral_mode || !snap.loopback_only);
  const pill = byId('airlockPillLabel');
  const dot = byId('airlockDot');
  if (!pill || !dot) return;
  const privSuffix = snap.ephemeral_mode ? ' · Private' : '';
  byId('agentAccess').textContent = snap.ephemeral_mode || snap.airlock_locked ? 'Disabled' : 'Approval required';
  if (snap.device_offline) {
    dot.style.background = '#10b981';
    pill.textContent = 'Offline' + privSuffix;
  } else if (snap.airlock_locked) {
    dot.style.background = '#10b981';
    pill.textContent = 'Locked' + privSuffix;
  } else if (snap.loopback_only) {
    dot.style.background = 'var(--gpu)';
    pill.textContent = 'Local' + privSuffix;
  } else {
    dot.style.background = 'var(--ssd)';
    pill.textContent = snap.bound_host + privSuffix;
  }

  const lockToggle = byId('airlockLockToggle');
  if (lockToggle) lockToggle.checked = Boolean(snap.airlock_locked);
  const ephToggle = byId('ephemeralToggle');
  if (ephToggle) ephToggle.checked = Boolean(snap.ephemeral_mode);

  const netFact = byId('airlockNetFact');
  if (netFact) {
    netFact.textContent = snap.device_offline
      ? 'No connection detected'
      : snap.airlock_locked ? 'Blocked inside Vulcaris (Offline Lock ON)'
      : snap.device_offline == null ? 'Network status unavailable' : 'Network address detected';
  }
  const bindFact = byId('airlockBindFact');
  if (bindFact) bindFact.textContent = snap.bound_host + (snap.loopback_only ? ' (this PC only)' : '');
  const dirFact = byId('airlockStorageFact');
  if (dirFact && snap.storage_dir) dirFact.textContent = snap.storage_dir;
}

async function toggleAirlockLock(checkbox) {
  checkbox.disabled = true;
  try {
    const snap = await localRequest('/api/airlock', {airlock_locked: checkbox.checked});
    airlockState = snap;
    renderAirlockBadge(snap);
  } catch (e) {
    try {
      const snap = await localRequest('/api/airlock');
      airlockState = snap;
      renderAirlockBadge(snap);
    } catch {
      checkbox.checked = !checkbox.checked;
    }
    sourceNotice(e.message);
  } finally {
    checkbox.disabled = false;
  }
}

async function toggleEphemeralSession(checkbox) {
  if (activeAbort || preparingSources || pendingSources || launchInProgress) {
    checkbox.checked = !checkbox.checked;
    sourceNotice('Finish the current operation before switching privacy.');
    return;
  }
  checkbox.disabled = true;
  try {
    const snap = await localRequest('/api/airlock', {ephemeral_mode: checkbox.checked});
    airlockState = snap;
    renderAirlockBadge(snap);
    clearActiveSpace();
    newChatSession();
    sourceNotice(snap.ephemeral_mode
      ? 'Private Session ON — new messages stay in memory and are not saved to disk.'
      : 'Private Session OFF — chats save locally on this PC.');
  } catch (e) {
    checkbox.checked = !checkbox.checked;
  } finally {
    checkbox.disabled = false;
  }
}

async function loadSamplePacks() {
  try {
    const data = await localRequest('/api/sample-packs');
    samplePacks = data.packs || [];
    renderSamplePackCards();
  } catch {}
}

function renderSamplePackCards() {
  const box = byId('guidedSpacesGrid');
  if (!box) return;
  box.replaceChildren();
  for (const pack of samplePacks) {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'starter-card guided-space-card';
    const tag = document.createElement('span');
    tag.className = 'guided-persona-tag';
    tag.textContent = pack.persona;
    const title = document.createElement('span');
    title.className = 'starter-card-title';
    title.textContent = pack.title;
    const desc = document.createElement('span');
    desc.className = 'starter-card-desc';
    desc.textContent = pack.description;
    const filesLine = document.createElement('span');
    filesLine.className = 'guided-files-row';
    filesLine.textContent = (pack.files || []).join(' · ');
    btn.append(tag, title, desc, filesLine);
    btn.onclick = () => loadSamplePackSpace(pack.id);
    box.appendChild(btn);
  }
}

async function loadSamplePackSpace(packId) {
  if (activeAbort || preparingSources) return;
  sourceNotice('Creating your local Private Space with sample files…');
  try {
    const res = await localRequest('/api/spaces/from-sample', {pack_id: packId});
    await refreshSpacesList();
    newChatSession();
    setActiveSpaceObject(res.space);
    if (res.default_mode && byId('presetSelect')) {
      byId('presetSelect').value = res.default_mode;
      applyPreset();
    }
    if (res.starter_prompt) {
      const inp = byId('promptInput');
      inp.value = res.starter_prompt;
      inp.style.height = 'auto';
      inp.style.height = Math.min(160, inp.scrollHeight) + 'px';
      inp.focus();
    }
    sourceNotice(`Loaded "${res.space.name}" with ${res.space.sources.length} local files. Press Send to analyze.`);
  } catch (e) {
    sourceNotice(e.message);
  }
}

async function refreshSpacesList() {
  try {
    const data = await localRequest('/api/spaces');
    savedSpaces = data.spaces || [];
    renderSpacesSidebar();
  } catch {}
}

function renderSpacesSidebar() {
  const list = byId('spacesSidebarList');
  if (!list) return;
  list.replaceChildren();
  const countLbl = byId('spacesCountLabel');
  if (countLbl) countLbl.textContent = savedSpaces.length ? String(savedSpaces.length) : '';

  if (!savedSpaces.length) {
    const empty = document.createElement('div');
    empty.style.cssText = 'padding:6px 10px;font-size:11.5px;color:var(--muted-2);';
    empty.textContent = 'Keep folders of PDFs, Word, & Excel files ready across chats.';
    list.appendChild(empty);
    return;
  }

  for (const sp of savedSpaces) {
    const item = document.createElement('div');
    const isAct = activeSpace?.id === sp.id;
    item.className = 'chat-item' + (isAct ? ' active' : '');
    item.onclick = () => activateSpace(sp.id);

    const top = document.createElement('div');
    top.className = 'chat-item-top';
    const title = document.createElement('span');
    title.className = 'chat-item-title';
    title.textContent = sp.name;
    const badge = document.createElement('span');
    badge.className = 'chat-item-time';
    badge.textContent = sp.source_count ? sp.source_count + ' attached' : '';
    top.append(title, badge);

    const sub = document.createElement('div');
    sub.className = 'chat-item-sub';
    sub.textContent = (sp.total_pages ? `${sp.total_pages} pg` : 'Private Space') + (sp.pin_count ? ` · ${sp.pin_count} in Brief` : '');

    const del = document.createElement('button');
    del.className = 'chat-del-btn';
    del.title = 'Delete Private Space';
    del.textContent = '×';
    del.onclick = async e => {
      e.stopPropagation();
      if (!confirm(`Delete Private Space "${sp.name}" and its linked index, pinned brief and workspace memories from this PC?`)) return;
      if (activeAbort || preparingSources || launchInProgress) return;
      const result = await fetch(`/api/spaces/${encodeURIComponent(sp.id)}`, {method:'DELETE'});
      if (!result.ok) return sourceNotice('Could not remove Space. Check privacy settings and retry.');
      if (activeSpace?.id === sp.id) { newChatSession(); clearActiveSpace(); }
      await refreshSpacesList();
    };

    item.append(top, sub, del);
    list.appendChild(item);
  }
}

function setActiveSpaceObject(spaceObj) {
  if (activeSpace?.id !== spaceObj.id) memoryPanel.reset();
  activeSpace = spaceObj;
  renderSpacesSidebar();
  renderActiveSpaceBar();
  renderBriefPane();
  assistantBuilder.starters();
  if (typeof renderLocalSetup === 'function') renderLocalSetup();
}

async function activateSpace(spaceId) {
  if (activeAbort || preparingSources) return;
  try {
    const sp = await localRequest(`/api/spaces/${encodeURIComponent(spaceId)}`);
    if (activeAbort || preparingSources) return;
    if (activeSpace?.id !== sp.id && chatHistory.length) newChatSession();
    switchView('chat');
    setActiveSpaceObject(sp);
    if (sp.default_mode && byId('presetSelect') && chatHistory.length === 0) {
      byId('presetSelect').value = sp.default_mode;
      applyPreset();
    }
    if (sp.answer_mode && chatHistory.length === 0) {
      if (spaceOutside.mode == null) spaceOutside.mode = byId('answerMode').value;
      evidence.select(sp.answer_mode);
    }
    assistantBuilder.enter(sp);
    if (typeof renderChatSidebar === 'function') renderChatSidebar();
  } catch (e) {
    sourceNotice(e.message);
  }
}

// The answer mode and model in use before an assistant changed them, restored on leaving it.
const spaceOutside = {mode: null, model: null};
function clearActiveSpace() {
  memoryPanel.reset();
  activeSpace = null;
  sourceNotice();
  if (spaceOutside.mode != null && !chatHistory.length) evidence.select(spaceOutside.mode);
  if (spaceOutside.model && typeof renderModelSelectors === 'function') { selectedModelId = spaceOutside.model; renderModelSelectors(); }
  spaceOutside.mode = spaceOutside.model = null;
  byId('briefPane')?.classList.add('hidden');
  assistantBuilder.starters();
  if (typeof renderLocalSetup === 'function') renderLocalSetup();
  renderSpacesSidebar();
  renderActiveSpaceBar();
  if (typeof renderChatSidebar === 'function') renderChatSidebar();
}

function openCreateSpaceDialog(space = null) {
  if (activeAbort || preparingSources || pendingSources) return;
  editingSpaceId = space?.id || null;
  byId('spaceDialogHeading').textContent = space ? 'Private Space settings' : 'New Private Space';
  byId('saveSpaceBtn').textContent = space ? 'Save changes' : 'Create Space';
  byId('spaceNameInput').value = space?.name || '';
  byId('spaceDescInput').value = space?.description || '';
  byId('spaceModeSelect').value = space?.default_mode || 'general';
  byId('spaceAnswerSelect').value = space?.answer_mode || 'General';
  byId('spaceAssistantInput').value = space?.assistant_instructions || '';
  const templates = savedSpaces.filter(item => item.has_assistant && item.id !== editingSpaceId);
  byId('spaceAssistantCopyLabel').classList.toggle('hidden', !templates.length);
  byId('spaceAssistantCopy').replaceChildren(new Option('Choose a Private Space', ''), ...templates.map(item => new Option(item.name, item.id)));
  byId('spaceDialogError').textContent = '';
  byId('spaceDialog').showModal();
  byId('spaceNameInput').focus();
}

async function copySpaceAssistant() {
  const select = byId('spaceAssistantCopy');
  if (!select.value) return;
  const id = select.value;
  const currentSpace = editingSpaceId;
  const input = byId('spaceAssistantInput');
  const original = input.value;
  try {
    const template = await localRequest(`/api/spaces/${encodeURIComponent(id)}`);
    if (byId('spaceDialog').open && editingSpaceId === currentSpace && select.value === id && input.value === original) {
      input.value = template.assistant_instructions || '';
    }
  } catch (e) {
    byId('spaceDialogError').textContent = e.message;
  }
}

async function saveSpaceFromDialog(ev) {
  ev.preventDefault();
  const btn = byId('saveSpaceBtn');
  btn.disabled = true;
  try {
    const sp = await localRequest('/api/spaces', {
      id: editingSpaceId,
      name: byId('spaceNameInput').value,
      description: byId('spaceDescInput').value,
      default_mode: byId('spaceModeSelect').value,
      answer_mode: byId('spaceAnswerSelect').value,
      assistant_instructions: byId('spaceAssistantInput').value,
    });
    byId('spaceDialog').close();
    await refreshSpacesList();
    if (activeAbort || preparingSources) return;
    if (activeSpace?.id !== sp.id && chatHistory.length) newChatSession();
    switchView('chat');
    setActiveSpaceObject(sp);
    if (sp.default_mode && byId('presetSelect')) {
      byId('presetSelect').value = sp.default_mode;
      applyPreset();
    }
    if (sp.answer_mode && !chatHistory.length) evidence.select(sp.answer_mode);
    sourceNotice(editingSpaceId ? `Saved "${sp.name}".` : `Created "${sp.name}". Use + Add files to attach documents.`);
  } catch (e) {
    byId('spaceDialogError').textContent = e.message;
  } finally {
    btn.disabled = false;
  }
}

function onSpaceFilesPicked(ev) {
  if (activeSpace?.id && ev.target.files?.length) {
    handleFiles(ev.target.files, activeSpace.id);
  }
  ev.target.value = '';
}

function openMcpConnector() {
  if (!activeSpace || mcpBusy) return;
  mcpSpaceId = activeSpace.id;
  mcpEntries = [];
  byId('mcpEndpoint').value = activeSpace.mcp_endpoint || '';
  byId('mcpSelection').replaceChildren();
  byId('mcpChoices').classList.add('hidden');
  byId('mcpStatus').textContent = '';
  selectMcpEntry();
  byId('mcpDialog').showModal();
}

function selectedMcpEntry() {
  return mcpEntries[byId('mcpSelection').selectedIndex - 1];
}

function selectMcpEntry() {
  const entry = selectedMcpEntry();
  mcpResult = null;
  byId('mcpPreview').classList.add('hidden');
  byId('mcpAttach').classList.add('hidden');
  byId('mcpRun').classList.toggle('hidden', !entry);
  byId('mcpDescription').textContent = entry?.description || '';
  byId('mcpDescription').classList.toggle('hidden', !entry?.description);
  byId('mcpArgumentLabel').classList.toggle('hidden', entry?.kind !== 'call');
  const properties = entry?.inputSchema?.properties || {};
  const defaults = Object.fromEntries((entry?.inputSchema?.required || []).map(key => {
    const field = properties[key] || {};
    return [key, field.default ?? ({string: '', boolean: false, number: 0, integer: 0, array: [], object: {}}[field.type] ?? null)];
  }));
  byId('mcpArguments').value = JSON.stringify(defaults, null, 2);
}

async function mcpRequest(action, body) {
  return await localRequest('/api/spaces/mcp/' + action, {space_id: mcpSpaceId, ...body});
}

async function withMcpStatus(message, work) {
  if (mcpBusy) return;
  mcpBusy = true;
  const status = byId('mcpStatus');
  const controls = [...byId('mcpDialog').querySelectorAll('button,input,select,textarea')];
  controls.forEach(control => control.disabled = true);
  status.textContent = message;
  try { await work(status); }
  catch (error) { status.textContent = error.message; }
  finally {
    mcpBusy = false;
    controls.forEach(control => control.disabled = false);
  }
}

function saveMcpEndpoint(disconnect = false) {
  const endpoint = disconnect ? '' : byId('mcpEndpoint').value.trim();
  if (!endpoint && !disconnect) {
    byId('mcpStatus').textContent = 'Enter a local Streamable HTTP endpoint.';
    return;
  }
  mcpEntries = [];
  byId('mcpChoices').classList.add('hidden');
  selectMcpEntry();
  return withMcpStatus(disconnect ? 'Disconnecting…' : 'Connecting to the local server…', async status => {
    const saved = await mcpRequest('save', {endpoint});
    if (activeSpace?.id === saved.id) setActiveSpaceObject(saved);
    byId('mcpEndpoint').value = saved.mcp_endpoint || '';
    if (disconnect) {
      status.textContent = 'Connector removed from this Space.';
      return;
    }
    const catalog = await mcpRequest('browse');
    mcpEntries = [
      ...catalog.resources.filter(item => typeof item.uri === 'string').map(item => ({...item, kind: 'read', target: item.uri})),
      ...catalog.tools.filter(item => typeof item.name === 'string').map(item => ({...item, kind: 'call', target: item.name})),
    ];
    byId('mcpSelection').replaceChildren(new Option('Choose an item'), ...mcpEntries.map(entry =>
      new Option((entry.kind === 'read' ? 'Resource · ' : 'Tool · ') + (entry.title || entry.name || entry.target))));
    byId('mcpChoices').classList.toggle('hidden', !mcpEntries.length);
    status.textContent = mcpEntries.length ? 'Connected. Choose an item to preview.' : 'Connected. No listed resources or eligible tools.';
  });
}

function runMcpEntry() {
  const entry = selectedMcpEntry();
  if (!entry || mcpBusy) return;
  mcpResult = null;
  byId('mcpPreview').classList.add('hidden');
  byId('mcpAttach').classList.add('hidden');
  return withMcpStatus('Reading from the local server…', async status => {
    let args;
    if (entry.kind === 'call') {
      try { args = JSON.parse(byId('mcpArguments').value); }
      catch { throw new Error('Enter valid JSON for the tool inputs.'); }
      if (!args || typeof args !== 'object' || Array.isArray(args)) throw new Error('Tool inputs must be a JSON object.');
    }
    const result = await mcpRequest(entry.kind, {target: entry.target, arguments: args});
    mcpResult = {...result, label: entry.name || entry.target};
    byId('mcpPreview').textContent = result.text;
    byId('mcpPreview').classList.remove('hidden');
    byId('mcpAttach').classList.remove('hidden');
    status.textContent = result.truncated ? 'Preview shortened to 32,000 characters.' : 'Preview ready.';
  });
}

function attachMcpResult() {
  if (!mcpResult || mcpBusy || activeSpace?.id !== mcpSpaceId) return;
  if (activeAbort || preparingSources || pendingSources) {
    byId('mcpStatus').textContent = 'Wait for the current chat or attachment to finish.';
    return;
  }
  const safeLabel = mcpResult.label.replace(/[\r\n\[\]/\\]/g, ' ').slice(0, 70);
  const label = 'MCP - ' + safeLabel;
  const used = new Set([...allSources(), ...attachedContextFiles].map(source => source.name));
  let name = label + '.txt';
  for (let index = 2; used.has(name); index++) name = label + ' (' + index + ').txt';
  attachedContextFiles.push({
    kind: 'document', name, pages: [mcpResult.text], estimated_tokens: Math.ceil(mcpResult.text.length / 4),
  });
  renderContextChips();
  byId('mcpDialog').close();
  sourceNotice('MCP result attached to this chat.');
}

async function removeSpaceSource(sourceName) {
  if (!activeSpace?.id) return;
  try {
    const updated = await localRequest('/api/spaces/sources/remove', {
      space_id: activeSpace.id,
      name: sourceName,
    });
    setActiveSpaceObject(updated);
    await refreshSpacesList();
  } catch (e) {
    sourceNotice(e.message);
  }
}

function renderActiveSpaceBar() {
  const bar = byId('activeSpaceBar');
  if (!bar) return;
  if (!activeSpace) {
    bar.classList.add('hidden');
    bar.replaceChildren();
    return;
  }
  bar.classList.remove('hidden');
  bar.replaceChildren();

  const topRow = document.createElement('div');
  topRow.className = 'space-bar-top';

  const left = document.createElement('div');
  left.className = 'space-bar-title-wrap';
  const badge = document.createElement('span');
  badge.className = 'badge accent';
  badge.textContent = 'Private Space';
  const title = document.createElement('strong');
  title.style.fontSize = '13px';
  title.textContent = activeSpace.name;
  const sub = document.createElement('span');
  sub.style.cssText = 'font-size:11.5px;color:var(--muted);';
  const totalPages = (activeSpace.sources || []).reduce((n, s) => n + (s.pages ? s.pages.length : 1), 0);
  sub.textContent = totalPages ? `${(activeSpace.sources || []).length} attached · ${totalPages} pages` : "";
  left.append(badge, title, sub);

  const actions = document.createElement('div');
  actions.style.cssText = 'display:flex;gap:6px;align-items:center;flex-wrap:wrap;';

  const addFilesBtn = document.createElement('button');
  addFilesBtn.type = 'button';
  addFilesBtn.className = 'btn';
  addFilesBtn.style.cssText = 'padding:4px 9px;font-size:11.5px;';
  addFilesBtn.textContent = '+ Add files';
  addFilesBtn.onclick = () => byId('spaceFilePicker').click();

  const briefBtn = document.createElement('button');
  briefBtn.type = 'button';
  briefBtn.className = 'btn primary';
  briefBtn.style.cssText = 'padding:4px 10px;font-size:11.5px;';
  const pinCnt = (activeSpace.pins || []).length;
  briefBtn.textContent = pinCnt ? `Working Brief (${pinCnt})` : 'Working Brief';
  briefBtn.onclick = () => toggleBriefPane();

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'btn';
  closeBtn.style.cssText = 'padding:4px 8px;font-size:11.5px;';
  closeBtn.title = 'Exit Space and return to general chat';
  closeBtn.textContent = 'Exit Space';
  closeBtn.onclick = () => {
    if (activeAbort || preparingSources || launchInProgress) return;
    if (chatHistory.length) newChatSession();
    clearActiveSpace();
  };

  const settingsBtn = document.createElement('button');
  settingsBtn.type = 'button';
  settingsBtn.className = 'btn';
  settingsBtn.style.cssText = 'padding:4px 8px;font-size:11.5px;';
  settingsBtn.textContent = 'Space settings';
  settingsBtn.onclick = () => openCreateSpaceDialog(activeSpace);

  const connectorBtn = document.createElement('button');
  connectorBtn.type = 'button';
  connectorBtn.className = 'btn power-only';
  connectorBtn.style.cssText = 'padding:4px 8px;font-size:11.5px;';
  connectorBtn.textContent = 'MCP connector';
  connectorBtn.onclick = openMcpConnector;

  knowledge.attach(actions);
  actions.append(addFilesBtn, briefBtn, settingsBtn, connectorBtn, closeBtn);
  topRow.append(left, actions);
  bar.appendChild(topRow);

  const chips = document.createElement('div');
  chips.className = 'attached-chips';
  for (const src of (activeSpace.sources || [])) {
    const chip = document.createElement('span');
    chip.className = 'att-chip';
    const inspectBtn = document.createElement('button');
    inspectBtn.type = 'button';
    inspectBtn.style.cssText = 'font-size:11.5px;color:var(--text-secondary);';
    inspectBtn.textContent = sourceLabel(src);
    inspectBtn.onclick = () => inspectSource(src, 1);
    const rmBtn = document.createElement('button');
    rmBtn.type = 'button';
    rmBtn.textContent = '×';
    rmBtn.title = 'Remove ' + src.name + ' from Space';
    rmBtn.onclick = () => removeSpaceSource(src.name);
    chip.append(inspectBtn, rmBtn);
    chips.appendChild(chip);
  }
  if ((activeSpace.sources || []).length) bar.appendChild(chips);
  const missing = assistantBuilder.need(activeSpace);
  if (missing) {
    const row = document.createElement('div');
    row.className = 'assistant-offer';
    row.append(missing.text);
    const go = document.createElement('button');
    go.type = 'button'; go.className = 'btn primary'; go.textContent = 'Set up';
    go.onclick = missing.open;
    row.append(go);
    bar.appendChild(row);
  }
  const meta = activeSpace.assistant;
  if (meta?.schedule && !meta.workflow && !meta.schedule_declined) {
    const offer = document.createElement('div');
    offer.className = 'assistant-offer';
    const ready = (activeSpace.sources || []).length > 0;
    offer.append(ready ? `${meta.schedule_text}, prepare a report from these files for you to review?` :
      `Add files to turn on the report ${meta.schedule_text.charAt(0).toLowerCase() + meta.schedule_text.slice(1)}.`);
    if (ready) {
      const on = document.createElement('button');
      on.type = 'button'; on.className = 'btn primary'; on.textContent = 'Turn on report';
      on.onclick = () => assistantBuilder.schedule(true);
      offer.append(on);
    }
    const no = document.createElement('button');
    no.type = 'button'; no.className = 'btn'; no.textContent = 'Not now';
    no.onclick = () => assistantBuilder.schedule(false);
    offer.append(no);
    bar.appendChild(offer);
  }
}

/* ---------- Working Brief & Checklist Drawer (+ 1-Click ID Masking) ---------- */
function toggleBriefPane(forceOpen = null) {
  const pane = byId('briefPane');
  if (!pane) return;
  const shouldOpen = forceOpen !== null ? forceOpen : pane.classList.contains('hidden');
  if (shouldOpen) {
    byId('previewPane')?.classList.add('hidden');
    pane.classList.remove('hidden');
    renderBriefPane();
  } else {
    pane.classList.add('hidden');
  }
}

async function ensureSpaceForPin() {
  if (activeSpace?.id) return activeSpace;
  const title = (typeof getActiveChatTitle === 'function' && getActiveChatTitle() !== 'New chat')
    ? getActiveChatTitle()
    : 'Personal Working Brief';
  const sp = await localRequest('/api/spaces', {
    name: title,
    description: 'Created from chat to organize takeaways, questions, and checklists.',
    default_mode: byId('presetSelect')?.value || 'general',
  });
  await refreshSpacesList();
  setActiveSpaceObject(sp);
  return sp;
}

async function pinTextToBrief(rawText, defaultCategory = 'Takeaways & Questions') {
  const selection = window.getSelection?.()?.toString()?.trim();
  const chosen = (selection && rawText.includes(selection)) ? selection : rawText.trim();
  if (!chosen) return;
  try {
    const sp = await ensureSpaceForPin();
    const cat = byId('briefCategorySelect')?.value || defaultCategory;
    const updated = await localRequest('/api/spaces/pins/add', {
      space_id: sp.id,
      text: chosen.slice(0, 6000),
      category: cat,
    });
    setActiveSpaceObject(updated);
    await refreshSpacesList();
    toggleBriefPane(true);
  } catch (e) {
    sourceNotice('Could not pin to Working Brief: ' + e.message);
  }
}

async function addManualBriefPin(ev) {
  ev.preventDefault();
  const inp = byId('briefManualInput');
  const txt = inp.value.trim();
  if (!txt) return;
  inp.disabled = true;
  try {
    const sp = await ensureSpaceForPin();
    const cat = byId('briefCategorySelect')?.value || 'Takeaways & Questions';
    const updated = await localRequest('/api/spaces/pins/add', {
      space_id: sp.id,
      text: txt,
      category: cat,
    });
    inp.value = '';
    setActiveSpaceObject(updated);
    await refreshSpacesList();
  } catch (e) {
    sourceNotice(e.message);
  } finally {
    inp.disabled = false;
  }
}

async function toggleBriefPinCheck(pinId, checked) {
  if (!activeSpace?.id) return;
  try {
    const updated = await localRequest('/api/spaces/pins/update', {
      space_id: activeSpace.id,
      pin_id: pinId,
      checked,
    });
    setActiveSpaceObject(updated);
  } catch {}
}

async function deleteBriefPin(pinId) {
  if (!activeSpace?.id) return;
  try {
    const updated = await localRequest('/api/spaces/pins/delete', {
      space_id: activeSpace.id,
      pin_id: pinId,
    });
    setActiveSpaceObject(updated);
    await refreshSpacesList();
  } catch {}
}

async function renderBriefPane() {
  const pane = byId('briefPane');
  if (!pane || pane.classList.contains('hidden')) return;
  decisionsPanel.render();
  correctionChecks.refreshLists();
  const titleEl = byId('briefSpaceTitle');
  const listEl = byId('briefItemsList');
  const maskStatus = byId('briefRedactCount');
  if (!activeSpace) {
    titleEl.textContent = 'Working Brief';
    listEl.innerHTML = '<div style="font-size:12.5px;color:var(--muted);padding:12px 0;">Pin any answer (or highlight a sentence and click <strong>Pin to Brief</strong>) to build an appointment sheet, checklist, or study guide.</div>';
    maskStatus.textContent = '';
    return;
  }

  titleEl.textContent = activeSpace.name;
  const pins = activeSpace.pins || [];
  if (!pins.length) {
    listEl.innerHTML = '<div style="font-size:12.5px;color:var(--muted);padding:12px 0;">No takeaways pinned yet. Click <strong>Pin to Brief</strong> below any Vulcaris answer, or add a checklist item above.</div>';
    maskStatus.textContent = '';
    return;
  }

  let displayTexts = pins.map(p => p.text);
  if (briefMaskIds) {
    const customRaw = (byId('briefCustomRedact')?.value || '')
      .split(',')
      .map(s => s.trim())
      .filter(Boolean);
    try {
      const joined = pins.map(p => p.text).join('\n<<<__PIN_SEP__>>>\n');
      const res = await localRequest('/api/redact', {text: joined, custom_terms: customRaw});
      displayTexts = res.redacted_text.split('\n<<<__PIN_SEP__>>>\n');
      maskStatus.textContent = res.total_redactions
        ? `Masked ${res.total_redactions} personal ID(s) locally`
        : 'Checked — 0 personal IDs detected';
    } catch {
      maskStatus.textContent = '';
    }
  } else {
    maskStatus.textContent = '';
  }

  listEl.replaceChildren();
  pins.forEach((pin, idx) => {
    const card = document.createElement('div');
    card.className = 'brief-pin-card' + (pin.checked ? ' checked' : '');

    const top = document.createElement('div');
    top.style.cssText = 'display:flex;justify-content:space-between;align-items:center;gap:8px;';
    const catLbl = document.createElement('span');
    catLbl.className = 'badge';
    catLbl.textContent = pin.category || 'Takeaway';
    const delBtn = document.createElement('button');
    delBtn.type = 'button';
    delBtn.className = 'msg-action-btn';
    delBtn.textContent = 'Remove';
    delBtn.onclick = () => deleteBriefPin(pin.id);
    top.append(catLbl, delBtn);

    const row = document.createElement('label');
    row.style.cssText = 'display:flex;align-items:flex-start;gap:8px;cursor:pointer;margin-top:6px;';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.checked = Boolean(pin.checked);
    cb.style.marginTop = '3px';
    cb.onchange = () => toggleBriefPinCheck(pin.id, cb.checked);

    const body = document.createElement('div');
    body.className = 'brief-pin-body';
    renderInlineTextInto(body, displayTexts[idx] || pin.text, allSources());
    row.append(cb, body);

    card.append(top, row);
    listEl.appendChild(card);
  });
}

function onBriefMaskToggled(cb) {
  briefMaskIds = cb.checked;
  byId('briefCustomRedactWrap')?.classList.toggle('hidden', !briefMaskIds);
  renderBriefPane();
}

async function exportOrPrintBrief(mode) {
  if (!activeSpace?.id) return sourceNotice('Pin at least one item first.');
  const customRaw = (byId('briefCustomRedact')?.value || '')
    .split(',')
    .map(s => s.trim())
    .filter(Boolean);
  try {
    const data = await localRequest('/api/spaces/brief', {
      space_id: activeSpace.id,
      redact: briefMaskIds,
      custom_terms: customRaw,
    });
    if (mode === 'copy') {
      await navigator.clipboard.writeText(data.markdown);
      sourceNotice(data.redacted
        ? `Copied Working Brief (${data.total_redactions} personal IDs masked locally).`
        : 'Copied Working Brief to clipboard.');
    } else if (mode === 'md') {
      const blob = new Blob([data.markdown], {type: 'text/markdown;charset=utf-8'});
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = (activeSpace.name.replace(/[^A-Za-z0-9_-]+/g, '-') || 'Working-Brief')
        + (data.redacted ? '-redacted.md' : '.md');
      a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    } else if (mode === 'print') {
      const win = window.open('', '_blank', 'width=820,height=900');
      if (!win) return sourceNotice('Use "Save .md" if pop-ups are disabled in this window.');
      const escaped = data.markdown
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;');
      win.document.write(
        '<!doctype html><html><head><meta charset="utf-8"><title>' + activeSpace.name + ' — Vulcaris Working Brief</title>'
        + '<style>body{font-family:Segoe UI,system-ui,sans-serif;max-width:720px;margin:36px auto;padding:0 20px;color:#111827;line-height:1.6}'
        + 'pre{white-space:pre-wrap;font-family:inherit;font-size:14px} .hdr{font-size:12px;color:#6b7280;border-bottom:1px solid #e5e7eb;padding-bottom:8px;margin-bottom:18px}</style></head>'
        + '<body><div class="hdr">Prepared privately on this PC with Vulcaris'
        + (data.redacted ? ` · Personal identifiers masked (${data.total_redactions})` : '')
        + '</div><pre>' + escaped + '</pre><script>window.print();<\/script></body></html>'
      );
      win.document.close();
    }
  } catch (e) {
    sourceNotice(e.message);
  }
}

/* ---------- 1-Click "Second Opinion" Inline Model Comparison ---------- */
function extractKeyTokensForDiff(text) {
  const moneyAndPct = [...text.matchAll(/\$[\d,]+(?:\.\d+)?|\b\d+(?:\.\d+)?%|\b\d{1,2}:\d{2}\b/g)].map(m => m[0]);
  const cites = [...text.matchAll(/\[Source:\s*([^\]\n]+)\]/gi)].map(m => m[1].trim());
  return {
    figures: [...new Set(moneyAndPct)],
    citations: [...new Set(cites)],
  };
}

function buildSecondOpinionDiffSummary(primaryText, secondText, primaryModelName, secondModelName) {
  const a = extractKeyTokensForDiff(primaryText);
  const b = extractKeyTokensForDiff(secondText);
  const sharedFigs = a.figures.filter(f => b.figures.includes(f));
  const onlyAFigs = a.figures.filter(f => !b.figures.includes(f));
  const onlyBFigs = b.figures.filter(f => !a.figures.includes(f));
  const sharedCites = a.citations.filter(c => b.citations.includes(c));

  const parts = [];
  if (sharedFigs.length) parts.push(`Both models cited matching figures (${sharedFigs.slice(0, 5).join(', ')})`);
  if (sharedCites.length) parts.push(`referenced the same source pages (${sharedCites.slice(0, 3).join('; ')})`);
  let line = parts.length ? parts.join(' and ') + '.' : 'Compare how each model framed its reasoning and source citations below.';
  if (onlyAFigs.length || onlyBFigs.length) {
    const diffs = [];
    if (onlyAFigs.length) diffs.push(`${primaryModelName} mentioned ${onlyAFigs.slice(0, 3).join(', ')}`);
    if (onlyBFigs.length) diffs.push(`${secondModelName} mentioned ${onlyBFigs.slice(0, 3).join(', ')}`);
    line += ' Numbers to double-check in sources: ' + diffs.join(' vs. ') + '.';
  }
  return line;
}

async function triggerSecondOpinion(msgRowEl, outboundSnapshot, primaryText, primaryModelId, folderRefs = [], citations) {
  if (activeAbort || preparingSources || launchInProgress) {
    return sourceNotice('Wait for the current generation to finish before running a second opinion.');
  }
  const installed = allModels.map(r => r.model).filter(m => m.local_path && m.id !== primaryModelId);
  if (!installed.length) {
    return showActionBanner(
      'Download a second local model in Models (for example DeepSeek-R1 14B or Qwen 2.5 7B) to cross-check answers side by side.',
      'Open Models',
      () => switchView('models'),
      true
    );
  }

  let box = msgRowEl.querySelector('.second-opinion-card');
  if (!box) {
    box = document.createElement('div');
    box.className = 'second-opinion-card';
    msgRowEl.appendChild(box);
  }
  box.replaceChildren();

  const header = document.createElement('div');
  header.className = 'second-opinion-hdr';
  const titleSpan = document.createElement('strong');
  titleSpan.textContent = 'Second opinion · Choose a second local model on this PC:';
  const picker = document.createElement('select');
  picker.className = 'tool-pill-select';
  installed.forEach(m => picker.appendChild(new Option(m.name.replace(/\s+Instruct$/i, ''), m.id)));
  const goBtn = document.createElement('button');
  goBtn.type = 'button';
  goBtn.className = 'btn primary';
  goBtn.style.cssText = 'padding:4px 10px;font-size:11.5px;';
  goBtn.textContent = 'Run verification';
  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'msg-action-btn';
  closeBtn.textContent = 'Close';
  closeBtn.onclick = () => box.remove();

  header.append(titleSpan, picker, goBtn, closeBtn);
  const diffBar = document.createElement('div');
  diffBar.className = 'second-opinion-diff hidden';
  const body = document.createElement('div');
  body.className = 'msg-asst-body';
  body.sourceFiles = [...allSources(), ...folderRefs];
  box.append(header, diffBar, body);
  scrollChatBottom();

  const runComparison = async () => {
    const secondId = picker.value;
    const secondModel = installed.find(m => m.id === secondId) || installed[0];
    const primaryModel = allModels.map(r => r.model).find(m => m.id === primaryModelId);
    goBtn.disabled = true;
    picker.disabled = true;
    diffBar.classList.remove('hidden');
    diffBar.textContent = `Loading ${secondModel.name} locally to verify this answer…`;
    body.textContent = '';

    const prevModelId = selectedModelId;
    let acc2 = '';
    const t0 = performance.now();
    try {
      selectedModelId = secondId;
      renderModelSelectors();
      await readyForSources(false);
      for (const item of folderRefs) {
        if (activeSpace?.id !== item.space) throw Error('Open the original Space first.');
        await localRequest('/api/knowledge', {action:'inspect', space_id:item.space, ref:item.ref});
      }
      diffBar.textContent = `Streaming independent reading from ${secondModel.name}…`;
      const resp = await fetch('/v1/chat/completions', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-Vulcaris-Client': 'desktop'},
        body: JSON.stringify({model: secondId, messages: outboundSnapshot, stream: true}),
      });
      if (!resp.ok) throw new Error(await resp.text());
      const reader = resp.body.getReader();
      const dec = new TextDecoder();
      let buf = '';
      while (true) {
        const {done, value} = await reader.read();
        if (done) break;
        buf += dec.decode(value, {stream: true});
        const lines = buf.split('\n');
        buf = lines.pop();
        for (const raw of lines) {
          const line = raw.trim();
          if (!line.startsWith('data:') || line === 'data: [DONE]') continue;
          try {
            const obj = JSON.parse(line.slice(5).trim());
            const delta = obj.choices?.[0]?.delta?.content || '';
            if (delta) {
              acc2 += delta;
              renderFormattedInto(body, citations.expand(acc2));
              scrollChatBottom();
            }
          } catch {}
        }
      }
      acc2 = citations.expand(acc2);
      const elapsedS = ((performance.now() - t0) / 1000).toFixed(1);
      const pName = primaryModel?.name?.replace(/\s+Instruct$/i, '') || primaryModelId;
      const sName = secondModel.name.replace(/\s+Instruct$/i, '');
      diffBar.textContent = `${sName} (${elapsedS} s) — `
        + buildSecondOpinionDiffSummary(primaryText, acc2, pName, sName);

      const actRow = document.createElement('div');
      actRow.className = 'msg-footer';
      actRow.style.marginTop = '8px';
      const pin2 = document.createElement('button');
      pin2.type = 'button';
      pin2.className = 'msg-action-btn';
      pin2.textContent = 'Pin second opinion to Brief';
      pin2.onclick = () => pinTextToBrief(acc2);
      actRow.appendChild(pin2);
      box.appendChild(actRow);
    } catch (e) {
      diffBar.textContent = 'Second opinion could not complete: ' + e.message;
    } finally {
      selectedModelId = prevModelId;
      renderModelSelectors();
      goBtn.disabled = false;
      picker.disabled = false;
      goBtn.textContent = 'Re-run';
    }
  };

  goBtn.onclick = runComparison;
  if (installed.length === 1) {
    await runComparison();
  }
}

/* ---------- Local Zero-Capability Sandbox Python Runner ---------- */
async function runCodeInSandbox(codeWrapEl, code) {
  let outBox = codeWrapEl.querySelector('.sandbox-exec-box');
  if (!outBox) {
    outBox = document.createElement('div');
    outBox.className = 'sandbox-exec-box';
    codeWrapEl.appendChild(outBox);
  }
  outBox.textContent = 'Running inside isolated local sandbox (no network, no user-folder access)…';
  const dataFiles = {};
  for (const s of allSources()) {
    if (s.pages && /\.(csv|tsv|txt|json|md)$/i.test(s.name)) {
      dataFiles[s.name] = s.pages.join('\n');
    }
  }
  try {
    const res = await localRequest('/api/sandbox/execute', {code, data_files: dataFiles});
    outBox.replaceChildren();
    const hdr = document.createElement('div');
    hdr.className = 'sandbox-exec-hdr';
    const badge = document.createElement('span');
    badge.className = 'badge ' + (res.ok ? 'accent' : 'danger');
    badge.textContent = res.available
      ? (res.ok ? `Verified in Sandbox · ${res.elapsed_ms} ms` : 'Sandbox Error')
      : 'Sandbox Unavailable';
    const note = document.createElement('span');
    note.textContent = 'Zero network · Zero access to PC files';
    hdr.append(badge, note);

    const pre = document.createElement('pre');
    pre.textContent = [res.stdout, res.stderr].filter(Boolean).join('\n').trim() || '(Finished with no printed output — use print(...) to display values)';
    outBox.append(hdr, pre);
  } catch (e) {
    outBox.textContent = 'Sandbox run failed: ' + e.message;
  }
}




// Owner decisions: rules in the owner's words, linked to exact passages in this Space.
const decisionsPanel = (() => {
  let editing = null, serial = 0;
  const STATUS = {draft:'Draft', suggested:'Suggested by the model', approved:'Approved', retired:'Retired'};
  const el = (parent, tag, text, cls) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent?.append(node);
    return node;
  };
  const button = (parent, text, onclick, primary) => {
    const b = el(parent,'button',text,'btn' + (primary ? ' primary' : ''));
    b.type = 'button';
    b.onclick = onclick;
    return b;
  };
  const docs = () => (activeSpace?.sources || []).filter(s => s.kind === 'document');
  async function call(body) {
    const updated = await localRequest('/api/spaces/decisions', {space_id: activeSpace.id, ...body});
    editing = null;
    setActiveSpaceObject(updated);
    return updated;
  }
  async function render() {
    const box = byId('briefDecisions'), wrap = byId('briefDecisionsWrap');
    if (!box) return;
    if (!activeSpace?.id) { wrap.hidden = true; return; }
    const ticket = ++serial, id = activeSpace.id;
    let space;
    try { space = await localRequest('/api/spaces/' + encodeURIComponent(id)); } catch { return; }
    if (ticket !== serial || activeSpace?.id !== id) return;
    wrap.hidden = false;
    box.replaceChildren();
    const head = byId('decHeadAction');
    head.replaceChildren();
    if (!editing) button(head,'Record a decision',() => {editing = {rule:'', rationale:'', evidence:[{}]}; render();});
    const rows = space.decisions || [];
    if (!rows.length && !editing) {
      el(box,'p','When two files disagree, record which rule you settled on and link the passages. '+
        'Approved decisions are given to the model in this Space. A changed or removed file sends them back for review.','decIntro');
    }
    if (editing) form(box, editing);
    for (const d of rows) card(box, d);
    if (rows.some(d => d.current)) {
      const tools = el(box,'div',null,'decActions');
      button(tools,'Draft a staff checklist',() => {
        const input = byId('promptInput');
        input.value = 'Draft a checklist for staff for today. Write one instruction per line. '
          + 'End each line that applies an owner decision with its tag, such as [Decision D-1]. '
          + 'Leave out customer balances, prices and amounts.';
        input.focus();
        sourceNotice('Review the request, send it, then choose Prepare staff copy under the answer.');
      });
    }
    const copies = space.staff_copies || [];
    if (copies.length) {
      el(box,'h3','Staff copies');
      for (const c of copies) {
        const row = el(box,'div',null,'decCard' + (c.status === 'needs_review' ? ' review' : ''));
        const top = el(row,'div',null,'decTop');
        el(top,'b',c.title);
        el(top,'span',{approved:'Approved for staff', needs_review:'Needs review', draft:'Draft'}[c.status],'badge');
        if (c.problems.length) el(row,'div',c.problems.join(' '),'decWarn');
        button(el(row,'div',null,'decActions'),'Open',() => staffCopy.open(c.id));
      }
    }
  }
  function card(box, d) {
    const flagged = d.review?.length > 0;
    const c = el(box,'article',null,'decCard' + (flagged ? ' review' : '') + (d.status === 'retired' ? ' retired' : '') + (d.status === 'suggested' ? ' suggested' : ''));
    const top = el(c,'div',null,'decTop');
    el(top,'b',d.label);
    el(top,'span',flagged ? 'Needs review' : STATUS[d.status],'badge');
    if (d.current) el(top,'small','Used in this Space’s chats');
    if (d.suggested_by_model) el(top,'small','Started as a model suggestion');
    el(c,'div',d.rule,'decRule');
    if (d.rationale) el(c,'div','Why · ' + d.rationale);
    if (flagged) {
      el(c,'div','Not used until you review it · ' + d.review.join(' '),'decWarn');
    }
    for (const e of d.evidence || []) {
      const q = el(c,'blockquote',null,e.role);
      el(q,'small',(e.role === 'overridden' ? 'Overrides · ' : 'Relies on · ') + e.source + ', p. ' + e.page);
      q.append(document.createElement('br'), '“' + e.excerpt + '”');
    }
    const actions = el(c,'div',null,'decActions');
    if (d.status !== 'retired') {
      const gone = d.review?.some(r => /removed|no longer/.test(r));
      const err = el(c,'div',null,'decErr');
      err.setAttribute('role','alert');
      if (!d.current && d.status !== 'suggested' && !gone) button(actions, flagged ? 'Reviewed · approve again' : 'Approve',
        () => call({action:'approve', decision_id:d.id}).catch(e => { err.textContent = e.message; }), true);
      button(actions, d.status === 'suggested' ? 'Rewrite and approve' : gone ? 'Update passages' : 'Revise', () => {
        editing = {id:d.id, suggested:d.status === 'suggested', rule:d.status === 'suggested' ? '' : d.rule, hint:d.rule,
          rationale:d.rationale || '', evidence:(d.evidence?.length ? d.evidence : [{}]).map(e => ({...e}))};
        render();
      }, gone || d.status === 'suggested');
      button(actions,'Retire',() => call({action:'retire', decision_id:d.id}).catch(e => { err.textContent = e.message; }));
    }
    button(actions,'Delete',() => {
      if (confirm('Delete ' + d.label + ' and its history from this Space? This cannot be undone. Retire keeps the record.'))
        call({action:'delete', decision_id:d.id}).catch(err => sourceNotice(err.message));
    });
    if (d.history?.length) {
      const more = el(c,'details');
      el(more,'summary','History');
      for (const h of d.history) {
        el(more,'div',new Date(h.at * 1000).toLocaleString() + ' · ' + h.note +
          (h.previous_rule && h.previous_rule !== d.rule ? ' · Earlier rule: ' + h.previous_rule : ''),'decIntro');
      }
    }
  }
  function form(box, draft) {
    const f = el(box,'form',null,'decForm');
    f.setAttribute('aria-label', draft.id ? 'Revise decision' : 'Record a decision');
    if (draft.suggested) el(f,'small','Model suggestion · ' + draft.hint + ' Rewrite it as the rule you actually decided.');
    const ruleLabel = el(f,'label','Your rule, in your own words');
    const rule = el(ruleLabel,'textarea');
    rule.rows = 2; rule.maxLength = 1000; rule.required = true; rule.value = draft.rule;
    rule.placeholder = 'e.g. A rush order still requires a cleared deposit before setup.';
    const whyLabel = el(f,'label','Why (optional)');
    const why = el(whyLabel,'input'); why.maxLength = 1000; why.value = draft.rationale;
    const list = el(f,'div');
    const sources = docs();
    const rows = [];
    function passage(e) {
      const set = el(list,'fieldset');
      el(set,'legend','Passage ' + (rows.length + 1));
      const line = el(set,'div',null,'decRow');
      const src = el(line,'select'); src.setAttribute('aria-label','File');
      for (const s of sources) src.add(new Option(s.name, s.name));
      if (e.source) src.value = e.source;
      const page = el(line,'input'); page.type = 'number'; page.min = 1; page.value = e.page || 1; page.setAttribute('aria-label','Page');
      const role = el(line,'select'); role.setAttribute('aria-label','How this passage is used');
      role.add(new Option('Relied on','relied_on')); role.add(new Option('Overridden by this rule','overridden'));
      role.value = e.role || 'relied_on';
      const quote = el(set,'textarea'); quote.rows = 2; quote.required = true; quote.value = e.excerpt || '';
      quote.setAttribute('aria-label','Exact passage'); quote.placeholder = 'Select it in the page below, or paste the exact words';
      const view = el(set,'div',null,'decPage'); view.hidden = true; view.tabIndex = 0;
      view.setAttribute('aria-label','Page text');
      const tools = el(set,'div',null,'decActions');
      button(tools,'Show page',() => {
        const s = sources.find(x => x.name === src.value);
        view.textContent = s?.pages?.[Number(page.value) - 1] ?? 'That page is not in this file.';
        view.hidden = false;
      });
      button(tools,'Use selected text',() => {
        const sel = window.getSelection();
        if (sel && view.contains(sel.anchorNode) && sel.toString().trim()) quote.value = sel.toString().trim();
        else sourceNotice('Select the passage in the page text first.');
      });
      if (rows.length) button(tools,'Remove passage',() => {set.remove(); rows.splice(rows.indexOf(row),1);});
      const row = () => ({source:src.value, page:Number(page.value), role:role.value, excerpt:quote.value});
      rows.push(row);
    }
    if (!sources.length) el(f,'p','Add a text file to this Space first, so the decision can point to a passage.','decErr');
    for (const e of draft.evidence) passage(e);
    const actions = el(f,'div',null,'decActions');
    button(actions,'Add another passage',() => passage({}));
    const err = el(f,'div',null,'decErr'); err.setAttribute('role','alert');
    const submit = async approve => {
      err.textContent = '';
      const body = {rule:rule.value, rationale:why.value, evidence:rows.map(r => r())};
      try {
        if (!draft.id) {
          const created = await localRequest('/api/spaces/decisions', {space_id:activeSpace.id, action:'add', ...body});
          const known = new Set((activeSpace.decisions || []).map(o => o.id));
          const fresh = created.decisions.find(x => !known.has(x.id));
          if (approve && fresh) await call({action:'approve', decision_id:fresh.id});
          else { editing = null; setActiveSpaceObject(created); }
        } else await call({action:approve ? 'approve' : 'revise', decision_id:draft.id, ...body});
      } catch (e) { err.textContent = e.message; }
    };
    button(actions,'Save and approve',() => submit(true), true);
    if (!draft.suggested) button(actions,'Save as draft',() => submit(false));
    button(actions,'Cancel',() => {editing = null; render();});
    f.onsubmit = ev => {ev.preventDefault(); submit(true);};
    setTimeout(() => rule.focus(), 0);
  }
  async function suggest(text) {
    const rule = String(text || '').trim().slice(0, 1000);
    if (!rule) return;
    try {
      const sp = await ensureSpaceForPin();
      const updated = await localRequest('/api/spaces/decisions', {space_id:sp.id, action:'add', rule, evidence:[], suggested:true});
      setActiveSpaceObject(updated);
      toggleBriefPane(true);
      sourceNotice('Saved as a model suggestion. Rewrite it in your words and link passages before it is used.');
    } catch (e) { sourceNotice('Could not save the suggestion: ' + e.message); }
  }
  return {render, suggest};
})();


// Staff copies: the owner checks every line before anything reaches staff.
const staffCopy = (() => {
  let copyId = null, saving = Promise.resolve(), timer = null;
  const dlg = () => byId('staffDialog');
  const find = sp => (sp.staff_copies || []).find(c => c.id === copyId);
  async function request(body) {
    const sp = await localRequest('/api/spaces/staff', {space_id: activeSpace.id, ...body});
    setActiveSpaceObject(sp);
    return sp;
  }
  async function create(text) {
    try {
      const sp = await ensureSpaceForPin();
      const before = new Set((sp.staff_copies || []).map(c => c.id));
      const updated = await localRequest('/api/spaces/staff', {space_id: sp.id, action:'create', text,
        title: 'Staff checklist · ' + new Date().toLocaleDateString()});
      setActiveSpaceObject(updated);
      const fresh = (updated.staff_copies || []).find(c => !before.has(c.id));
      if (fresh) open(fresh.id, updated);
    } catch (e) { sourceNotice('Could not prepare a staff copy: ' + e.message); }
  }
  async function open(id, sp) {
    copyId = id;
    sp = sp?.staff_copies ? sp : await localRequest('/api/spaces/' + encodeURIComponent(activeSpace.id));
    byId('staffReviewed').checked = false;
    render(sp);
    if (!dlg().open) dlg().showModal();
  }
  function lines() {
    return [...byId('staffLines').querySelectorAll('.staffLine')].map(row => ({
      id: row.dataset.id, text: row.querySelector('textarea').value,
      include: row.querySelector('input[type=checkbox]').checked, decision: row.querySelector('select').value || null,
    }));
  }
  function save() {
    clearTimeout(timer);
    byId('staffReviewed').checked = false;
    timer = setTimeout(() => {
      saving = saving.then(() => request({action:'update', copy_id:copyId, lines:lines(), title:byId('staffTitle').value}))
        .then(render).catch(e => { byId('staffProblems').textContent = e.message; });
    }, 350);
  }
  function render(sp) {
    const c = find(sp);
    if (!c) { dlg().close(); return; }
    const labels = (sp.decisions || []).filter(d => d.status !== 'retired');
    byId('staffStatus').textContent = {approved:'Approved for staff', needs_review:'Needs review again', draft:'Draft · not approved'}[c.status];
    const title = byId('staffTitle');
    if (document.activeElement !== title) title.value = c.title;
    title.onchange = save;
    const priv = byId('staffPrivateList');
    priv.replaceChildren();
    for (const src of sp.sources || []) {
      const label = document.createElement('label');
      const cb = document.createElement('input');
      cb.type = 'checkbox';
      cb.checked = c.private_sources.includes(src.name);
      cb.onchange = () => {
        const names = [...priv.querySelectorAll('input')].filter(x => x.checked).map(x => x.dataset.name);
        byId('staffReviewed').checked = false;
        request({action:'private', names}).then(render).catch(e => { byId('staffProblems').textContent = e.message; });
      };
      cb.dataset.name = src.name;
      label.append(cb, src.name);
      priv.append(label);
    }
    const list = byId('staffLines');
    const active = document.activeElement;
    const focused = active?.closest?.('.staffLine')?.dataset.id;
    const control = active?.tagName;
    {
      list.replaceChildren();
      for (const row of c.lines) {
        const box = document.createElement('div');
        box.className = 'staffLine' + (row.include ? '' : ' off');
        box.dataset.id = row.id;
        const top = document.createElement('div');
        top.className = 'row';
        const cb = document.createElement('input');
        cb.type = 'checkbox'; cb.checked = row.include; cb.setAttribute('aria-label', 'Include this line');
        cb.onchange = () => { box.classList.toggle('off', !cb.checked); save(); };
        const text = document.createElement('textarea');
        text.rows = 2; text.value = row.text; text.setAttribute('aria-label', 'Instruction');
        text.onchange = save;
        top.append(cb, text);
        const meta = document.createElement('div');
        meta.className = 'meta';
        const sel = document.createElement('select');
        sel.setAttribute('aria-label', 'Decision behind this line');
        sel.add(new Option('No decision linked', ''));
        for (const d of labels) sel.add(new Option(d.label + ' · ' + d.rule.slice(0, 60), d.label));
        sel.value = row.decision || '';
        sel.onchange = save;
        meta.append(sel);
        if (row.removed.length) {
          const tag = document.createElement('span');
          tag.className = 'badge';
          tag.textContent = 'Withheld for staff · ' + row.removed.join(', ');
          meta.append(tag);
        }
        box.append(top, meta);
        if (row.decision_state) {
          const w = document.createElement('div'); w.className = 'warn'; w.textContent = row.decision_state; box.append(w);
        } else if (row.rule) {
          const r = document.createElement('div'); r.className = 'rule'; r.textContent = row.decision + ' · ' + row.rule; box.append(r);
        }
        list.append(box);
      }
      if (focused) list.querySelector(`.staffLine[data-id="${CSS.escape(focused)}"] ${control === 'SELECT' ? 'select'
        : control === 'INPUT' ? 'input' : 'textarea'}`)?.focus();
    }
    byId('staffPreview').textContent = c.markdown;
    byId('staffProblems').textContent = c.problems.join(' ');
    const ready = c.ready;
    byId('staffApprove').hidden = ready;
    byId('staffReviewed').closest('label').hidden = ready;
    for (const id of ['staffCopyBtn', 'staffSave', 'staffPrint']) byId(id).disabled = !ready;
    byId('staffApprove').onclick = async () => {
      await saving;
      try { render(await request({action:'approve', copy_id:copyId, reviewed: byId('staffReviewed').checked})); }
      catch (e) { byId('staffProblems').textContent = e.message; }
    };
    byId('staffDelete').onclick = async () => {
      if (!confirm('Delete this staff copy? This cannot be undone.')) return;
      await request({action:'delete', copy_id:copyId});
      dlg().close();
    };
    const exported = async () => (await localRequest('/api/spaces/staff', {space_id: activeSpace.id, action:'export', copy_id:copyId})).markdown;
    const fail = e => { byId('staffProblems').textContent = e.message; };
    byId('staffCopyBtn').onclick = () => exported().then(md => navigator.clipboard.writeText(md))
      .then(() => { byId('staffCopyBtn').textContent = 'Copied'; setTimeout(() => byId('staffCopyBtn').textContent = 'Copy', 1200); }).catch(fail);
    byId('staffSave').onclick = () => exported().then(md => {
      const url = URL.createObjectURL(new Blob([md], {type:'text/markdown;charset=utf-8'}));
      const a = document.createElement('a');
      a.href = url; a.download = (c.title.replace(/[^A-Za-z0-9_-]+/g, '-') || 'Staff-copy') + '.md'; a.click();
      setTimeout(() => URL.revokeObjectURL(url), 30000);
    }).catch(fail);
    byId('staffPrint').onclick = () => exported().then(md => {
      const win = window.open('', '_blank', 'width=820,height=900');
      if (!win) return fail(Error('Use Save .md if pop-ups are disabled in this window.'));
      const esc = t => t.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
      win.document.write('<!doctype html><html><head><meta charset="utf-8"><title>' + esc(c.title) + '</title>'
        + '<style>body{font-family:Segoe UI,system-ui,sans-serif;max-width:720px;margin:36px auto;padding:0 20px;color:#111827;line-height:1.6}'
        + 'pre{white-space:pre-wrap;font-family:inherit;font-size:14px}</style></head><body><pre>' + esc(md)
        + '</pre><script>window.print();<\/script></body></html>');
      win.document.close();
    }).catch(fail);
  }
  return {create, open};
})();

// Corrections saved as local checks. Saving one never retrains or changes a model.
const correctionChecks = (() => {
  let view = null, editing = false, spaceId = null, files = [], busy = false, picked = '';
  const RULES = {
    same_text: 'Same words (ignores capitals, spacing and end punctuation)',
    exact: 'Exact text',
    number: 'Same number (ignores currency signs and thousands separators)',
    includes: 'Includes these words',
  };
  const dlg = () => byId('correctionDialog');
  const el = (parent, tag, text, cls) => {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent?.append(node);
    return node;
  };
  const button = (parent, text, onclick, primary) => {
    const b = el(parent,'button',text,'btn' + (primary ? ' primary' : ''));
    b.type = 'button';
    b.onclick = onclick;
    return b;
  };
  const textOf = content => typeof content === 'string' ? content :
    (content || []).filter(p => p.type === 'text').map(p => p.text).join('\n');
  function available() {
    const docs = spaceId ? (activeSpace?.sources || []) : allSources();
    return docs.filter(s => s.kind !== 'image' && Array.isArray(s.pages) && s.pages.length);
  }
  function chosen() {
    return [...byId('corrFiles').querySelectorAll('input:checked')].map(box => box.value);
  }
  function error(message = '') { byId('corrError').textContent = message; }

  function syncPassage() {
    const names = chosen();
    const picker = byId('corrSource');
    const keep = picker.value;
    picker.replaceChildren(...names.map(n => new Option(n, n)));
    if (names.includes(keep)) picker.value = keep;
    byId('corrPassageBox').hidden = !names.length;
    byId('corrPageText').hidden = true;
    preview();
  }
  function preview() {
    const field = byId('corrField').value.trim() || 'what to check';
    const pages = chosen().flatMap(name => {
      const s = files.find(f => f.name === name);
      return (s?.pages || []).map((_, i) => '\n[Source: ' + name + ', p. ' + (i + 1) + '] …');
    });
    byId('corrPrompt').textContent = byId('corrQuestion').value.trim() +
      '\nReturn only a JSON object with these keys: ' + JSON.stringify([field]) +
      '. Return every value as a string. Use the supplied evidence.' + pages.join('');
  }
  function fillForm(data) {
    byId('corrQuestion').value = data.question || '';
    byId('corrField').value = data.field || '';
    byId('corrExpected').value = data.expected || '';
    byId('corrWrong').value = data.wrong || '';
    byId('corrRule').value = data.rule || 'same_text';
    files = available();
    const box = byId('corrFiles');
    box.replaceChildren();
    const selected = new Set(data.files || files.map(f => f.name));
    for (const f of files) {
      const label = el(box,'label');
      const input = el(label,'input');
      input.type = 'checkbox';
      input.value = f.name;
      input.checked = selected.has(f.name);
      input.onchange = syncPassage;
      label.append(' ' + f.name);
    }
    byId('corrFilesBox').hidden = !files.length;
    if (!files.length) el(box,'small','No text files are attached. The check will send the question only.');
    syncPassage();
    if (data.excerpt) {
      byId('corrSource').value = data.excerpt.source;
      byId('corrPage').value = data.excerpt.page;
      byId('corrPassage').value = data.excerpt.text;
    } else {
      byId('corrPage').value = 1;
      byId('corrPassage').value = '';
    }
    byId('corrApproved').checked = false;
    error();
    preview();
  }
  function showForm(on) {
    editing = on;
    byId('corrForm').hidden = !on;
    byId('corrSaved').hidden = on || !view;
    byId('corrCancelEdit').hidden = !(on && view);
    byId('corrHeading').textContent = on && view ? 'Edit check · version ' + (view.version + 1) :
      on ? 'Turn a correction into a check' : 'Check: ' + view.field;
  }
  function open(data) {
    view = null;
    spaceId = data.space_id || null;
    byId('corrScope').textContent = spaceId ? ' and belongs to this Space only' : '';
    byId('corrStatus').textContent = 'Local check';
    fillForm(data);
    showForm(true);
    if (!dlg().open) dlg().showModal();
    byId(data.field ? 'corrExpected' : 'corrField').focus();
  }
  function create(answer, question) {
    if (airlockState.ephemeral_mode) {
      sourceNotice('Private conversations save nothing. Turn off Private to save a check.');
      return;
    }
    const pick = window.getSelection?.()?.toString()?.trim();
    const asked = question || textOf(chatHistory.filter(m => m.role === 'user').at(-1)?.content);
    open({question: asked, wrong: pick && answer.includes(pick) && pick.length <= 500 ? pick : '',
          space_id: activeSpace?.id || null});
  }
  async function load(id) {
    view = await localRequest('/api/corrections/' + encodeURIComponent(id));
    spaceId = view.space_id || null;
    render();
  }
  async function openSaved(id) {
    try {
      await load(id);
      byId('corrScope').textContent = spaceId ? ' and belongs to this Space only' : '';
      showForm(false);
      if (!dlg().open) dlg().showModal();
      byId('corrRun').focus();
    } catch (e) { sourceNotice(e.message); }
  }
  function models() {
    return allModels.map(row => row.model).filter(m => m.local_path);
  }
  function fillModels() {
    const list = models();
    const active = latestStatus?.active_model?.id;
    for (const id of ['corrModel','corrModel2']) {
      const picker = byId(id);
      const prev = picker.value;
      const rows = id === 'corrModel' ? list : list.filter(m => m.id !== byId('corrModel').value);
      picker.replaceChildren(...rows.map(m => new Option(m.name, m.id)));
      if (id === 'corrModel2') picker.prepend(new Option('One model only', ''));
      picker.value = rows.some(m => m.id === prev) ? prev : id === 'corrModel' ? (rows.some(m => m.id === active) ? active : (rows[0]?.id || '')) : '';
    }
    return list;
  }
  function render() {
    const v = view;
    byId('corrStatus').textContent = 'Local check · version ' + v.version + (v.review.length ? ' · Needs review' : '');
    const sum = byId('corrSummary');
    sum.replaceChildren();
    const dl = el(sum,'dl','', 'corrFacts');
    for (const [k, val] of [['Question', v.question], ['What to check', v.field], ['Correct answer', v.expected],
      ['Wrong answer it gave', v.wrong || 'Not recorded'], ['Compare as', v.rule_label],
      ['Files sent', v.files.join(', ') || 'Question only'],
      ['Passage', v.excerpt ? v.excerpt.source + ' p. ' + v.excerpt.page + ' · “' + v.excerpt.text + '”' : 'None']]) {
      el(dl,'dt',k);
      el(dl,'dd',val);
    }
    const warn = byId('corrReview');
    warn.hidden = !v.review.length;
    warn.textContent = v.review.length ? v.review.join(' ') +
      ' Runs still use the files saved with this check. Choose Edit to update it from the current files.' : '';
    const list = fillModels();
    byId('corrRun').disabled = !list.length || busy;
    if (!list.length) byId('corrRunStatus').textContent = 'Install a local model to run this check.';
    const cmp = byId('corrComparison');
    cmp.replaceChildren();
    if (v.comparison) el(cmp,'p',v.comparison.headline,'rcCompare');
    const runs = byId('corrRuns');
    runs.replaceChildren();
    if (!v.runs.length) el(runs,'p','Not run yet. Run it on the model that made the mistake, and optionally on another installed model.','decIntro');
    for (const c of v.runs.slice(0, 6)) runs.append(reportCard(c, c.recorded_at_utc ? '' : 'Saved'));
    const hist = byId('corrHistoryList');
    hist.replaceChildren(...v.history.map(h => {
      const li = document.createElement('li');
      li.textContent = 'Version ' + h.version + ' · ' + new Date(h.approved_at * 1000).toLocaleString() +
        ' · ' + h.field + ' = ' + h.expected + ' · ' + h.rule_label;
      return li;
    }));
    byId('corrHistory').hidden = v.history.length < 2;
  }
  async function save(event) {
    event.preventDefault();
    error();
    const passage = byId('corrPassage').value.trim();
    const body = {
      action: view ? 'revise' : 'save', correction_id: view?.id, space_id: spaceId,
      question: byId('corrQuestion').value, field: byId('corrField').value, expected: byId('corrExpected').value,
      wrong: byId('corrWrong').value, rule: byId('corrRule').value, approved: byId('corrApproved').checked,
      excerpt: chosen().length ? {source: byId('corrSource').value, page: Number(byId('corrPage').value) || 1, text: passage} : null,
    };
    if (spaceId) body.files = chosen();
    else body.sources = files.filter(f => chosen().includes(f.name)).map(f => ({name: f.name, kind: 'document', pages: f.pages}));
    const btn = byId('corrSave');
    btn.disabled = true;
    try {
      view = await localRequest('/api/corrections', body);
      render();
      showForm(false);
      byId('corrRunStatus').textContent = 'Saved on this PC. Run it to see whether a model makes the same mistake.';
      refreshLists();
    } catch (e) { error(e.message); }
    finally { btn.disabled = false; }
  }
  async function run() {
    if (busy || guideBenchmarkBusy || replaying || launchInProgress || activeAbort || preparingSources) {
      byId('corrRunStatus').textContent = 'Wait for the current task to finish before running a check.';
      return;
    }
    const ids = [byId('corrModel').value, byId('corrModel2').value].filter((id, i, all) => id && all.indexOf(id) === i);
    if (!ids.length) return;
    busy = replaying = true;
    const status = byId('corrRunStatus');
    byId('corrRun').disabled = true;
    try {
      for (const id of ids) {
        status.textContent = 'Running ' + (allModels.find(r => r.model.id === id)?.model.name || id) + '… The model loads first.';
        await localRequest('/api/cases/run', {case_id: view.case_id, model_id: id, reserve_gb: reserveValue(),
          context_length: Number(byId('ctxSelect').value), kv_quant: byId('kvSelect').value});
      }
      status.textContent = 'Finished. Results are kept with this check on this PC and are not shared.';
    } catch (e) {
      status.textContent = e.message;
    } finally {
      busy = replaying = false;
      try { await load(view.id); } catch {}
      byId('corrRun').disabled = false;
      pollStatus();
    }
  }
  async function remove() {
    if (!confirm('Delete this check, its versions and its results from this PC?')) return;
    try {
      await localRequest('/api/corrections', {action: 'delete', correction_id: view.id});
      dlg().close();
      view = null;
      refreshLists();
    } catch (e) { byId('corrRunStatus').textContent = e.message; }
  }
  function showPage() {
    const name = byId('corrSource').value, page = Number(byId('corrPage').value) || 1;
    const text = files.find(f => f.name === name)?.pages?.[page - 1];
    const pre = byId('corrPageText');
    pre.textContent = text ?? name + ' has no page ' + page + '.';
    picked = '';
    pre.hidden = false;
  }
  function useSelection() {
    const sel = window.getSelection?.();
    const pick = sel && byId('corrPageText').contains(sel.anchorNode) ? sel.toString().trim() : picked;
    if (pick) { byId('corrPassage').value = pick; error(); }
    else error('Choose Show page, then select the passage in the page text.');
  }
  async function listInto(box, wrap, sid) {
    if (!box) return;
    let rows = [];
    try { rows = (await localRequest('/api/corrections' + (sid ? '?space_id=' + encodeURIComponent(sid) : ''))).corrections; }
    catch { rows = []; }
    box.replaceChildren();
    wrap.hidden = !rows.length;
    for (const c of rows) {
      const row = el(box,'div',null,'decCard' + (c.review.length ? ' review' : ''));
      const top = el(row,'div',null,'decTop');
      el(top,'b',c.field + ' = ' + c.expected);
      el(top,'span',c.review.length ? 'Needs review' : 'Version ' + c.version,'badge');
      el(row,'small',c.question.length > 140 ? c.question.slice(0, 139) + '…' : c.question);
      if (c.review.length) el(row,'div',c.review.join(' '),'decWarn');
      button(el(row,'div',null,'decActions'),'Open',() => openSaved(c.id));
    }
  }
  function refreshLists() {
    listInto(byId('briefChecks'), byId('briefChecksWrap'), activeSpace?.id || null);
    listInto(byId('guideChecksList'), byId('guideChecks'), null);
  }
  function init() {
    byId('corrRule').replaceChildren(...Object.entries(RULES).map(([k, v]) => new Option(v, k)));
    byId('corrForm').onsubmit = save;
    for (const id of ['corrQuestion','corrField']) byId(id).addEventListener('input', preview);
    byId('corrShowPage').onclick = showPage;
    byId('corrUseSel').onclick = useSelection;
    byId('corrUseSel').onmousedown = event => event.preventDefault();
    document.addEventListener('selectionchange', () => {
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed && byId('corrPageText').contains(sel.anchorNode)) picked = sel.toString().trim();
    });
    byId('corrCancelEdit').onclick = () => showForm(false);
    byId('corrRun').onclick = run;
    byId('corrModel').onchange = fillModels;
    byId('corrEdit').onclick = () => {
      spaceId = view.space_id || null;
      fillForm(view);
      showForm(true);
      byId('corrExpected').focus();
    };
    byId('corrDelete').onclick = remove;
  }
  init();
  return {create, openSaved, refreshLists};
})();

// Create my AI assistant: a plain description becomes a plan the owner reviews, then an ordinary Private Space.
const assistantBuilder = (() => {
  let plan = null, picked = [];
  const el = id => byId(id);
  function installed() {
    return (typeof allModels === 'undefined' ? [] : allModels).map(row => row.model).filter(m => m.local_path);
  }
  function modelFor(workload) {
    if (typeof hwInfo !== 'undefined' && hwInfo && !hwInfo.llama_server_path) return null;
    const models = installed();
    const fits = m => workload === 'vision' ? m.capabilities?.includes('vision') :
      workload === 'coding' ? m.capabilities?.includes('coding') : true;
    // The model you saved as your default comes first. After it, text tasks prefer a text model that is already running.
    const first = [latestStatus?.active_model?.id, selectedModelId];
    const rank = m => m.id === savedDefaultId ? -1 : (workload !== 'vision' && m.mmproj_filename ? 2 : 0) + (first.includes(m.id) ? 0 : 1);
    return models.filter(fits).sort((a, b) => rank(a) - rank(b))[0] || null;
  }
  function show(step) {
    el('abDescribe').hidden = step !== 'describe';
    el('abPlan').hidden = step !== 'plan';
    el('abHeading').textContent = step === 'plan' ? 'Here is your assistant' : 'What should your assistant help with?';
  }
  function fileText() {
    el('abFileList').textContent = picked.length ? picked.map(f => f.name).join(', ') : 'None yet. You can add them later.';
    el('abClearFiles').hidden = !picked.length;
    const row = el('abScheduleRow');
    if (!plan?.schedule) return;
    const box = el('abSchedule');
    box.disabled = !picked.length;
    if (!picked.length) box.checked = false;
    el('abScheduleText').textContent = `${plan.schedule_text}, prepare a report from these files for you to review. It reads only this assistant's files, on this PC.` +
      (picked.length ? '' : ' Choose files first to turn this on.');
    row.hidden = false;
  }
  function renderModel() {
    const model = modelFor(plan.workload);
    const need = plan.workload === 'vision' ? 'an image model' : plan.workload === 'coding' ? 'a coding model' : 'a local model';
    const line = el('abModel');
    line.replaceChildren();
    if (model) { line.textContent = `Uses ${model.name}, installed on this PC.`; return; }
    const engine = typeof hwInfo !== 'undefined' && hwInfo && !hwInfo.llama_server_path;
    line.append(`This assistant needs ${need}${engine ? ' and the local engine' : ''}. `);
    const go = document.createElement('button');
    go.type = 'button';
    go.className = 'btn';
    go.id = 'abSetup';
    go.textContent = `Set up ${need}`;
    go.onclick = () => assistantBuilder.setup();
    line.append(go);
  }
  let stash = null;
  const dialog = el('assistantDialog');
  dialog.addEventListener('dragover', e => { if (!el('abPlan').hidden) e.preventDefault(); });
  dialog.addEventListener('drop', e => {
    if (el('abPlan').hidden || !e.dataTransfer?.files?.length) return;
    e.preventDefault();
    e.stopPropagation();
    assistantBuilder.files(e.dataTransfer.files);
  });
  function render() {
    show('plan');
    el('abEcho').textContent = '\u201c' + plan.request + '\u201d';
    el('abName').value = plan.name;
    el('abPreset').value = plan.preset;
    el('abWhyJob').textContent = plan.reasons.job;
    el('abMode').value = plan.answer_mode;
    el('abWhyMode').textContent = plan.reasons.mode;
    el('abWhyFiles').textContent = plan.reasons.files;
    el('abInstructions').value = plan.instructions;
    el('abScheduleRow').hidden = !plan.schedule;
    el('abSchedule').checked = false;
    fileText();
    renderModel();
    el('abPrivate').hidden = !plan.private;
    el('abPrivate').textContent = plan.reasons.private || '';
    el('abName').focus();
  }
  return {
    async open(text = '') {
      el('abError').textContent = '';
      picked = [];
      el('abRequest').value = (text || '').trim();
      if (airlockState?.ephemeral_mode) {
        show('describe');
        el('assistantDialog').showModal();
        el('abError').textContent = 'Private conversations save nothing. Turn off Private to create an assistant.';
        return;
      }
      show('describe');
      el('assistantDialog').showModal();
      if (el('abRequest').value) await this.plan(); else el('abRequest').focus();
    },
    async plan() {
      el('abError').textContent = '';
      try {
        plan = await localRequest('/api/spaces/assistant-plan', {request: el('abRequest').value});
        render();
      } catch (error) { el('abError').textContent = error.message; }
    },
    back() { show('describe'); el('abRequest').focus(); },
    setup() {
      // Keep the owner's edits and chosen files while the setup wizard runs.
      stash = {name: el('abName').value, preset: el('abPreset').value, mode: el('abMode').value,
               instructions: el('abInstructions').value, schedule: el('abSchedule').checked};
      el('assistantDialog').close();
      setupGuide.open({request: plan.request, task: plan.workload, resume: () => this.resume(),
        reason: `Setting up a model for your assistant \u201c${stash.name}\u201d.`});
    },
    resume() {
      if (!plan || !stash) return;
      el('abError').textContent = '';
      show('plan');
      el('abName').value = stash.name;
      el('abPreset').value = stash.preset;
      el('abMode').value = stash.mode;
      el('abInstructions').value = stash.instructions;
      fileText();
      el('abSchedule').checked = stash.schedule && picked.length > 0;
      renderModel();
      el('assistantDialog').showModal();
      el('abCreate').focus();
    },
    clearFiles() { picked = []; fileText(); },
    files(list) {
      picked = [...picked, ...Array.from(list || [])].filter((f, i, all) => all.findIndex(g => g.name === f.name) === i).slice(0, 20);
      el('abFilePicker').value = '';
      fileText();
    },
    async create() {
      el('abError').textContent = '';
      const button = el('abCreate');
      button.disabled = true;
      button.textContent = 'Creating\u2026';
      try {
        const schedule = !!plan.schedule && el('abSchedule').checked && picked.length > 0;
        const chosen = modelFor(plan.workload);
        const space = await localRequest('/api/spaces/assistant', {
          request: plan.request, name: el('abName').value, preset: el('abPreset').value,
          answer_mode: el('abMode').value, instructions: el('abInstructions').value,
          schedule: schedule ? true : picked.length ? false : 'later', model: chosen?.id || ''});
        el('assistantDialog').close();
        await refreshSpacesList();
        await activateSpace(space.id);
        if (picked.length) await handleFiles(picked, space.id);
        if (schedule) {
          try {
            await localRequest('/api/spaces/assistant-schedule', {space_id: space.id, consent: true, model: chosen?.id || '@ready'});
            sourceNotice(`${plan.schedule_text}, a report waits for your review in Workflows.`);
          } catch (error) { sourceNotice('The report was not scheduled: ' + error.message); }
        }
        await activateSpace(space.id);
        el('assistantStartInput').value = '';
        byId('promptInput').focus();
      } catch (error) {
        el('abError').textContent = error.message;
      } finally {
        button.disabled = false;
        button.textContent = 'Create assistant';
      }
    },
    // Opening an assistant selects its model and says plainly when the model it needs is missing.
    enter(sp) {
      const meta = sp.assistant;
      if (!meta) return;
      const workload = meta.workload || (sp.default_mode === 'vision' ? 'vision' : sp.default_mode === 'coding' ? 'coding' : 'chat');
      const own = installed().find(m => m.id === meta.model);
      const fits = own || modelFor(workload);
      if (fits && typeof routingMode === 'function' && routingMode() === 'manual' && selectedModelId !== fits.id) {
        if (spaceOutside.model == null) spaceOutside.model = selectedModelId;
        selectedModelId = fits.id;
        renderModelSelectors();
      }
    },
    // What the open assistant still needs before it can answer, shown in its Space bar.
    need(sp) {
      const meta = sp?.assistant;
      if (!meta) return null;
      const workload = meta.workload || (sp.default_mode === 'vision' ? 'vision' : sp.default_mode === 'coding' ? 'coding' : 'chat');
      if (installed().find(m => m.id === meta.model) || modelFor(workload)) return null;
      const engine = typeof hwInfo !== 'undefined' && hwInfo && !hwInfo.llama_server_path;
      const what = workload === 'vision' ? 'an image model' : workload === 'coding' ? 'a coding model' : 'a local model';
      return {text: `This assistant needs ${what}${engine ? ' and the local engine' : ''} on this PC.`,
              open: () => setupGuide.open({task: workload, reason: `Setting up a model for your assistant \u201c${sp.name}\u201d.`,
                                            resume: () => activateSpace(sp.id), existing: true})};
    },
    async schedule(on) {
      const sp = activeSpace;
      if (!sp?.assistant) return;
      try {
        if (on) {
          const fits = installed().find(m => m.id === sp.assistant.model) || modelFor(sp.assistant.workload || 'chat');
          await localRequest('/api/spaces/assistant-schedule', {space_id: sp.id, consent: true, model: fits?.id || '@ready'});
          sourceNotice(`${sp.assistant.schedule_text}, a report waits for your review in Workflows.`);
        } else {
          await localRequest('/api/spaces/assistant-schedule', {space_id: sp.id, decline: true});
          sourceNotice('No report scheduled. You can add one later in Workflows.');
        }
        const fresh = await localRequest(`/api/spaces/${encodeURIComponent(sp.id)}`);
        if (activeSpace?.id === fresh.id) setActiveSpaceObject(fresh);
      } catch (error) { sourceNotice(error.message); }
    },
    starters() {
      const box = byId('assistantStarters');
      if (!box) return;
      byId('assistantStart').hidden = !!activeSpace;
      const list = activeSpace?.assistant?.starters || [];
      box.replaceChildren();
      box.hidden = !list.length || chatHistory.length > 0;
      for (const text of list) {
        const b = document.createElement('button');
        b.type = 'button';
        b.textContent = text;
        b.onclick = () => {
          const input = byId('promptInput');
          input.value = text; input.focus(); input.dispatchEvent(new Event('input'));
          // An image question needs an image: ask for one before it is sent.
          if (activeSpace?.default_mode === 'vision' && !attachedContextFiles.some(f => f.kind === 'image')) {
            sourceNotice('Attach the image or scan to ask about, then press Enter.');
            byId('contextFilePicker').click();
          }
        };
        box.appendChild(b);
      }
    },
  };
})();

// Scan to table: receipts and invoices read by the local vision model into a checked table.
// Each image is read whole as JSON and again in overlapping strips. The server keeps only values
// found again in a strip, adds up the totals in code and puts anything uncertain up for review.
const scanTable = (() => {
  const $ = id => byId(id);
  const LABELS = {vendor:'Vendor', invoice_number:'Invoice number', date:'Date', due_date:'Due date',
                  subtotal:'Subtotal', tax:'Tax', total:'Total'};
  const MONEY = new Set(['subtotal', 'tax', 'total']);
  const IMAGE_TYPES = /^image\/(png|jpeg|webp|gif|bmp)$/;
  let presets = null, table = null, images = new Map(), filter = 'all', selected = null;
  let busy = false, stopAsked = false, wired = false, reading = null;

  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const isPrivate = () => !!airlockState?.ephemeral_mode;
  const saved = () => !!table?.id;
  const visionModels = () => allModels.map(r => r.model).filter(m => m.local_path && m.capabilities.includes('vision')
    && (!m.mmproj_filename || m.local_mmproj_path));
  const money = (value, currency) => {
    if (value == null) return '';
    if (currency === '$') return (Number(value) < 0 ? '-$' : '$') + Math.abs(Number(value)).toLocaleString(undefined, {minimumFractionDigits: 2, maximumFractionDigits: 2});
    try {
      return Number(value).toLocaleString(undefined, currency ? {style:'currency', currency} : {minimumFractionDigits:2});
    } catch { return value; }
  };

  async function api(body) { return localRequest('/api/scan-table', body); }

  function showError(text, target = table ? 'stTableError' : 'stError') {
    $(target).textContent = text || '';
  }

  function describeModel() {
    const models = visionModels();
    const note = $('stModel');
    note.replaceChildren();
    if (models.length) {
      const running = runningModel(latestStatus);
      const use = models.find(m => m.id === running?.id) || models.find(m => m.id === selectedModelId) || models[0];
      note.textContent = `Reads with ${use.name || modelLabel(use.id)} on this PC.` +
        (running && running.id !== use.id ? ' It replaces the running model while reading.' : '');
      return;
    }
    note.append('This needs a model that reads images. ');
    const btn = node('button', 'btn', 'Set up a model for images');
    btn.type = 'button';
    btn.onclick = () => setupGuide.open({task: 'vision', reason: 'Scan to table needs a model that reads images.',
                                          resume: () => switchView('tables'), returnTo: 'Scan to table'});
    note.append(btn);
  }

  async function ensureModel() {
    const models = visionModels();
    if (!models.length) throw Error('Set up a model that reads images first.');
    const running = latestStatus?.active_model;
    const use = models.find(m => m.id === running?.id) || models.find(m => m.id === selectedModelId) ||
      models.find(m => m.id === savedDefaultId) || models[0];
    selectedModelId = use.id;
    renderModelSelectors();
    const status = await readyForSources(true);
    return status.active_model.id;
  }

  // ---------- images ----------

  function loadImage(src) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.onload = () => resolve(img);
      img.onerror = () => reject(Error('This image could not be opened.'));
      img.src = src;
    });
  }

  function readFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(Error('This file could not be read.'));
      reader.readAsDataURL(file);
    });
  }

  // The model reads a copy at most 1600 pixels wide; strips are cut from the same copy.
  // A tilted photo is turned upright first, so an item and its price land in the same strip.
  function canvasFor(img, angle = 0) {
    const scale = Math.min(1, 1600 / img.naturalWidth);
    const w = img.naturalWidth * scale, h = img.naturalHeight * scale;
    const turn = angle * Math.PI / 180, sin = Math.abs(Math.sin(turn)), cos = Math.cos(turn);
    const canvas = document.createElement('canvas');
    canvas.width = Math.round(w * cos + h * sin);
    canvas.height = Math.round(h * cos + w * sin);
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.translate(canvas.width / 2, canvas.height / 2);
    ctx.rotate(turn);
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(img, -w / 2, -h / 2, w, h);
    return canvas;
  }

  // Degrees to turn a photo so its lines of text run level, or 0 when that is not clear.
  // Text gathers into sharp rows only at the right angle, so the sharpest row profile wins.
  function tiltOf(img) {
    const w = 480, h = Math.max(1, Math.min(1400, Math.round(img.naturalHeight * w / img.naturalWidth)));
    const canvas = document.createElement('canvas');
    canvas.width = w; canvas.height = h;
    const ctx = canvas.getContext('2d', {willReadFrequently: true});
    ctx.fillStyle = '#fff';
    ctx.fillRect(0, 0, w, h);
    ctx.drawImage(img, 0, 0, w, h);
    const data = ctx.getImageData(0, 0, w, h).data;
    const sums = new Float64Array((w + 1) * (h + 1)), gray = new Float32Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0, line = 0; x < w; x++) {
      const i = y * w + x;
      gray[i] = (data[i * 4] * 3 + data[i * 4 + 1] * 6 + data[i * 4 + 2]) / 10;
      line += gray[i];
      sums[(y + 1) * (w + 1) + x + 1] = sums[y * (w + 1) + x + 1] + line;
    }
    const xs = [], ys = [], r = 9;
    for (let y = r; y < h - r; y++) for (let x = r; x < w - r; x++) {
      const a = (y - r) * (w + 1), b = (y + r + 1) * (w + 1);
      const mean = (sums[b + x + r + 1] - sums[b + x - r] - sums[a + x + r + 1] + sums[a + x - r]) / ((2 * r + 1) ** 2);
      if (gray[y * w + x] < mean * 0.82) { xs.push(x - w / 2); ys.push(y - h / 2); }
    }
    if (xs.length < 200) return 0;
    const rows = new Float64Array(w + h + 4);
    const sharpness = degrees => {
      const s = Math.sin(degrees * Math.PI / 180), c = Math.cos(degrees * Math.PI / 180);
      rows.fill(0);
      for (let i = 0; i < xs.length; i++) rows[Math.round(xs[i] * s + ys[i] * c + rows.length / 2)]++;
      let sum = 0;
      for (let i = 1; i < rows.length; i++) sum += (rows[i] - rows[i - 1]) ** 2;
      return sum;
    };
    const level = sharpness(0);
    let best = 0, top = level;
    for (let d = -20; d <= 20; d += 1) { const v = sharpness(d); if (v > top) { top = v; best = d; } }
    for (let d = best - 0.75; d <= best + 0.76; d += 0.25) { const v = sharpness(d); if (v > top) { top = v; best = d; } }
    return Math.abs(best) >= 0.75 && top > level * 1.08 ? best : 0;
  }

  function strips(canvas) {
    const h = canvas.height, w = canvas.width;
    const n = Math.min(16, Math.max(8, Math.ceil(h / w * 8 / 3)));
    const step = Math.ceil(h / n), pad = Math.ceil(step * 0.35);
    const out = [];
    for (let i = 0; i < n; i++) {
      const top = Math.max(0, i * step - pad), bottom = Math.min(h, (i + 1) * step + pad);
      if (bottom - top < 8) continue;
      const strip = document.createElement('canvas');
      strip.width = w; strip.height = bottom - top;
      strip.getContext('2d').drawImage(canvas, 0, top, w, bottom - top, 0, 0, w, bottom - top);
      out.push({top, bottom, url: strip.toDataURL('image/png')});
    }
    return out;
  }

  async function ask(model, url, prompt, maxTokens) {
    const resp = await fetch('/v1/chat/completions', {
      method: 'POST', headers: {'Content-Type': 'application/json', 'X-Vulcaris-Client': 'desktop'},
      body: JSON.stringify({model, temperature: 0, max_tokens: maxTokens, stream: false, messages: [{role: 'user',
        content: [{type: 'image_url', image_url: {url}}, {type: 'text', text: prompt}]}]}),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) throw Error(data.error?.message || data.error || 'The model stopped reading.');
    return data.choices?.[0]?.message?.content || '';
  }

  async function imageUrl(name) {
    if (images.has(name)) return images.get(name);
    if (!saved()) throw Error('The image is no longer open.');
    const resp = await fetch(`/api/scan-table/image?table=${table.id}&name=${encodeURIComponent(name)}`);
    if (!resp.ok) throw Error('The saved image is missing.');
    const url = await readFile(await resp.blob());
    images.set(name, url);
    return url;
  }

  async function readRow(model, name) {
    const img = await loadImage(await imageUrl(name));
    const angle = tiltOf(img);
    const canvas = canvasFor(img, angle);
    const preset = presets[table.preset];
    // Turning a photo softens its print, so only the strips use the upright copy.
    const whole = (angle ? canvasFor(img) : canvas).toDataURL('image/png');
    const reply = await ask(model, whole, preset.prompt, 4000);
    const bands = [];
    for (const strip of strips(canvas)) {
      if (stopAsked) throw Error('stopped');
      bands.push({top: strip.top, bottom: strip.bottom, text: await ask(model, strip.url, presets._band_prompt, 600)});
    }
    return api({action: 'build', preset: table.preset, reply, bands, name, height: canvas.height, angle});
  }

  async function storeRow(row) {
    const at = table.rows.findIndex(r => r.name === row.name);
    if (at >= 0) table.rows[at] = row;
    if (saved()) await api({action: 'put_row', table_id: table.id, row});
  }

  async function readPending() {
    if (busy || !table) return;
    const pending = table.rows.filter(r => r.status === 'pending' || r.status === 'error');
    if (!pending.length) return render();
    if (activeAbort || launchInProgress || preparingSources || modelArena.busy)
      return showError('Wait for the current task to finish first.');
    busy = true; stopAsked = false;
    showError('');
    render();
    try {
      $('stProgress').textContent = 'Starting the image model…';
      const model = await ensureModel();
      preparingSources = true;
      const started = performance.now();
      for (const [i, row] of pending.entries()) {
        if (stopAsked) break;
        reading = row.name;
        render();
        const left = i ? (performance.now() - started) / i * (pending.length - i) / 1000 : 0;
        $('stProgress').textContent = `Reading ${i + 1} of ${pending.length}` +
          (left ? ` · about ${left < 90 ? Math.max(5, Math.round(left / 5) * 5) + ' s' : Math.round(left / 60) + ' min'} left` : '');
        try {
          await storeRow(await readRow(model, row.name));
        } catch (err) {
          if (err.message === 'stopped') break;
          row.status = 'error';
          row.error = err.message;
          if (!latestStatus || latestStatus.lifecycle !== 'ready') throw err;
        }
        render();
      }
    } catch (err) {
      showError(err.message);
    } finally {
      busy = false;
      reading = null;
      preparingSources = false;
      render();
    }
  }

  // Which files were left out, and what the owner can do about them.
  function leftOut(files) {
    const has = pattern => files.some(f => pattern.test(f.name));
    const tips = [];
    if (has(/\.pdf$/i)) tips.push('For a PDF, add a screenshot of the page, or attach the PDF in Chat to ask about it.');
    if (has(/\.hei[cf]$/i)) tips.push('For iPhone HEIC photos, save them as JPEG first. In Windows Photos, choose Save as.');
    return tips.join(' ');
  }

  async function addFiles(files) {
    const all = [...files];
    files = all.filter(f => IMAGE_TYPES.test(f.type));
    const skipped = all.filter(f => !IMAGE_TYPES.test(f.type));
    if (!files.length) return showError(`Scan to table reads PNG, JPEG, WebP, GIF and BMP images. ${leftOut(skipped)}`.trim());
    if (files.some(f => f.size > 15 * 1024 * 1024)) return showError('Each image can be up to 15 MB.');
    if (busy) return showError('Wait for the current reading to finish or stop it first.');
    if (!visionModels().length) { describeModel(); return showError('Set up a model that reads images first.'); }
    showError('');
    try {
      if (!table) await startTable($('stPreset').value, defaultTitle());
      const taken = new Set(table.rows.map(r => r.name));
      for (const file of files) {
        let name = file.name.replace(/[<>:"/\\|?*\x00-\x1f]/g, '_').slice(-120);
        for (let n = 2; taken.has(name); n++) name = name.replace(/(?: \(\d+\))?(\.\w+)$/, ` (${n})$1`);
        taken.add(name);
        const url = file.data || await readFile(file);
        if (saved()) await api({action: 'put_image', table_id: table.id, name, data: url});
        images.set(name, url);
        table.rows.push({name, status: 'pending'});
      }
    } catch (err) { return showError(err.message); }
    render();
    readPending();
    if (skipped.length) showError(`${skipped.length} file${skipped.length === 1 ? ' was' : 's were'} left out because only images can be read here. ${leftOut(skipped)}`.trim());
  }

  function defaultTitle() {
    const label = presets[$('stPreset').value].label;
    return `${label} · ${new Date().toLocaleDateString(undefined, {month: 'short', day: 'numeric', year: 'numeric'})}`;
  }

  async function startTable(preset, title) {
    table = isPrivate() ? {id: null, title, preset, rows: []} : await api({action: 'create', preset, title});
    images = new Map();
    selected = null; filter = 'all';
  }

  async function filesFromDrop(items) {
    const out = [];
    const walk = entry => new Promise(resolve => {
      if (entry.isFile) return entry.file(f => { out.push(f); resolve(); }, () => resolve());
      if (!entry.isDirectory) return resolve();
      const reader = entry.createReader();
      const batch = () => reader.readEntries(async list => {
        if (!list.length) return resolve();
        for (const child of list) await walk(child);
        batch();
      }, () => resolve());
      batch();
    });
    for (const item of [...items]) {
      const entry = item.webkitGetAsEntry?.();
      if (entry) await walk(entry);
      else if (item.getAsFile?.()) out.push(item.getAsFile());
    }
    return out.sort((a, b) => a.name.localeCompare(b.name, undefined, {numeric: true}));
  }

  // ---------- rendering ----------

  function chip(row) {
    const [cls, text] = row.status === 'checked' ? ['ok', '✓ Checked'] : row.status === 'review'
      ? (row.reviewed ? ['ok', '✓ Reviewed'] : ['review', '! Needs review'])
      : row.status === 'error' ? ['error', 'Could not read'] : ['wait', row.name === reading ? 'Reading…' : busy ? 'Waiting' : 'Not read yet'];
    return node('span', 'st-chip ' + cls, text);
  }

  function needsReview(row) { return row.status === 'error' || (row.status === 'review' && !row.reviewed); }

  function render() {
    $('stBusyBadge').hidden = !busy;
    if (!table) {
      $('stStart').hidden = false; $('stTable').hidden = true;
      describeModel();
      return;
    }
    $('stStart').hidden = true; $('stTable').hidden = false;
    if (document.activeElement !== $('stName')) $('stName').value = table.title;
    $('stPrivate').hidden = saved();
    const rows = table.rows;
    const done = rows.filter(r => r.fields).length, review = rows.filter(needsReview).length;
    const pending = rows.filter(r => r.status === 'pending' || r.status === 'error').length;
    if (!busy) $('stProgress').textContent = rows.length ? `${done} of ${rows.length} read · ${review} to review` : 'No images yet';
    $('stStop').hidden = !busy;
    $('stContinue').hidden = busy || !pending;
    $('stContinue').textContent = `Read ${pending} remaining`;
    for (const id of ['stCsv', 'stCsvItems']) $(id).disabled = !done;
    $('stAdd').disabled = busy;
    for (const tab of document.querySelectorAll('.st-tabs [data-filter]')) {
      tab.setAttribute('aria-selected', String(tab.dataset.filter === filter));
      const count = tab.dataset.filter === 'review' ? review : tab.dataset.filter === 'checked' ? done - rows.filter(r => r.fields && needsReview(r)).length : rows.length;
      tab.textContent = `${{all: 'All', review: 'Needs review', checked: 'Checked'}[tab.dataset.filter]} (${count})`;
    }
    const keys = presets[table.preset].fields;
    const head = node('tr');
    // With a document open, only the columns that tell rows apart stay, and the status stays first in view.
    const optional = key => !['vendor', 'total'].includes(key);
    head.append(node('th', null, 'File'), node('th', null, 'Status'), ...keys.map(k => node('th', optional(k) ? 'st-opt' : null, LABELS[k])));
    $('stGrid').tHead.replaceChildren(head);
    const body = $('stGrid').tBodies[0];
    body.replaceChildren();
    const shown = rows.filter(r => filter === 'all' || (filter === 'review' ? needsReview(r) : r.fields && !needsReview(r)));
    for (const row of shown) {
      const tr = node('tr');
      tr.tabIndex = 0;
      tr.setAttribute('aria-selected', String(row.name === selected));
      const status = node('td'); status.append(chip(row));
      tr.append(node('td', null, row.name), status);
      for (const key of keys) {
        const f = row.fields?.[key];
        const td = node('td', [MONEY.has(key) && 'num', optional(key) && 'st-opt'].filter(Boolean).join(' '),
          f ? (MONEY.has(key) ? money(f.value, row.currency) : f.value ?? '') : '');
        if (f && f.value != null && !f.found_again) td.title = 'Not found again in the image';
        tr.append(td);
      }
      tr.onclick = () => select(row.name);
      tr.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); select(row.name); } };
      body.append(tr);
    }
    if (!shown.length) {
      const tr = node('tr'), td = node('td', null, filter === 'review' ? 'Nothing waits for review.' : 'No rows here yet.');
      td.colSpan = keys.length + 2; tr.append(td); body.append(tr);
    }
    renderDetail();
  }

  function select(name) {
    selected = selected === name ? null : name;
    render();
    if (!selected) return;
    $('stDetail').querySelector('input, button')?.focus({preventScroll: true});
    if (innerWidth <= 900) $('stDetail').scrollIntoView({block: 'start'});
  }

  async function edit(row, edits, dateOrder) {
    try {
      const next = await api({action: 'recheck', row, edits, date_order: dateOrder});
      await storeRow(next);
      showError('');
    } catch (err) { showError(err.message); }
    render();
  }

  // Buttons that settle which way round a document writes its dates.
  function dateChoice(row) {
    const open = r => r.fields && !r.date_settled && Object.values(r.fields).some(x => x.note && !x.edited);
    const others = open(row) ? table.rows.filter(r => r !== row && open(r)) : [];
    const line = node('div', 'st-date');
    const all = node('input'); all.type = 'checkbox';
    for (const [order, text] of [['mdy', 'Month first'], ['dmy', 'Day first']]) {
      if (row.date_settled && order === row.date_order) continue;
      const pick = node('button', 'btn', text); pick.type = 'button';
      pick.onclick = async () => {
        for (const r of all.checked ? others : []) await storeRow(await api({action: 'recheck', row: r, edits: {}, date_order: order}));
        edit(row, {}, order);
      };
      line.append(pick);
    }
    if (others.length) {
      const label = node('label');
      label.append(all, ` Also for ${others.length} other date${others.length === 1 ? '' : 's'} like this`);
      line.append(label);
    }
    return line;
  }

  function renderDetail() {
    const box = $('stDetail');
    const row = table?.rows.find(r => r.name === selected);
    $('stDetail').parentElement.classList.toggle('with-detail', !!row);
    box.hidden = !row;
    if (!row) return box.replaceChildren();
    const head = node('div', 'st-bar');
    head.append(node('strong', null, row.name));
    const end = node('span', 'st-bar-end');
    const close = node('button', 'btn', 'Close'); close.type = 'button'; close.onclick = () => select(row.name);
    const remove = node('button', 'btn', 'Remove'); remove.type = 'button';
    remove.disabled = busy;
    remove.onclick = async () => {
      if (!confirm(`Remove ${row.name} from this table?`)) return;
      try {
        if (saved()) await api({action: 'remove_image', table_id: table.id, name: row.name});
        table.rows = table.rows.filter(r => r !== row); images.delete(row.name); selected = null;
      } catch (err) { showError(err.message); }
      render();
    };
    end.append(remove, close); head.append(end);
    const picture = node('div', 'st-image');
    const img = node('img'); img.alt = row.name;
    imageUrl(row.name).then(async url => { img.src = row.angle ? canvasFor(await loadImage(url), row.angle).toDataURL('image/jpeg', 0.9) : url; }).catch(() => { img.alt = 'The image is missing.'; });
    picture.append(img);
    const marks = new Map();
    const mark = (key, loc) => {
      if (!loc || !row.height) return;
      const m = node('div', 'st-mark');
      m.style.top = (loc.top / row.height * 100) + '%';
      m.style.height = ((loc.bottom - loc.top) / row.height * 100) + '%';
      picture.append(m); marks.set(key, m);
    };
    const hover = (el, key) => {
      const on = v => marks.get(key)?.classList.toggle('on', v);
      el.addEventListener('mouseenter', () => on(true)); el.addEventListener('mouseleave', () => on(false));
      el.addEventListener('focusin', () => { on(true); marks.get(key)?.scrollIntoView({block: 'nearest'}); });
      el.addEventListener('focusout', () => on(false));
    };
    if (!row.fields) {
      box.replaceChildren(head, picture,node('p', row.status === 'error' ? 'st-error' : 'st-note',
        row.status === 'error' ? row.error || 'This image could not be read.' : 'Not read yet.'));
      return;
    }
    const checks = node('ul', 'st-checks');
    for (const c of [...row.checks].sort((a, b) => a.ok - b.ok)) checks.append(node('li', c.ok ? 'ok' : 'bad', c.text));
    box.replaceChildren(head, node('h4', null, 'Checks'), checks);
    if (!row.date_settled && Object.values(row.fields).some(f => f.note && !f.edited)) box.append(dateChoice(row));
    box.append(picture);
    const fields = node('div', 'st-fields');
    for (const key of presets[table.preset].fields) {
      const f = row.fields[key];
      const wrap = node('div', 'st-field');
      const id = 'stF_' + key;
      const label = node('label', null, LABELS[key]); label.htmlFor = id;
      const input = node('input'); input.id = id;
      input.value = MONEY.has(key) ? (f.value ?? '') : f.kind === 'date' ? (f.value ?? f.printed ?? '') : (f.value ?? '');
      input.placeholder = 'Not printed';
      input.onchange = () => edit(row, {[key]: input.value.trim() || (f.printed == null ? null : '')});
      wrap.append(label, input);
      const parts = [];
      if (f.edited) parts.push('Edited by you.');
      else if (f.value != null) parts.push(f.found_again ? 'Found again in the image.' : 'Not found again. Check it against the image.');
      if (f.note && !f.edited) parts.push(f.note);
      if (f.printed && f.kind === 'date' && f.printed !== f.value) parts.push(`Printed “${f.printed}”.`);
      const small = node('small', !f.found_again && f.value != null ? 'miss' : null, parts.join(' '));
      wrap.append(small);
      if (f.note && !f.edited) {
        if (row.date_settled) wrap.append(dateChoice(row));
      }
      mark(key, f.location); hover(wrap, key);
      fields.append(wrap);
    }
    const items = node('div', 'st-items');
    const itemEdits = () => [...items.querySelectorAll('.st-item')].map(el => ({
      description: el.children[0].value.trim() || null, amount: el.children[1].value.trim() || null, edited: true}));
    row.items.forEach((item, i) => {
      const line = node('div', 'st-item' + (item.found_again ? '' : ' miss'));
      const d = node('input'); d.value = item.description ?? ''; d.setAttribute('aria-label', `Line ${i + 1} description`);
      const a = node('input', 'num'); a.value = item.amount ?? ''; a.setAttribute('aria-label', `Line ${i + 1} amount`);
      const x = node('button', null, '×'); x.type = 'button'; x.title = 'Remove line'; x.setAttribute('aria-label', `Remove line ${i + 1}`);
      d.onchange = a.onchange = () => edit(row, {items: itemEdits()});
      x.onclick = () => { line.remove(); edit(row, {items: itemEdits()}); };
      if (!item.found_again && !item.edited) line.title = 'Not found again on one line of the image';
      line.append(d, a, x);
      mark('item' + i, item.location); hover(line, 'item' + i);
      items.append(line);
    });
    const addLine = node('button', 'btn', 'Add line'); addLine.type = 'button';
    addLine.style.cssText = 'justify-self:start;font-size:12px;padding:3px 10px';
    addLine.onclick = () => edit(row, {items: [...itemEdits(), {description: 'New line', amount: '0.00', edited: true}]});
    items.append(addLine);
    box.append(node('h4', null, 'Values'), fields,
               node('h4', null, `Line items (${row.items.length})`), items);
    if (row.status === 'review') {
      const ok = node('button', 'btn' + (row.reviewed ? '' : ' primary'), row.reviewed ? 'Undo reviewed' : 'Mark as reviewed');
      ok.type = 'button';
      ok.onclick = () => edit(row, {reviewed: row.reviewed ? null : true});
      const why = node('p', 'st-note', 'Correct a value and the checks run again, or mark the row as reviewed to keep it as it is.');
      box.append(why, ok);
    }
  }

  async function exportCsv(kind) {
    try {
      const data = await api(saved() ? {action: 'csv', table_id: table.id, kind}
                                    : {action: 'csv', table: {preset: table.preset, rows: table.rows}, kind});
      const blob = new Blob(['\ufeff' + data.csv], {type: 'text/csv;charset=utf-8'});
      const a = node('a');
      a.href = URL.createObjectURL(blob);
      a.download = (table.title || 'table').replace(/[<>:"/\\|?*\x00-\x1f]/g, '_') + (kind === 'items' ? ' - line items' : '') + '.csv';
      document.body.append(a); a.click(); a.remove();
      setTimeout(() => URL.revokeObjectURL(a.href), 1000);
    } catch (err) { showError(err.message); }
  }

  async function renderSaved() {
    const box = $('stSaved');
    if (isPrivate()) {
      box.replaceChildren(node('p', 'st-note', 'Private Session: new tables are not saved, and saved tables stay hidden until you turn Private off.'));
      return;
    }
    let list = [];
    try { list = (await api({action: 'list'})).tables; } catch (err) { return showError(err.message); }
    box.replaceChildren();
    if (!list.length) return;
    const wrap = node('div', 'st-saved');
    wrap.append(node('h3', null, 'Your tables'));
    for (const t of list) {
      const line = node('div', 'st-saved-row');
      const text = node('div');
      text.append(node('strong', null, t.title));
      const made = t.created ? new Date(t.created).toLocaleString(undefined, {month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit'}) + ' · ' : '';
      text.append(node('small', null, made + `${t.count} image${t.count === 1 ? '' : 's'}` +
        (t.review ? ` · ${t.review} to review` : '') + (t.pending ? ` · ${t.pending} not read yet` : '')));
      const open = node('button', 'btn', 'Open'); open.type = 'button';
      open.onclick = async () => {
        try { table = await api({action: 'get', table_id: t.id}); images = new Map(); selected = null; filter = 'all'; render(); }
        catch (err) { showError(err.message); }
      };
      const del = node('button', 'btn', 'Delete'); del.type = 'button';
      del.setAttribute('aria-label', `Delete ${t.title}`);
      del.onclick = async () => {
        if (!confirm(`Delete “${t.title}” and its ${t.count} saved image${t.count === 1 ? '' : 's'}? This cannot be undone.`)) return;
        try { await api({action: 'delete', table_id: t.id}); } catch (err) { showError(err.message); }
        renderSaved();
      };
      line.append(text, open, del);
      wrap.append(line);
    }
    box.append(wrap);
  }

  function wire() {
    wired = true;
    const drop = $('stDrop');
    $('stPick').onclick = () => $('stFiles').click();
    $('stPickFolder').onclick = () => $('stFolder').click();
    $('stAdd').onclick = () => $('stFiles').click();
    for (const id of ['stFiles', 'stFolder']) {
      $(id).onchange = e => { const files = [...e.target.files]; e.target.value = ''; addFiles(files); };
    }
    drop.ondragover = e => { e.preventDefault(); drop.classList.add('over'); };
    drop.ondragleave = () => drop.classList.remove('over');
    drop.ondrop = async e => {
      e.preventDefault(); drop.classList.remove('over');
      addFiles(await filesFromDrop(e.dataTransfer.items));
    };
    drop.onkeydown = e => { if (e.target === drop && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); $('stFiles').click(); } };
    $('view-tables').addEventListener('dragover', e => { if (table) e.preventDefault(); });
    $('view-tables').addEventListener('drop', async e => {
      if (!table || drop.contains(e.target)) return;
      e.preventDefault();
      addFiles(await filesFromDrop(e.dataTransfer.items));
    });
    $('stSample').onclick = async () => {
      if (busy) return;
      if (!visionModels().length) { describeModel(); return showError('Set up a model that reads images first.'); }
      try {
        const files = (await api({action: 'sample'})).files;
        table = null;
        $('stPreset').value = 'receipt';
        await startTable('receipt', 'Sample receipts');
        addFiles(files.map(f => ({name: f.name, type: 'image/png', size: f.data.length, data: f.data})));
      } catch (err) { showError(err.message); }
    };
    $('stStop').onclick = () => { stopAsked = true; $('stProgress').textContent = 'Stopping after this image…'; };
    $('stContinue').onclick = () => readPending();
    $('stCsv').onclick = () => exportCsv('rows');
    $('stCsvItems').onclick = () => exportCsv('items');
    $('stCsvItems').classList.add('power-only');
    $('stClose').onclick = () => {
      if (busy) return showError('Stop reading before you close this table.');
      if (!saved() && table.rows.some(r => r.fields) && !confirm('This Private table is not saved. Close it anyway?')) return;
      table = null; images = new Map(); selected = null;
      render(); renderSaved();
    };
    $('stName').onchange = async () => {
      const title = $('stName').value.trim();
      if (!title) { $('stName').value = table.title; return; }
      table.title = title;
      if (saved()) try { await api({action: 'rename', table_id: table.id, title}); } catch (err) { showError(err.message); }
    };
    for (const tab of document.querySelectorAll('.st-tabs [data-filter]')) {
      tab.onclick = () => { filter = tab.dataset.filter; render(); };
    }
  }

  return {
    async open() {
      if (!wired) wire();
      try { presets = presets || await api({action: 'presets'}); } catch (err) { return showError(err.message); }
      render();
      if (!table) renderSaved();
    },
    leave() { $('stDetail')?.querySelectorAll('.st-mark.on').forEach(m => m.classList.remove('on')); },
    get busy() { return busy; },
  };
})();

// Model arena: two installed models answer the same prompt; the owner votes before seeing names.
const modelArena = (() => {
  const $ = id => byId(id);
  const TASKS = {all: 'All', everyday: 'Everyday', reasoning: 'Reasoning', coding: 'Coding', documents: 'Documents'};
  let board = null, tab = 'all', round = null, busy = false, abort = null, wired = false;

  const node = (tag, cls, text) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  };
  const installed = () => allModels.map(r => r.model).filter(m => m.local_path);
  const name = id => { const m = allModels.find(r => r.model.id === id)?.model; return m ? (m.name || '').replace(/\s+Instruct$/i, '') || modelLabel(id) : modelLabel(id); };
  const visible = text => String(text || '').replace(/<think>[\s\S]*?(<\/think>|$)/g, '').trim();

  async function api(body) { return localRequest('/api/arena', body); }

  function fillPickers() {
    const models = installed();
    const a = $('arModelA'), b = $('arModelB');
    const keepA = a.value, keepB = b.value;
    for (const sel of [a, b]) sel.replaceChildren(...models.map(m => new Option(name(m.id), m.id)));
    const enough = models.length >= 2;
    $('arNeed').hidden = enough;
    $('arNeed').replaceChildren();
    if (!enough) {
      $('arNeed').append(models.length ? 'Install a second model to compare. ' : 'Install two models to compare. ');
      const open = node('button', 'btn', 'Open Models'); open.type = 'button'; open.onclick = () => switchView('models');
      $('arNeed').append(open);
    }
    if (!enough) { $('arGo').disabled = true; return; }
    const first = models.find(m => m.id === keepA) || models.find(m => m.id === selectedModelId) || models[0];
    a.value = first.id;
    b.value = (models.find(m => m.id === keepB && m.id !== first.id) || models.find(m => m.id !== first.id)).id;
    $('arGo').disabled = busy;
  }

  async function generate(modelId, prompt, side) {
    selectedModelId = modelId;
    renderModelSelectors();
    $('arStatus').textContent = `Loading the model for Answer ${side}…`;
    abort = new AbortController();
    await readyForSources(false);
    abort.signal.throwIfAborted();
    preparingSources = true;
    $('arStatus').textContent = `Answer ${side} is writing…`;
    const body = $('arBody' + side);
    const t0 = performance.now();
    let first = null, text = '', tokens = null;
    const resp = await fetch('/v1/chat/completions', {
      method: 'POST', signal: abort.signal,
      headers: {'Content-Type': 'application/json', 'X-Vulcaris-Client': 'desktop'},
      body: JSON.stringify({model: modelId, stream: true, max_tokens: 1200, stream_options: {include_usage: true},
                            messages: [{role: 'user', content: prompt}]}),
    });
    if (!resp.ok) throw Error((await resp.text()) || 'The model stopped.');
    const reader = resp.body.getReader(), dec = new TextDecoder();
    let buf = '';
    while (true) {
      const {done, value} = await reader.read();
      if (done) break;
      buf += dec.decode(value, {stream: true});
      const lines = buf.split('\n');
      buf = lines.pop();
      for (const raw of lines) {
        const line = raw.trim();
        if (!line.startsWith('data:') || line === 'data: [DONE]') continue;
        try {
          const obj = JSON.parse(line.slice(5).trim());
          const delta = obj.choices?.[0]?.delta || {};
          if ((delta.content || delta.reasoning_content) && first === null) first = (performance.now() - t0) / 1000;
          if (delta.content) { text += delta.content; renderFormattedInto(body, visible(text) || '…'); }
          if (obj.usage?.completion_tokens) tokens = obj.usage.completion_tokens;
        } catch {}
      }
    }
    if (!visible(text)) body.textContent = 'No answer text.';
    return {model_id: modelId, seconds: (performance.now() - t0) / 1000, first_token_seconds: first, tokens};
  }

  async function compare() {
    const prompt = $('arPrompt').value.trim();
    const a = $('arModelA').value, b = $('arModelB').value;
    $('arError').textContent = '';
    if (!prompt) return $('arError').textContent = 'Write a prompt or pick an example.';
    if (a === b) return $('arError').textContent = 'Choose two different models.';
    if (busy || activeAbort || launchInProgress || preparingSources || scanTable.busy)
      return $('arError').textContent = 'Wait for the current task to finish first.';
    // Positions are shuffled so the order you picked says nothing about which answer is which.
    const order = Math.random() < 0.5 ? [a, b] : [b, a];
    const previous = selectedModelId;
    round = {prompt, order, answers: [], voted: null};
    busy = true;
    document.documentElement.classList.add('arena-blind');
    render();
    for (const i of [1, 2]) { $('arBody' + i).replaceChildren(); $('arMeta' + i).textContent = ''; $('arBody' + i).closest('.ar-answer').classList.remove('won'); }
    try {
      for (const [i, id] of order.entries()) round.answers.push(await generate(id, prompt, i + 1));
      $('arStatus').textContent = 'Both answers are in. Vote to see which model wrote each.';
    } catch (err) {
      round = null;
      $('arError').textContent = err.name === 'AbortError' ? 'Stopped. Nothing was saved.' : err.message;
      $('arStatus').textContent = '';
      document.documentElement.classList.remove('arena-blind');
    } finally {
      busy = false; abort = null; preparingSources = false;
      selectedModelId = previous;
      renderModelSelectors();
      render();
    }
  }

  async function vote(winner) {
    if (!round || round.voted || round.answers.length < 2) return;
    const [one, two] = round.answers;
    round.voted = winner;
    document.documentElement.classList.remove('arena-blind');
    try {
      if (airlockState?.ephemeral_mode) {
        $('arStatus').textContent = 'Private Session: this vote is not saved.';
      } else {
        board = await api({action: 'vote', prompt: round.prompt, winner, a: one, b: two});
        $('arStatus').textContent = 'Vote saved.';
      }
    } catch (err) { $('arError').textContent = err.message; }
    for (const [i, ans] of [one, two].entries()) {
      const writing = ans.seconds - (ans.first_token_seconds || 0);
      const speed = ans.tokens >= 20 && writing > 0.05 ? ` · ${(ans.tokens / writing).toFixed(1)} tokens/s` : '';
      $('arMeta' + (i + 1)).textContent = `${name(ans.model_id)} · ${ans.seconds.toFixed(1)} s` +
        (ans.first_token_seconds != null ? `, first text after ${ans.first_token_seconds.toFixed(1)} s` : '') + speed;
      $('arBody' + (i + 1)).closest('.ar-answer').classList.toggle('won', winner === (i ? 'b' : 'a'));
    }
    render();
  }

  function renderBoard() {
    if (!board) return;
    const tabs = $('arBoardTabs');
    tabs.replaceChildren();
    for (const key of ['all', ...Object.keys(board.by_task)]) {
      const btn = node('button', null, TASKS[key] || key);
      btn.type = 'button'; btn.setAttribute('role', 'tab');
      btn.setAttribute('aria-selected', String(tab === key));
      btn.onclick = () => { tab = key; renderBoard(); };
      tabs.append(btn);
    }
    if (tab !== 'all' && !board.by_task[tab]) tab = 'all';
    const rows = tab === 'all' ? board.overall : board.by_task[tab];
    const head = node('tr');
    for (const h of ['Model', 'Votes', 'Preferred', 'Won', 'Tied', 'Lost', 'Both bad', 'Speed (measured)']) head.append(node('th', null, h));
    $('arBoard').tHead.replaceChildren(head);
    const body = $('arBoard').tBodies[0];
    body.replaceChildren();
    for (const r of rows) {
      const tr = node('tr');
      tr.append(node('td', null, name(r.model_id)), node('td', 'num', r.comparisons), node('td', 'num', Math.round(r.rate * 100) + '%'),
                node('td', 'num', r.wins), node('td', 'num', r.ties), node('td', 'num', r.losses), node('td', 'num', r.both_bad),
                node('td', 'num', r.tokens_per_second ? r.tokens_per_second + ' tokens/s' : '—'));
      body.append(tr);
    }
    if (!rows.length) {
      const tr = node('tr'), td = node('td', null, 'No votes yet. Compare two models to start your leaderboard.');
      td.colSpan = 8; tr.append(td); body.append(tr);
    }
    const favs = Object.entries(board.favourites || {}).map(([t, r]) => `${TASKS[t]}: ${name(r.model_id)}`);
    $('arBoardNote').textContent = `${board.total} vote${board.total === 1 ? '' : 's'}. Preferred counts a tie as half. ` +
      'This shows what you liked, not a test score.' + (favs.length ? ` Clear favourites: ${favs.join(', ')}.` : '');
    $('arGuide').checked = board.guide_automatic;
    $('arGuide').disabled = !!airlockState?.ephemeral_mode;
    const recent = $('arRecent');
    recent.replaceChildren();
    for (const v of board.recent) {
      const line = node('div', 'ar-vote-row');
      const who = v.winner === 'a' ? name(v.a.model_id) : v.winner === 'b' ? name(v.b.model_id) : v.winner === 'tie' ? 'Tie' : 'Both bad';
      line.append(node('span', null, `${who} · ${name(v.a.model_id)} vs ${name(v.b.model_id)} · “${v.prompt.slice(0, 80)}”`));
      const del = node('button', 'btn', 'Delete'); del.type = 'button';
      del.setAttribute('aria-label', 'Delete this vote');
      del.onclick = async () => { try { board = await api({action: 'delete', id: v.id}); renderBoard(); } catch (err) { $('arError').textContent = err.message; } };
      line.append(del);
      recent.append(line);
    }
    $('arClear').disabled = !board.total;
  }

  function render() {
    $('arBusyBadge').hidden = !busy;
    $('arGo').disabled = busy || installed().length < 2;
    $('arStop').hidden = !busy;
    $('arStop').disabled = false;
    for (const id of ['arModelA', 'arModelB', 'arPrompt']) $(id).disabled = busy;
    $('arRound').hidden = !round;
    $('arVote').hidden = !round || busy || round.answers.length < 2 || !!round.voted;
    renderBoard();
  }

  function wire() {
    wired = true;
    $('arGo').onclick = compare;
    $('arStop').onclick = () => {
      abort?.abort();
      if (busy) $('arStatus').textContent = 'Stopping when the model has finished loading…';
      $('arStop').disabled = true;
    };
    $('arPrompt').onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey)) compare(); };
    for (const btn of $('arVote').querySelectorAll('[data-winner]')) btn.onclick = () => vote(btn.dataset.winner);
    $('arGuide').onchange = async () => {
      try { board = await api({action: 'guide', on: $('arGuide').checked}); } catch (err) { $('arError').textContent = err.message; }
      renderBoard();
    };
    $('arClear').onclick = async () => {
      if (!confirm(`Delete all ${board.total} votes? Your leaderboard starts over and Automatic stops using it.`)) return;
      try { board = await api({action: 'clear'}); } catch (err) { $('arError').textContent = err.message; }
      renderBoard();
    };
  }

  return {
    async open() {
      if (!wired) wire();
      fillPickers();
      try { board = await api({action: 'board'}); } catch (err) { $('arError').textContent = err.message; }
      const starters = $('arStarters');
      if (board && !starters.childElementCount) {
        for (const s of board.starters) {
          const b = node('button', null, s.label); b.type = 'button';
          b.onclick = () => { $('arPrompt').value = s.prompt; $('arPrompt').focus(); };
          starters.append(b);
        }
      }
      render();
    },
    get busy() { return busy; },
  };
})();
