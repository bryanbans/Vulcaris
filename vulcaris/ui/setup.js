// The wizard owns its draft. Only Finish changes the default model.
const setupGuide = (() => {
  const dialog = document.getElementById('setupWizard');
  const field = name => document.getElementById('wizard' + name);
  const body = field('Content'), next = field('Continue'), back = field('Back');
  const steps = [
    ['What would you like to do?', 'Choose your main task. Vulcaris checks available memory and recommends a model for this PC.'],
    ['Set up the local engine', 'The engine runs models on your computer. You only need to install it once.'],
    ['Choose your model', 'Review the fit and storage cost before downloading. Installed models can be reused.'],
    ['Start and test', 'Load the model and try a short local prompt before saving your setup.'],
    ['Your setup is ready', 'Save this model as your default. You can run Setup wizard again from the sidebar.']
  ];
  let page, version = 0, task, model, rec, timer, hw, tested, testedFor, replyMs, backend, selected, draftId, changeEngine;
  // A description of the assistant the owner wants; it picks the task, and Finish creates or returns to the assistant.
  let request = '', reason = '', resume = null, existing = false, returnTo = '';
  const taskNames = {chat:'Everyday chat',coding:'Coding',vision:'Images'};
  const current = id => dialog.open && id === version;
  const fmt = n => Number(n).toLocaleString(undefined,{maximumFractionDigits:1});
  function add(parent, tag, text, cls) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    parent.append(node);
    return node;
  }
  function panel(title, detail) {
    const box = add(body,'div',null,'guideBox');
    add(box,'strong',title);
    if (detail) add(box,'p',detail);
    return box;
  }
  function facts(box, pairs) {
    const list = add(box,'dl');
    for (const [key,value] of pairs) {
      add(list,'dt',key);
      add(list,'dd',value);
    }
  }
  function status(text) {field('Status').textContent = text;}
  function transfer(text = '', percent = null) {
    field('Transfer').hidden = !text;
    field('TransferText').textContent = text;
    if (percent == null) field('Progress').removeAttribute('value');
    else field('Progress').value = percent;
  }
  async function trackEngine(id) {
    if (!current(id) || !setupInProgress) return;
    try {
      const info = await localRequest('/api/setup/progress');
      if (!current(id) || !setupInProgress) return;
      if (info.phase === 'download') {
        const percent = info.total ? 100 * info.done / info.total : null;
        const size = percent == null ? '' : ' · ' + fmt(percent) + '%';
        const speed = info.speed ? ' · ' + fmt(info.speed) + ' MiB/s' : '';
        transfer('Downloading ' + info.component + size + speed, percent);
      } else if (info.phase === 'extract') transfer('Unpacking ' + info.component + '…');
      else if (info.phase === 'check') transfer('Checking engine startup…');
    } catch {
      // The install request owns the outcome. A lost progress update is recoverable.
    }
    if (current(id) && setupInProgress) timer = setTimeout(() => trackEngine(id), 800);
  }
  function fail(err) {
    status('');
    field('Error').textContent = err.message || String(err);
    field('Error').scrollIntoView({block:'nearest'});
  }
  function bind(button, label, action) {
    button.textContent = label;
    button.disabled = !action;
    const id = version;
    button.onclick = async () => {
      if (!action || !current(id)) return;
      button.disabled = true;
      field('Error').textContent = '';
      try {await action(id);}
      catch (err) {if (current(id)) fail(err);}
      finally {if (current(id) && button.isConnected) button.disabled = false;}
    };
  }
  function extra(parent, label, action) {
    const button = add(parent,'button',null,'btn');
    bind(button,label,action);
    return button;
  }
  function primary(label, fn) {bind(next,label,fn);}
  function select(label, options, value, onchange) {
    const wrap = add(body,'label',label,'guideLabel');
    const input = add(wrap,'select');
    input.setAttribute('aria-label',label);
    for (const [key,text] of options) input.add(new Option(text,key));
    input.value = value;
    input.onchange = () => onchange(input.value);
    return input;
  }
  const power = () => document.documentElement.dataset.workspace === 'advanced';
  // A reply counts only for the exact model and settings that produced it.
  const runKey = st => st?.active_model && st.active_plan ? [st.active_model.id,st.active_plan.recommended_context,
    st.active_plan.kv_quant,st.active_plan.gpu_layers,st.active_plan.tier_mode].join('|') : '';
  function forget() {tested = false; testedFor = ''; replyMs = null;}
  function ready(st) {
    return st?.backend_mode === 'llama-server' && st.lifecycle === 'ready' && st.active_model?.id === model?.id;
  }
  async function show(number, keepFocus = false) {
    clearTimeout(timer);
    const id = ++version;
    page = number;
    const [title, intro] = steps[page-1];
    field('Title').textContent = title;
    field('Intro').textContent = intro;
    field('Error').textContent = '';
    status('');
    transfer();
    body.replaceChildren();
    field('Body').scrollTop = 0;
    Array.from(field('Steps').children).forEach((li,i) => {
      li.classList.toggle('done',i+1 < page);
      li.setAttribute('aria-label','Step '+(i+1)+' of 5, '+li.textContent);
      if (i+1 === page) li.setAttribute('aria-current','step');
      else li.removeAttribute('aria-current');
    });
    back.hidden = page === 1;
    back.disabled = false;
    back.onclick = () => show(page-1);
    primary('Checking…');
    if (!keepFocus) field('Title').focus();
    try {
      await [computer,engine,chooseModel,test,finish][page-1](id);
    } catch (err) {
      if (current(id)) {
        fail(err);
        primary('Try again',() => show(page));
      }
    }
  }
  async function computer(id) {
    const device = await localRequest('/api/hardware?refresh=1');
    if (!current(id)) return;
    hw = hwInfo = device;
    tuning.machine(add(body,'div',null,'wizardMachine'),hw);
    const describe = add(body,'label','Describe what you want help with (optional)','guideLabel');
    const words = add(describe,'input');
    words.className = 'wizardRequest';
    words.maxLength = 600;
    words.placeholder = 'e.g. Read my scanned receipts and list the totals';
    words.value = request;
    const why = add(body,'p',reason,'guideHint wizardWhy');
    let timerWords;
    words.oninput = () => {
      clearTimeout(timerWords);
      timerWords = setTimeout(async () => {
        request = words.value.trim();
        if (!request) { reason = ''; why.textContent = ''; return; }
        try {
          const plan = await localRequest('/api/spaces/assistant-plan',{request});
          if (!current(id) || words.value.trim() !== request) return;
          task = plan.workload;
          selected = ''; forget();
          reason = `Suggested task: ${taskNames[task]}. ${plan.reasons.job} Vulcaris will set up your assistant after the model is ready.`;
          why.textContent = reason;
          for (const radio of body.querySelectorAll('input[name=localTask]')) radio.checked = radio.value === task;
        } catch {}
      }, 350);
    };
    const group = add(body,'fieldset');
    add(group,'legend','Main task');
    for (const [key,title,detail] of [
      ['chat','Everyday chat','Writing and questions'],['coding','Coding','Code and debugging'],
      ['vision','Images','Screenshots and scans']
    ]) {
      const label = add(group,'label');
      const radio = add(label,'input');
      radio.type = 'radio';
      radio.name = 'localTask';
      radio.value = key;
      radio.checked = key === task;
      radio.onchange = () => {task = key; selected = ''; forget();};
      add(label,'strong',title);
      add(label,'span',detail);
    }
    add(body,'p','You have ' + fmt(hw.disk_free_gb) + ' GiB of free storage. You choose what to download. Your chats and existing models stay in place.','guideHint');
    primary('Check engine',() => show(2));
  }
  async function engine(id) {
    if (setupInProgress) {
      transfer('Installing the local engine…');
      trackEngine(id);
      const check = () => {
        if (!current(id)) return;
        if (!setupInProgress) show(2,true);
        else setTimeout(check, 800);
      };
      check();
      return;
    }
    hw = hwInfo;
    if (hw.llama_server_path && !changeEngine) {
      const existing = panel('Local engine found', (hw.engine_backend ? hw.engine_backend.toUpperCase() + ' engine. ' : '') + 'Model startup is checked in the test step.');
      if (!airlockState.airlock_locked) extra(existing,'Change engine',() => {changeEngine = true; show(2);});
      primary('Choose model',() => show(3));
      return;
    }
    const options = [['auto','Automatic · '+hw.gpu_backend.toUpperCase()],['cpu','CPU only']];
    if (hw.os_name.startsWith('Windows') && hw.gpus.some(g => /AMD|Radeon/i.test(g.name))) {
      options.splice(1,0,['vulkan','Vulkan'],['rocm','AMD HIP / ROCm · Experimental']);
    }
    select('Acceleration',options,backend,value => {
      backend = value;
      show(2,true);
    });
    if (backend === 'rocm') panel('AMD HIP · Experimental','Requires a compatible AMD driver and ROCm 10 runtime. Vulcaris checks for one usable GPU before replacing the engine. Physical performance qualification is pending.');
    if (airlockState.airlock_locked) {
      panel('Offline Lock is on','Exit setup and turn off Offline Lock in the top bar before checking for an engine. Then reopen Setup wizard.');
      primary('Exit setup',() => dialog.close());
      return;
    }
    const box = panel(changeEngine ? 'Change local engine' : 'Engine required','Check the download size on GitHub first. No models are included in the engine download. Stop any active model before changing engines.');
    const check = async id => {
      status('Checking the available engine package…');
      const data = await localRequest('/api/setup',{backend,dry_run:true});
      if (!current(id)) return;
      status('');
      box.replaceChildren();
      add(box,'strong',data.asset.backend.toUpperCase() + ' engine');
      add(box,'p',data.archives.length > 1 ? 'Includes the engine and CUDA runtime.' : data.asset.asset_name);
      const size = data.download_mib ? fmt(data.download_mib)+' MiB' : 'Size unavailable';
      facts(box,[['Download',size],['Free disk',fmt(hw.disk_free_gb)+' GiB']]);
      primary('Install engine',async id => {
        back.disabled = true;
        body.querySelector('select').disabled = true;
        setupInProgress = true;
        status('Keep Vulcaris open until installation finishes.');
        next.textContent = 'Installing…';
        transfer('Connecting to GitHub…');
        trackEngine(id);
        try {
          await localRequest('/api/setup',{backend,dry_run:false});
          const device = await localRequest('/api/hardware?refresh=1');
          hwInfo = device;
          renderHardware(hwInfo,null);
          if (!current(id)) return;
          hw = device;
          if (!hw.llama_server_path) throw new Error('Engine not detected. Retry with CPU only.');
          changeEngine = false;
          setupInProgress = false;
          return show(2);
        } finally {
          setupInProgress = false;
          if (current(id)) {
            transfer();
            next.textContent = 'Retry installation';
            back.disabled = false;
            body.querySelector('select').disabled = false;
          }
          renderLocalSetup();
        }
      });
    };
    primary('Check download size',check);
  }
  async function chooseModel(id) {
    const query = '?workload='+task+'&reserve_gb='+reserveValue();
    const [pick,catalog] = await Promise.all([localRequest('/api/recommend'+query),localRequest('/api/models')]);
    if (!current(id)) return;
    const options = catalog.models.map(x => x.model).filter(m => m.capabilities.includes(task));
    if (!options.some(m => m.id === selected)) selected = pick.model.id;
    function downloadLabel(m) {
      const size = (m.local_path ? 0 : m.size_gb) +
        (m.mmproj_filename && !m.local_mmproj_path ? m.mmproj_size_gb || m.scratch_gb : 0);
      if (!size) return 'Installed';
      return (m.has_partial ? 'Resume · ' : '') + Number(size.toFixed(2)) + ' GB';
    }
    const menu = select('Model',options.map(m => [m.id,m.name + ' · ' + downloadLabel(m) +
      (m.id === pick.model.id ? ' · Suggested' : '')]),selected,value => {
        selected = value; forget(); show(3,true);
      });
    if (selected !== pick.model.id) {
      const custom = await localRequest('/api/recommend'+query+'&model_id='+encodeURIComponent(selected));
      if (!current(id)) return;
      rec = custom;
    } else rec = pick;
    model = rec.model;
    if (draftId !== model.id) forget();
    draftId = model.id;
    const plan = rec.plan, why = rec.explanation;
    const box = panel(rec.measurement ? 'Measured on this PC' : 'Estimated fit · '+plan.fit_label,
      why?.reason || (rec.measurement ? rec.rationale : (plan.placement_advice || model.description)));
    if (why) {
      const limit = add(box,'p',null,'guideConstraint');
      add(limit,'b',rec.can_start ? 'What matters most · ' : 'What is missing · ');
      limit.append(why.constraint.text);
      add(box,'p',why.basis_text,'guideBasis');
      for (const note of why.unknown) add(box,'p','Unknown · '+note,'guideBasis');
    }
    facts(box,[['Download',rec.installed ? 'Already installed' : rec.download_gb+' GB'],
      ['Free space required',rec.total_disk_needed_gb+' GB'],['Available storage',fmt(hw.disk_free_gb)+' GiB'],
      ['GPU / system RAM',fmt(plan.vram_allocated_gb)+' / '+fmt(plan.ram_allocated_gb)+' GiB'],
      ['Context',fmt(plan.recommended_context)+' tokens']]);
    const alt = pick.explanation?.alternative;
    if (selected === pick.model.id && alt && options.some(m => m.id === alt.model_id)) {
      const other = add(body,'div',null,'guideAlt');
      add(other,'strong',(alt.direction === 'lighter' ? 'Lighter option · ' : 'Larger option · ') + alt.name);
      add(other,'p',alt.trade_off);
      extra(other,'Inspect '+alt.name,() => {selected = alt.model_id; forget(); return show(3,true);});
    } else if (selected !== pick.model.id) {
      const other = add(body,'div',null,'guideAlt');
      add(other,'p',pick.explanation?.reason || 'Suggested for this PC · '+pick.model.name+'.');
      extra(other,'Back to '+pick.model.name,() => {selected = pick.model.id; forget(); return show(3,true);});
    }
    if (power()) {
      const more = add(body,'details',null,'guidePower');
      add(more,'summary','Recommendation details');
      facts(more,[['Model ID',model.id],['File',model.default_filename || model.local_path || 'Unknown'],
        ['Quantization',model.quantization || 'Unknown'],['Placement',plan.fit_label],
        ['GPU layers',plan.gpu_layers+' of '+plan.total_layers],['Context',fmt(plan.recommended_context)+' tokens'],
        ['Cache precision',String(plan.kv_quant).toUpperCase()],['Memory reserve',fmt(plan.reserve_gb)+' GiB'],
        ['Estimated total',fmt(plan.total_required_gb)+' GiB'],
        ['Engine',(hw.engine_backend || hw.gpu_backend || 'unknown').toUpperCase()],
        ['Catalog status',rec.support_tier ? rec.support_tier+' for this engine type, not on this PC' : 'Unknown'],
        ['Evidence',rec.measurement ? 'Measured preset · '+rec.measurement.preset : 'Hardware estimate only']]);
    }
    if (task !== 'vision' && (!model.sha256 || model.mmproj_filename)) {
      add(body,'p','For Benchmark My PC, choose a verified text model such as Qwen 2.5 Coder 1.5B. You can still tune this selection in Optimize My PC.','guideHint');
    }
    if (rec.installed && rec.can_start) {
      primary('Continue to test',() => show(4));
    } else if (!rec.can_start) {
      status(why ? 'Next · '+why.constraint.text : 'This configuration needs more memory or storage. Choose a smaller model or free resources and check again.');
      primary('Check again',() => show(3));
    } else if (airlockState.airlock_locked) {
      const local = options.filter(m => m.local_path && (!m.mmproj_filename || m.local_mmproj_path));
      status(local.length ? 'Offline Lock is on. Choose an installed model or open a local GGUF. To download, exit setup and turn off Offline Lock.' :
        'Offline Lock is on and no model for this task is installed yet. Open a GGUF file already on this PC, or exit setup and turn off Offline Lock in the top bar to download one.');
      primary('Download unavailable');
    } else {
      add(body,'p','Downloads come from Hugging Face. Vulcaris verifies the files before use.','guideHint');
      const update = async () => {
        if (!current(id)) return;
        const jobs = await localRequest('/api/downloads');
        if (!current(id)) return;
        const job = jobs.jobs.find(j => j.model_id === model.id);
        if (job?.status === 'completed') {
          const files = await localRequest('/api/models');
          if (!current(id)) return;
          const hit = files.models.find(row => row.model.id === model.id)?.model;
          if (hit?.local_path && (!hit.mmproj_filename || hit.local_mmproj_path)) {
            await loadModels();
            if (current(id)) return show(3);
            return;
          }
        }
        const active = ['queued','downloading','verifying'].includes(job?.status);
        const paused = job?.status === 'paused' || job?.status === 'error';
        const percent = job?.percent || 0;
        const phase = {queued:'Queued', downloading:'Downloading', verifying:'Verifying', paused:'Paused'};
        if (active || paused) {
          transfer(job.error || (phase[job.status] || 'Stopped') + ' · ' + model.name + ' · ' + fmt(percent) + '%' +
            (active && job.speed_mb_s ? ' · '+fmt(job.speed_mb_s)+' MiB/s' : ''), percent);
        } else transfer();
        if (active) {
          primary(job.status === 'verifying' ? 'Verifying…' : 'Pause download',job.status === 'verifying' ? null :
            () => localRequest('/api/downloads/pause',{model_id:model.id}));
          timer = setTimeout(() => update().catch(err => {if (current(id)) {fail(err);primary('Refresh',() => show(3));}}),1000);
        } else {
          primary(paused || model.has_partial ? 'Resume download' : 'Download '+rec.download_gb+' GB',async () => {
            await localRequest('/api/downloads/'+(paused ? 'resume' : 'start'),{model_id:model.id});
            if (current(id)) await update();
          });
        }
      };
      await update();
    }
    if (!current(id)) return;
    extra(body,'Open my own GGUF file',() => openGgufDialog());
    if (current(id) && selected !== pick.model.id) menu.focus();
  }
  async function test(id) {
    const st = await localRequest('/api/status');
    if (!current(id)) return;
    const loaded = ready(st);
    const box = panel(model.name,loaded ? 'Running locally on this PC.' :
      runningModel(st) && st.active_model.id !== model.id ? 'Starting this model replaces the currently loaded model. Your chat history is preserved.' :
      'Start the model to check that it loads on this PC.');
    if (st.lifecycle === 'loading') {
      status(placementComparing(st) ? 'Comparing memory settings for the first start. This can take about a minute…' :
        'Loading the model and checking memory placement…');
      timer = setTimeout(() => show(4,true),1200);
      return;
    }
    if (!loaded) {
      forget();
      if (st.lifecycle === 'error') fail(new Error(st.last_error || 'Model startup failed.'));
      const launch = async cpu => {
        if (activeAbort || preparingSources || launchInProgress) throw new Error('Finish the active request first.');
        back.disabled = true;
        status('Starting the local model…');
        try {
          const args = {model_id:model.id,reserve_gb:reserveValue()};
          const state = rec.measurement && !cpu ?
            await localRequest('/api/optimize',{...args,task,action:'apply',recommendation:rec.measurement}) :
            await localRequest('/api/launch',{...args,automatic:true,gpu_offload:!cpu,
              runtime_profile:runtimeProfile,context_length:cpu ? 2048 : rec.plan.recommended_context});
          updateStatusUI(state);
          if (current(id)) show(4);
        } finally {if (current(id)) back.disabled = false;}
      };
      if (st.lifecycle === 'error') extra(body,'Try CPU with 2K context',() => launch(true));
      primary('Start model',() => launch(false));
      return;
    }
    facts(box,[['Placement',st.active_plan.fit_label],['Context',fmt(st.active_plan.recommended_context)+' tokens']]);
    if (tested && testedFor !== runKey(st)) forget();
    if (!tested) {
      const prompt = task === 'coding' ? 'Write one line of Python that prints the sum of 2 and 3.' :
        'In one sentence, explain what it means to run AI locally.';
      add(body,'p','Test prompt · '+prompt);
      primary('Send test prompt',async () => {
        back.disabled = true;
        status('Waiting for the first local reply…');
        const sent = performance.now(), key = runKey(st);
        try {
          const answer = await localRequest('/v1/chat/completions',{model:model.id,stream:false,
            messages:[{role:'user',content:prompt}],max_tokens:96,temperature:0,chat_template_kwargs:{enable_thinking:false}});
          if (!current(id)) return;
          const after = await localRequest('/api/status');
          if (!current(id)) return;
          if (runKey(after) !== key) throw new Error('The running model changed during the test. Send the prompt again.');
          const text = answer.choices?.[0]?.message?.content?.trim();
          if (!text) throw new Error('No text received. Try again or choose another model.');
          tested = text; testedFor = key; replyMs = performance.now() - sent;
          show(4);
        } finally {if (current(id)) back.disabled = false;}
      });
      extra(body,'Skip prompt test',() => show(5));
    } else {
      const reply = add(body,'blockquote');
      // Render code as text only. Model replies never become executable HTML.
      const fence = tested.match(/^\x60{3}([\w.+-]*)\s*\n([\s\S]*?)\n?\x60{3}$/);
      if (fence) {
        add(reply,'small',fence[1] || 'Code');
        add(reply,'code',fence[2]);
      } else reply.textContent = tested;
      status(task === 'vision' ? 'Text reply received. No image was tested. Attach one in chat to try visual questions.' :
        task === 'coding' ? 'Your model answered locally. The code was not run, so it is not yet checked.' :
        'Your model answered locally. The reply was not scored. Review your setup to start chatting.');
      primary('Review setup',() => show(5));
    }
  }
  async function finish(id) {
    const st = await localRequest('/api/status');
    if (!current(id)) return;
    if (!ready(st)) return show(4);
    if (tested && testedFor !== runKey(st)) forget();
    const box = panel(model.name,'Here is what has and has not been confirmed on this PC.');
    facts(box,[['Task',taskNames[task]],['Placement',st.active_plan.fit_label],['Cache',st.active_plan.kv_quant.toUpperCase()]]);
    const proof = add(body,'ul',null,'guideProof');
    proof.setAttribute('aria-label','What was checked');
    const row = (state, title, detail) => {
      const item = add(proof,'li',null,state);
      add(item,'b',title);
      add(item,'span',detail);
    };
    row('yes','Estimated fit',rec?.plan?.fit_label ? 'Yes · '+rec.plan.fit_label+'. Based on file size and detected memory.' :
      'Not estimated · this file was opened directly.');
    row(tested ? 'yes' : 'no','Answered locally',tested ? 'Yes · a reply arrived'+(replyMs ? ' in '+fmt(replyMs/1000)+' s with the model loaded' : '')+'.' :
      'Not tried · the test prompt was skipped. The model started.');
    row('no','Passed these checks',task === 'vision' ? 'Not checked · no image was tested yet.' :
      task === 'coding' ? 'Not checked · a reply that looks like code was not run or scored.' :
      'Not checked · the reply was not scored for correctness.');
    const starter = task === 'coding'
      ? 'Explain a Python list using a shopping list as an analogy. Give one short example.'
      : 'I have rice, eggs and frozen peas. What can I cook in one pan in 15 minutes?';
    let suggest;
    const forAssistant = !!(resume || request);
    if (task !== 'vision' && !forAssistant && !byId('promptInput').value.trim()) {
      const option = add(body,'label',null,'guideHint');
      suggest = add(option,'input');
      suggest.type = 'checkbox';
      add(option,'span',' Open chat with an editable example: “' + starter + '”');
    }
    const save = async destination => {
      const chosen = model;
      const back = resume, wanted = request, before = selectedModelId;
      // Setup for one assistant keeps the everyday default; the assistant selects its own model.
      const keep = !!back && allModels.some(row => row.model.id === before && row.model.local_path);
      await localRequest('/api/settings/finish-setup',{model_id:chosen.id,require_ready:true,keep_default:keep});
      if (!current(id)) return;
      resume = null;
      dialog.close();
      selectedModelId = keep ? before : chosen.id;
      demoModelId = null;
      setRoutingMode('manual');
      renderModelSelectors();
      updateStatusUI(st);
      if (destination === 'assistant') {
        await loadModels();
        if (back) back(chosen); else assistantBuilder.open(wanted);
        return;
      }
      if (destination === 'benchmark') nativeBench.forModel(chosen.id);
      else if (destination === 'optimize') tuning.forModel(chosen,task);
      else if (destination === 'check') openTaskGuide('benchmark',{caseId:'print-shop-v1/release',modelId:chosen.id});
      else {
        switchView('chat');
        if (suggest?.checked) useStarterPrompt(starter);
        byId('promptInput').focus();
      }
    };
    if (forAssistant) {
      add(body,'p',existing ? 'Next, Vulcaris opens your assistant with this model.' :
        returnTo ? `Next, Vulcaris returns to ${returnTo}.` : resume ? 'Next, Vulcaris returns to your assistant so you can create it.' :
        'Next, Vulcaris suggests a setup for your assistant from what you described. You review it before anything is created.','guideHint');
    } else if (task === 'vision') {
      add(body,'p','In chat, use the attachment button to add a screenshot, then ask a question about it.','guideHint');
    } else {
      const eligible = model.sha256 && !model.mmproj_filename && model.capabilities.includes('chat');
      add(body,'p','Next, check it on a real task: four release decisions from five short print-shop files, scored against a known answer. '+
        (eligible ? 'Benchmark My PC measures speed. ' : '')+'Or go straight to chat. You choose when a test starts.','guideHint');
      const actions = add(body,'div',null,'wizard-actions');
      extra(actions,'Save and check a task',() => save('check'));
      if (eligible) extra(actions,'Save and benchmark',() => save('benchmark'));
      extra(actions,'Save and optimize',() => save('optimize'));
    }
    if (resume || request) {
      extra(add(body,'div',null,'wizard-actions'),'Save and open chat',() => save('chat'));
      primary(existing ? 'Save and open your assistant' : returnTo ? `Save and return to ${returnTo}` : resume ? 'Save and return to your assistant' :
        'Save and create my assistant',() => save('assistant'));
    } else primary('Save and open chat',() => save('chat'));
  }
  function open(options = {}) {
    if (dialog.open) return;
    request = options.request || '';
    resume = options.resume || null;
    returnTo = options.returnTo || '';
    existing = !!options.existing;
    reason = options.reason || '';
    task = options.task || 'chat';
    backend = 'auto';
    changeEngine = false;
    selected = draftId = '';
    forget();
    dialog.showModal();
    show(1);
  }
  dialog.addEventListener('close',() => {
    version++;clearTimeout(timer);renderModelSelectors();
    // Leaving setup early returns to the unfinished assistant.
    const back = resume;
    resume = null;
    if (back) setTimeout(back);
  });
  async function imported(file, start) {
    const id = version;
    if (!file.capabilities.includes(task)) task = 'chat';
    selected = file.id;
    forget();
    if (!start) return show(3);
    try {
      await selectAndLaunchModel(file.id,false,true);
      if (!current(id)) return;
      model = file;
      rec = {plan:{recommended_context:file.default_context || 2048}};
      show(4);
    } catch (err) {if (current(id)) fail(err);}
  }
  return {open,imported};
})();
