(()=>{
window.OAP_SMI_CONTROL_SURFACE_V2_PENDING=true;
const cfg=window.OAP_SMI_UI||{};
const OAP_SMI_VOICE_PREF_KEY="oap.smi.voiceReplyEnabled.v1";
const OAP_SMI_INTELLIGENCE_PREF_KEY="oap.smi.defaultIntelligence.v1";
const OAP_SMI_REDUCED_MOTION_PREF_KEY="oap.smi.reducedMotion.v1";
window.OAP_SMI_VOICE_PREF={
  read(fallback=true){
    try{
      const stored=window.localStorage?.getItem(OAP_SMI_VOICE_PREF_KEY);
      if(stored==="true")return true;
      if(stored==="false")return false;
    }catch{}
    return Boolean(fallback);
  },
  write(enabled){
    try{window.localStorage?.setItem(OAP_SMI_VOICE_PREF_KEY,String(Boolean(enabled)));}catch{}
    return Boolean(enabled);
  },
  scope:"device-local-ui-preference",
  storesAudio:false,
  storesTranscript:false
};
window.OAP_SMI_REDUCED_MOTION={
  read(){
    try{return window.localStorage?.getItem(OAP_SMI_REDUCED_MOTION_PREF_KEY)==="true";}catch{return false;}
  },
  write(enabled){
    const value=Boolean(enabled);
    try{window.localStorage?.setItem(OAP_SMI_REDUCED_MOTION_PREF_KEY,String(value));}catch{}
    document.body?.classList.toggle("smi-user-reduced-motion",value);
    window.dispatchEvent(new CustomEvent("oap-smi-reduced-motion-change",{detail:{enabled:value}}));
    return value;
  },
  scope:"device-local-ui-preference"
};
const q=s=>document.querySelector(s),qa=s=>[...document.querySelectorAll(s)];
const smiSettingsButton=q("#smi-settings-button");
const smiSettingsPanel=q("#smi-settings-panel");
const voiceAutoSpeakToggle=q("#voice-auto-speak-toggle");
const defaultIntelligenceLevel=q("#default-intelligence-level");
const runtimeThinkingLevel=q("#thinking-level");
const reducedMotionToggle=q("#reduced-motion-toggle");
const resetDevicePreferences=q("#reset-device-preferences");
const allowedIntelligenceLevels=new Set(["auto","instant","think","deep_dive"]);
function readIntelligencePreference(){
  try{
    const stored=window.localStorage?.getItem(OAP_SMI_INTELLIGENCE_PREF_KEY);
    return allowedIntelligenceLevels.has(stored)?stored:"auto";
  }catch{return "auto";}
}
function writeIntelligencePreference(value){
  const safe=allowedIntelligenceLevels.has(value)?value:"auto";
  try{window.localStorage?.setItem(OAP_SMI_INTELLIGENCE_PREF_KEY,safe);}catch{}
  return safe;
}
function syncSmiSettings(){
  if(voiceAutoSpeakToggle)voiceAutoSpeakToggle.checked=window.OAP_SMI_VOICE_PREF?.read?.(true) ?? true;
  const intelligence=readIntelligencePreference();
  if(defaultIntelligenceLevel)defaultIntelligenceLevel.value=intelligence;
  if(runtimeThinkingLevel&&allowedIntelligenceLevels.has(intelligence))runtimeThinkingLevel.value=intelligence;
  const reduced=window.OAP_SMI_REDUCED_MOTION?.read?.()===true;
  if(reducedMotionToggle)reducedMotionToggle.checked=reduced;
  document.body?.classList.toggle("smi-user-reduced-motion",reduced);
}
if(smiSettingsButton&&smiSettingsPanel){
  smiSettingsButton.addEventListener("click",()=>{
    const open=smiSettingsPanel.hidden;
    smiSettingsPanel.hidden=!open;
    smiSettingsButton.setAttribute("aria-expanded",String(open));
    if(open)syncSmiSettings();
  });
}
if(voiceAutoSpeakToggle){
  syncSmiSettings();
  voiceAutoSpeakToggle.addEventListener("change",()=>{
    const enabled=window.OAP_SMI_VOICE_PREF?.write?.(voiceAutoSpeakToggle.checked) ?? voiceAutoSpeakToggle.checked;
    const speaker=document.getElementById("speaker-button");
    const current=speaker?.getAttribute("aria-pressed")==="true";
    if(speaker&&current!==Boolean(enabled))speaker.click();
    const status=document.getElementById("status");
    if(status)status.textContent=enabled
      ?"Voice reply on · preference saved on this device"
      :"Voice reply off · preference saved on this device";
  });
}
if(defaultIntelligenceLevel){
  defaultIntelligenceLevel.addEventListener("change",()=>{
    const value=writeIntelligencePreference(defaultIntelligenceLevel.value);
    defaultIntelligenceLevel.value=value;
    if(runtimeThinkingLevel)runtimeThinkingLevel.value=value;
    const status=document.getElementById("status");
    if(status)status.textContent="Default Intelligence · "+(value==="deep_dive"?"21":value==="think"?"7":value==="instant"?"3":"Auto")+" · preference saved on this device";
  });
}
if(reducedMotionToggle){
  reducedMotionToggle.addEventListener("change",()=>{
    const enabled=window.OAP_SMI_REDUCED_MOTION?.write?.(reducedMotionToggle.checked) ?? reducedMotionToggle.checked;
    reducedMotionToggle.checked=Boolean(enabled);
    const status=document.getElementById("status");
    if(status)status.textContent=enabled
      ?"Reduced Motion on · SMI visual motion suppressed"
      :"Reduced Motion off · system motion preference applies";
  });
}
if(resetDevicePreferences){
  resetDevicePreferences.addEventListener("click",()=>{
    try{
      window.localStorage?.removeItem(OAP_SMI_VOICE_PREF_KEY);
      window.localStorage?.removeItem(OAP_SMI_INTELLIGENCE_PREF_KEY);
      window.localStorage?.removeItem(OAP_SMI_REDUCED_MOTION_PREF_KEY);
    }catch{}
    document.body?.classList.remove("smi-user-reduced-motion");
    if(defaultIntelligenceLevel)defaultIntelligenceLevel.value="auto";
    if(runtimeThinkingLevel)runtimeThinkingLevel.value="auto";
    if(reducedMotionToggle)reducedMotionToggle.checked=false;
    const speaker=document.getElementById("speaker-button");
    if(speaker&&speaker.getAttribute("aria-pressed")!=="true")speaker.click();
    if(voiceAutoSpeakToggle)voiceAutoSpeakToggle.checked=true;
    window.dispatchEvent(new CustomEvent("oap-smi-reduced-motion-change",{detail:{enabled:false}}));
    const status=document.getElementById("status");
    if(status)status.textContent="SMI device preferences reset · conversations, HRM and receipts unchanged";
  });
}
syncSmiSettings();
const input=q('#message'),messages=q('#messages'),history=q('.history'),historyList=q('#history-list'),head=q('.chat-head'),plus=q('#plus-button'),menu=q('#attach-menu'),thinking=q('#thinking');
if(q('.chat-title'))q('.chat-title').textContent='Personal SMI';if(q('.chat-head .chat-subtitle'))q('.chat-head .chat-subtitle').textContent='Private Founder intelligence · straight answers · guarded actions';if(q('#thinking-title'))q('#thinking-title').textContent='🧠 Thinking Process · safe work stages';document.title='Personal SMI · OAP';
if(input){input.rows=1;input.placeholder='Ask SMI…';const resize=()=>{input.style.height='31px';if(input.value.trim())input.style.height=Math.min(input.scrollHeight,96)+'px';};input.addEventListener('input',resize);resize()}
function inline(parent,text){const re=/(\*\*[^*]+\*\*|`[^`]+`|\[[^\]]+\]\(https?:\/\/[^\s)]+\))/g;let last=0;for(const m of text.matchAll(re)){if(m.index>last)parent.append(document.createTextNode(text.slice(last,m.index)));const t=m[0];if(t.startsWith('**')){const e=document.createElement('strong');e.textContent=t.slice(2,-2);parent.append(e)}else if(t.startsWith('`')){const e=document.createElement('code');e.className='md-inline-code';e.textContent=t.slice(1,-1);parent.append(e)}else{const p=t.match(/^\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)$/);if(p){const a=document.createElement('a');a.className='md-link';a.textContent=p[1];a.href=p[2];a.target='_blank';a.rel='noopener noreferrer';parent.append(a)}}last=m.index+t.length}if(last<text.length)parent.append(document.createTextNode(text.slice(last)))}
function rich(body,text){body.textContent='';const blocks=String(text||'').split(/```/);blocks.forEach((block,index)=>{if(index%2){const first=block.indexOf('\n'),lang=first>=0?block.slice(0,first).trim():'code',code=first>=0?block.slice(first+1):block,wrap=document.createElement('div');wrap.className='code-block';const hd=document.createElement('div');hd.className='code-head';const label=document.createElement('span');label.textContent=lang||'code';const copy=document.createElement('button');copy.type='button';copy.className='copy';copy.textContent='Copy code';copy.onclick=async()=>{try{await navigator.clipboard.writeText(code);copy.textContent='Copied ✓'}catch{copy.textContent='Copy failed'}setTimeout(()=>copy.textContent='Copy code',1400)};hd.append(label,copy);const pre=document.createElement('pre'),c=document.createElement('code');c.textContent=code;pre.append(c);wrap.append(hd,pre);body.append(wrap);return}const lines=block.split('\n');let i=0;while(i<lines.length){const line=lines[i];if(!line.trim()){i++;continue}const h=line.match(/^(#{1,3})\s+(.+)$/);if(h){const e=document.createElement('div');e.className='md-h h'+h[1].length;inline(e,h[2]);body.append(e);i++;continue}if(/^>\s?/.test(line)){const e=document.createElement('div');e.className='md-quote';inline(e,line.replace(/^>\s?/,''));body.append(e);i++;continue}if(/^[-*]\s+/.test(line)){const ul=document.createElement('ul');ul.className='md-list';while(i<lines.length&&/^[-*]\s+/.test(lines[i])){const li=document.createElement('li');inline(li,lines[i].replace(/^[-*]\s+/,''));ul.append(li);i++}body.append(ul);continue}if(/^\d+\.\s+/.test(line)){const ol=document.createElement('ol');ol.className='md-list';while(i<lines.length&&/^\d+\.\s+/.test(lines[i])){const li=document.createElement('li');inline(li,lines[i].replace(/^\d+\.\s+/,''));ol.append(li);i++}body.append(ol);continue}if(i+1<lines.length&&line.includes('|')&&lines[i+1].includes('|')){
 const cells=row=>row.trim().replace(/^[|]/,'').replace(/[|]$/,'').split('|').map(value=>value.trim());
 const headings=cells(line),separators=cells(lines[i+1]);
 if(headings.length>=2&&separators.length===headings.length&&separators.every(value=>/^:?-{3,}:?$/.test(value))){
  const scroll=document.createElement('div');scroll.className='md-table-scroll';
  const table=document.createElement('table');table.className='md-table';
  const thead=document.createElement('thead'),headRow=document.createElement('tr');
  headings.forEach(value=>{const th=document.createElement('th');th.scope='col';inline(th,value);headRow.append(th)});
  thead.append(headRow);table.append(thead);
  const tbody=document.createElement('tbody');i+=2;
  while(i<lines.length&&lines[i].trim()&&lines[i].includes('|')){
   const values=cells(lines[i]),row=document.createElement('tr');
   headings.forEach((_,column)=>{const td=document.createElement('td');inline(td,values[column]||'');row.append(td)});
   tbody.append(row);i++;
  }
  table.append(tbody);scroll.append(table);body.append(scroll);continue;
 }
}const p=document.createElement('div');p.className='md-p';inline(p,line);body.append(p);i++}})}
try{window.renderMessage=rich}catch{}
function enhance(msg){if(msg.dataset.uiEnhanced)return;msg.dataset.uiEnhanced='1';const body=msg.querySelector('.msg-text');if(body&&body.innerText)rich(body,body.innerText);let actions=msg.querySelector('.msg-actions');if(!actions){actions=document.createElement('div');actions.className='msg-actions';msg.append(actions)}if(msg.classList.contains('user')){const b=document.createElement('button');b.type='button';b.className='msg-action-extra';b.textContent='Edit';b.onclick=()=>{input.value=body?.innerText||'';input.focus();input.dispatchEvent(new Event('input',{bubbles:true}))};actions.append(b)}if(msg.classList.contains('assistant')){const retry=document.createElement('button');retry.type='button';retry.className='msg-action-extra';retry.textContent='Retry';retry.onclick=()=>{let p=msg.previousElementSibling;while(p&&!p.classList.contains('user'))p=p.previousElementSibling;if(!p)return;input.value=p.querySelector('.msg-text')?.innerText||'';input.dispatchEvent(new Event('input',{bubbles:true}));q('#chat-form')?.requestSubmit()};const speak=document.createElement('button');speak.type='button';speak.className='msg-action-extra';speak.textContent='🔊';speak.title='Read aloud';speak.onclick=()=>{if(!window.OAP_SMI_READ_ALOUD?.(body?.innerText||''))q('#status').textContent='Read aloud unavailable or stopped · use an explicit new command'};const up=document.createElement('button');up.type='button';up.className='msg-action-extra feedback-btn';up.textContent='👍';up.title='Helpful';const down=document.createElement('button');down.type='button';down.className='msg-action-extra feedback-btn';down.textContent='👎';down.title='Not helpful';const feedback=async(signal,button)=>{const requestId=msg.dataset.requestId,conversationId=msg.dataset.conversationId;if(!requestId||!conversationId){q('#status').textContent='Feedback target is not ready yet';return}up.disabled=down.disabled=true;try{const r=await fetch(cfg.feedbackUrl,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-OAP-CSRF':window.csrfToken||''},body:JSON.stringify({request_id:requestId,conversation_id:conversationId,signal})}),d=await r.json();if(!r.ok)throw new Error(d?.error?.message||'Feedback unavailable');button.classList.add('active');q('#status').textContent='Feedback recorded in the governed audit chain'}catch(e){q('#status').textContent=e.message||'Feedback unavailable';up.disabled=down.disabled=false}};up.onclick=()=>feedback('helpful',up);down.onclick=()=>feedback('not_helpful',down);actions.append(retry,speak,up,down)}}
qa('.msg').forEach(enhance);if(messages)new MutationObserver(ms=>ms.forEach(m=>m.addedNodes.forEach(n=>{if(n.nodeType===1){if(n.classList?.contains('msg'))enhance(n);n.querySelectorAll?.('.msg').forEach(enhance)}}))).observe(messages,{childList:true,subtree:true});
if(history&&!history.querySelector('.history-search')){const s=document.createElement('input');s.className='history-search';s.type='search';s.placeholder='Search conversations';history.querySelector('.history-head')?.insertAdjacentElement('afterend',s);s.oninput=()=>historyList?.querySelectorAll('.history-item').forEach(i=>i.style.display=!s.value||i.innerText.toLowerCase().includes(s.value.toLowerCase())?'':'none')}
if(history&&head){const toggle=document.createElement('button');toggle.type='button';toggle.className='mobile-chats-toggle';toggle.textContent='☰ Saved';const bg=document.createElement('div');bg.className='history-backdrop';document.body.append(bg);const close=()=>{history.classList.remove('mobile-open');bg.classList.remove('mobile-open')};toggle.onclick=()=>{const open=!history.classList.contains('mobile-open');history.classList.toggle('mobile-open',open);bg.classList.toggle('mobile-open',open)};bg.onclick=close;head.insertBefore(toggle,head.firstChild);const actions=document.createElement('div');actions.className='chat-head-actions';const truth=document.createElement('span');truth.className='truth-strip';truth.innerHTML='<span class="truth-dot"></span><span>Checking truth</span>';const n=document.createElement('button');n.type='button';n.className='corner-action';n.textContent='＋ New';n.onclick=()=>q('#new-chat')?.click();const w=document.createElement('a');w.className='corner-action';w.href=cfg.warRoomUrl;w.textContent='⚔ War';actions.append(truth,n,w);head.append(actions);truth.querySelector('.truth-dot').className='truth-dot';truth.lastElementChild.textContent='Chat unproven · send a real message'}
let workbenchCache=null;const addTool=(title,text,state='purple')=>{if(!messages)return;const c=document.createElement('div');c.className='msg tool-result';const h=document.createElement('strong');h.textContent=`${state==='green'?'🟢':state==='red'?'🔴':state==='yellow'?'🟡':'🟣'} ${title}`;const b=document.createElement('span');b.className='tool-meta';b.textContent=text;c.append(h,b);messages.append(c);messages.scrollTop=messages.scrollHeight};const loadWorkbench=async(force=false)=>{if(workbenchCache&&!force)return workbenchCache;const r=await fetch(cfg.workbenchUrl,{cache:'no-store',credentials:'same-origin'}),d=await r.json();if(!r.ok)throw new Error(d?.error?.message||'Tools unavailable');workbenchCache=d;return d};
async function inspect(id,button){button.disabled=true;const state=button.querySelector('.connector-state');if(state)state.textContent='Checking';try{const data=await loadWorkbench(true),item=data.connectors.find(x=>x.id===id);if(!item)throw new Error('Connector not registered');if(item.inspect_available===false)throw new Error(item.readiness_reason||'Inspection unavailable');const r=await fetch(item.inspect_url,{cache:'no-store',credentials:'same-origin'}),p=await r.json();if(!r.ok)throw new Error(p?.error?.message||'Inspection unavailable');const payload=p.data||p.database||p;const proven=p.proven===true;addTool(item.name,JSON.stringify(payload,null,2).slice(0,2200),proven?'green':'yellow');if(state){state.textContent=proven?'Proven':'Limited';state.classList.toggle('ready',proven);state.classList.toggle('attention',!proven)}}catch(e){addTool(id,e.message||'Inspection unavailable','yellow');if(state){state.textContent='Blocked';state.classList.remove('ready');state.classList.add('attention')}}finally{button.disabled=false;menu?.classList.remove('show')}}
function addFields(card,kind){const a=card.querySelector('[data-fields]');a.textContent='';const add=(label,name,ta=false,ph='')=>{const l=document.createElement('label');l.textContent=label;const x=document.createElement(ta?'textarea':'input');x.name=name;x.placeholder=ph;l.append(x);a.append(l)};if(kind==='branch'){add('Branch','branch',false,'oap-mind/feature');add('Base SHA','base_sha',false,'40-character SHA')}else if(kind==='file'){add('Branch','branch',false,'oap-mind/feature');add('Path','path');add('Commit message','message');add('Existing SHA (optional)','sha');add('Complete file content','content',true)}else{add('Head branch','head',false,'oap-mind/feature');add('Title','title');add('Body','body',true);add('Base','base',false,'main');a.querySelector('[name=base]').value='main'}}
function githubAction(){menu?.classList.remove('show');const c=document.createElement('div');c.className='msg action-card';c.innerHTML='<strong>⚫ Governed GitHub Action</strong><span class="tool-meta">Prepare → exact review → Human Authority receipt → Living Kernel. Nothing runs before approval.</span><label>Action<select data-kind><option value="branch">Create branch</option><option value="file">Write file</option><option value="pr">Create pull request</option></select></label><div data-fields></div><div class="action-row"><button class="action-btn primary" data-prepare type="button">Prepare exact plan</button></div><span class="tool-meta" data-state>Not prepared.</span>';messages.append(c);const kind=c.querySelector('[data-kind]');addFields(c,kind.value);kind.onchange=()=>addFields(c,kind.value);c.querySelector('[data-prepare]').onclick=async e=>{const state=c.querySelector('[data-state]'),button=e.currentTarget;button.disabled=true;try{const payload=Object.fromEntries([...c.querySelectorAll('[data-fields] input,[data-fields] textarea')].map(x=>[x.name,x.value]));const endpoint=(kind.value==='branch'?cfg.proposalBranchUrl:kind.value==='file'?cfg.proposalFileUrl:cfg.proposalPrUrl);const r=await fetch(endpoint,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-OAP-CSRF':window.csrfToken||''},body:JSON.stringify(payload)}),d=await r.json();if(!r.ok)throw new Error(d?.error?.message||'Proposal failed');const p=d.proposal;state.textContent=`${p.action_type}\nDigest ${p.action_digest}\nRequest ${p.request_id}`;button.remove();const row=document.createElement('div');row.className='action-row';const yes=document.createElement('button');yes.className='action-btn primary';yes.textContent='Approve';const no=document.createElement('button');no.className='action-btn danger';no.textContent='Reject';row.append(yes,no);c.append(row);const decide=async decision=>{yes.disabled=no.disabled=true;const ar=await fetch(cfg.approvalUrl,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-OAP-CSRF':window.csrfToken||''},body:JSON.stringify({request_id:p.request_id,decision,action_type:p.action_type,action_digest:p.action_digest})}),ad=await ar.json();if(!ar.ok){state.textContent=ad?.error?.message||'Decision failed';yes.disabled=no.disabled=false;return}const receipt=ad.approval;state.textContent=`${receipt.decision} · signed ${receipt.receipt_id}\nExpires ${receipt.expires_at}`;if(receipt.decision==='APPROVED'){const run=document.createElement('button');run.className='action-btn primary';run.textContent='Execute through Living Kernel';row.append(run);run.onclick=async()=>{run.disabled=true;const er=await fetch(cfg.executeUrl,{method:'POST',credentials:'same-origin',headers:{'Content-Type':'application/json','X-OAP-CSRF':window.csrfToken||''},body:JSON.stringify({receipt_id:receipt.receipt_id,plan:p})}),ed=await er.json();if(!er.ok){state.textContent=ed?.error?.message||'Execution blocked';run.disabled=false;return}state.textContent=`${ed.executed?'EXECUTED':'BLOCKED'} · ${ed.state}\n${ed.reason}\nAudit ${ed.audit_event_id||'recorded'}`;run.textContent=ed.executed?'Executed ✓':'Blocked'}}};yes.onclick=()=>decide('APPROVED');no.onclick=()=>decide('REJECTED')}catch(err){state.textContent=err.message||'Proposal failed';button.disabled=false}};messages.scrollTop=messages.scrollHeight}
qa('[data-connector-id]').forEach(button=>{button.onclick=()=>inspect(button.dataset.connectorId,button)});
const safeInspect=async(title,url,button)=>{if(!url)return;button.disabled=true;try{const r=await fetch(url,{cache:'no-store',credentials:'same-origin'}),d=await r.json();if(!r.ok)throw new Error(d?.error?.message||title+' unavailable');const explicitFalse=d?.ready===false||d?.green===false||d?.schema_ready===false||d?.whole_smi_green===false;const explicitTrue=d?.ready===true||d?.green===true||d?.schema_ready===true||d?.whole_smi_green===true;addTool(title,JSON.stringify(d,null,2).slice(0,2200),explicitFalse&&!explicitTrue?'yellow':'green')}catch(e){addTool(title,e.message||'Unavailable','yellow')}finally{button.disabled=false;menu?.classList.remove('show')}};
const studioButton=q('#studio-button');if(studioButton)studioButton.onclick=async()=>{studioButton.disabled=true;try{const r=await fetch(cfg.studioStatusUrl,{cache:'no-store',credentials:'same-origin'}),d=await r.json();if(!r.ok)throw new Error(d?.error?.message||'Studio unavailable');studioMode=!studioMode;studioButton.classList.toggle('active',studioMode);const state=q('#studio-state'),backendConfigured=Boolean(d?.generation_backend_configured),fullLive=Boolean(d?.full_live_certificate);if(state)state.textContent=studioMode?(fullLive?'Live':backendConfigured?'Generate':'Plan'):'Off';if(studioMode){const tools=(d.generation_tools||[]).map(item=>item.name).join(' · ');addTool('OAP Studio Intelligence',[tools||'Studio tools available',backendConfigured?'Generation backend configured':'Generation backend not configured',fullLive?'Full live certificate proven':'Full live certificate pending independent runtime and Founder proof'].join('\n'),fullLive?'green':'yellow');q('#status').textContent=fullLive?'OAP Studio Intelligence live':'OAP Studio Intelligence active · SMI 21 governed generation';if(!input.value.trim()){input.placeholder='Create or analyse with OAP Studio Intelligence…';input.focus()}}else{q('#status').textContent='OAP Studio Intelligence off';input.placeholder='Ask SMI…'}}catch(e){q('#status').textContent=e.message||'Studio unavailable'}finally{studioButton.disabled=false;menu?.classList.remove('show')}};
const mapWorkspace=q('#smi-map-workspace'),mapFrame=q('#smi-map-frame'),mapClose=q('#smi-map-close'),mapFull=q('#smi-map-open-full');
function openMapWorkspace(path='/on-any-place'){
  if(!mapWorkspace||!mapFrame)return;
  mapWorkspace.hidden=false;document.body.classList.add('smi-map-open');
  mapFrame.src=path;if(mapFull)mapFull.href=path;
  qa('[data-map-view]').forEach(b=>b.classList.toggle('active',b.dataset.mapView===path));
  menu?.classList.remove('show');plus?.setAttribute('aria-expanded','false');
  q('#status').textContent='Map Intelligence open · OAP Spatial Core';
}
function closeMapWorkspace(){
  if(!mapWorkspace)return;
  mapWorkspace.hidden=true;document.body.classList.remove('smi-map-open');
  // SOUL boundary: hiding is not STOP. Unload the same-origin map document so
  // any consented geolocation/navigation work inside it cannot continue unseen.
  if(mapFrame){
    mapFrame.src='about:blank';
    mapFrame.removeAttribute('srcdoc');
  }
  q('#status').textContent='Map Intelligence stopped · SMI ready';
}
qa('[data-map-view]').forEach(button=>button.onclick=()=>openMapWorkspace(button.dataset.mapView||'/on-any-place'));
if(mapClose)mapClose.onclick=closeMapWorkspace;
document.addEventListener('keydown',event=>{if(event.key==='Escape'&&mapWorkspace&&!mapWorkspace.hidden)closeMapWorkspace()});
if(!window.OAP_SMI_CONTROL_SURFACE_V2_PENDING)qa('[data-oap-action]').forEach(button=>{button.onclick=()=>{const id=button.dataset.oapAction;if(id==='map-intelligence'){openMapWorkspace('/on-any-place');return}if(id==='war-room'){location.href=cfg.warRoomUrl;return}if(id==='improvement'){location.href=cfg.improvementUrl;return}if(id==='swot'){input.value=input.value.trim()?('Run SWOT Intelligence on this:\n'+input.value.trim()):'Run SWOT Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='SWOT Intelligence ready · Strengths · Weaknesses · Opportunities · Threats · Practical Move';menu?.classList.remove('show');return}if(id==='behaviour'){input.value=input.value.trim()?('Run Behaviour Intelligence on this:\n'+input.value.trim()):'Run Behaviour Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='Behaviour Intelligence ready · 21 dimensions · evidence-backed percentages only';menu?.classList.remove('show');return}if(id==='ux'){input.value=input.value.trim()?('Run UX Intelligence on this:\n'+input.value.trim()):'Run UX Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='UX / UI Intelligence ready · layout · interaction · accessibility';menu?.classList.remove('show');return}if(id==='alignment'){input.value=input.value.trim()?('Run Alignment Intelligence on this:\n'+input.value.trim()):'Run Alignment Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='Alignment Intelligence ready · naming · ownership · routes · boundaries';menu?.classList.remove('show');return}if(id==='infrastructure-intelligence'){input.value=input.value.trim()?('Run Architecture Dependency Performance Resilience Intelligence on this:\n'+input.value.trim()):'Run Architecture Dependency Performance Resilience Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='Infrastructure Intelligence ready · architecture · dependency · performance · resilience';menu?.classList.remove('show');return}if(id==='security'){input.value=input.value.trim()?('Run Security Intelligence on this:\n'+input.value.trim()):'Run Security Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='Security Intelligence ready · auth · permissions · secrets · fail-closed';menu?.classList.remove('show');return}if(id==='evidence'){input.value=input.value.trim()?('Run Evidence Intelligence on this:\n'+input.value.trim()):'Run Evidence Intelligence on: ';input.dispatchEvent(new Event('input',{bubbles:true}));input.focus();q('#status').textContent='Evidence Intelligence ready · proof · freshness · confidence';menu?.classList.remove('show');return}if(id==='github-governed'){githubAction();return}if(id==='function-health'){safeInspect('Function Health',cfg.functionHealthUrl,button);return}if(id==='green-gate'){safeInspect('Green Gate',cfg.greenGateUrl,button);return}if(id==='hrm'){safeInspect('HRM / Jog Memory',cfg.hrmUrl,button);return}if(id==='founder-library'){safeInspect('Founder Library',cfg.founderLibraryUrl,button);return}}});
if(plus&&menu&&!menu.querySelector('[data-oap-connectors]')){const d=document.createElement('div');d.className='attach-divider';d.dataset.oapConnectors='1';menu.append(d);const l=document.createElement('div');l.className='attach-section-label';l.textContent='Connected tools';menu.append(l);[['render','◇','Render'],['github','◇','GitHub'],['neon','◇','Neon']].forEach(([id,icon,name])=>{const b=document.createElement('button');b.type='button';b.className='attach-option connector';b.innerHTML=`<span class="connector-copy"><span>${icon}</span><span>${name}</span></span><span class="connector-state">Inspect</span>`;b.onclick=()=>inspect(id,b);menu.append(b)});const improve=document.createElement('button');improve.type='button';improve.className='attach-option connector';improve.innerHTML='<span class="connector-copy"><span>🟠</span><span>Improvement Loop</span></span><span class="connector-state attention">Review</span>';improve.onclick=()=>{location.href=cfg.improvementUrl};menu.append(improve);const a=document.createElement('button');a.type='button';a.className='attach-option connector';a.innerHTML='<span class="connector-copy"><span>⚙️</span><span>Governed GitHub action</span></span><span class="connector-state attention">Approval</span>';a.onclick=githubAction;menu.append(a);const note=document.createElement('div');note.className='attach-note';note.textContent='Credentials never appear here. Consequential actions require Human Authority and a signed receipt.';menu.append(note)}
const nativeFetch=window.fetch.bind(window);window.fetch=async function(req,init){const response=await nativeFetch(req,init);try{const url=typeof req==='string'?req:req?.url||'';if(url===cfg.streamUrl){response.clone().text().then(text=>{for(const block of text.split(/\n\n+/)){if(!block.includes('event: complete'))continue;const line=block.split('\n').find(x=>x.startsWith('data: '));if(line){try{window.dispatchEvent(new CustomEvent('oap-smi-complete',{detail:JSON.parse(line.slice(6)).result}))}catch{}}}})}}catch{}return response};
window.OAP_SMI_MASTER={version:'1.3',masterTools:true,savedWork:true,founderLibrary:true,search:true,studio21:true,mapIntelligenceWorkspace:true,governedActions:true};
window.OAP_SMI_STUDIO_WORKSPACES=['build','data','code','fast','motion','music','omni','research'];
window.addEventListener('oap-smi-complete',e=>{const r=e.detail||{};const assistant=[...document.querySelectorAll('.msg.assistant')].reverse().find(x=>!x.dataset.requestId);if(assistant&&r.request_id&&r.conversation_id){assistant.dataset.requestId=r.request_id;assistant.dataset.conversationId=r.conversation_id;}const c=document.createElement('div');c.className='msg receipt-card';c.innerHTML='<strong>🧾 JOOG / HRM receipt</strong><span class="receipt-meta">Shown only after the governed response completed and returned its recorded result.</span>';const g=document.createElement('div');g.className='receipt-grid';[['Request',r.request_id],['Guardian',r.guardian],['Provider',`${r.provider||'—'} · ${r.model||'—'}`],['Output',r.output_state],['Memory',r.adaptive?.active?`${r.adaptive.hrm_lessons||0} HRM lessons used`:'—'],['Judgement',r.judgement?`${r.judgement.completed_sections}/${r.judgement.total_sections}`:'—'],['Authority',r.human_authority_final?'Human final':'attention'],['Execute',r.can_execute===false?'Locked':'attention']].forEach(([k,v])=>{const p=document.createElement('div');p.className='receipt-pill';const b=document.createElement('b');b.textContent=k;const s=document.createElement('span');s.textContent=String(v||'—');p.append(b,s);g.append(p)});c.append(g);messages.append(c);messages.scrollTop=messages.scrollHeight});
const composer=q('#chat-form');if(composer){['dragenter','dragover'].forEach(n=>composer.addEventListener(n,e=>{e.preventDefault();composer.classList.add('drop-active')}));['dragleave','drop'].forEach(n=>composer.addEventListener(n,e=>{e.preventDefault();composer.classList.remove('drop-active')}));composer.addEventListener('drop',e=>{const f=e.dataTransfer?.files?.[0];if(!f)return;const target=f.type.startsWith('image/')?q('#image-input'):q('#media-input');if(!target)return;const dt=new DataTransfer();dt.items.add(f);target.files=dt.files;target.dispatchEvent(new Event('change',{bubbles:true}))})}
})();

;(()=>{
const cfg=window.OAP_SMI_UI||{};
const q=s=>document.querySelector(s);
const head=q('.chat-head');
const messages=q('#messages');
if(!head||!messages||!cfg.warRoomActionsUrl)return;

const truth=q('.truth-strip');
const ops=document.createElement('div');
ops.className='smi-chat-ops';
ops.innerHTML=
  '<div class="smi-chat-op" data-op="chat"><span class="smi-dot purple"></span><strong>Chat</strong><small>UNPROVEN</small></div>'+
  '<div class="smi-chat-op" data-op="infrastructure"><span class="smi-dot purple"></span><strong>Infrastructure</strong><small>CHECKING</small></div>'+
  '<div class="smi-chat-op" data-op="intelligence"><span class="smi-dot purple"></span><strong>Intelligence</strong><small>CHECKING</small></div>'+
  '<div class="smi-chat-op" data-op="war-room"><span class="smi-dot purple"></span><strong>War Room</strong><small>CHECKING</small></div>'+
  '<div class="smi-chat-op" data-op="green-gate"><span class="smi-dot purple"></span><strong>Green Gate</strong><small>CHECKING</small></div>';
(q('#thinking')||head).insertAdjacentElement('afterend',ops);

const actionHost=q('.chat-head-actions');
const auto=document.createElement('button');
auto.type='button';
auto.className='corner-action smi-auto-fix';
auto.textContent='🟣 AUTO FIX';
auto.title='Run bounded SMI recovery checks. Consequential changes still require Founder approval.';
actionHost?.insertBefore(auto,actionHost.firstChild);

function setOp(id,state,label){
  const el=ops.querySelector('[data-op="'+id+'"]');
  if(!el)return;
  const dot=el.querySelector('.smi-dot'),small=el.querySelector('small');
  dot.className='smi-dot '+(state==='green'?'green':state==='red'?'red':state==='yellow'?'': 'purple');
  small.textContent=label;
}
function appendResult(title,lines,state='purple'){
  const c=document.createElement('div');
  c.className='msg tool-result smi-auto-fix-result';
  const h=document.createElement('strong');
  h.textContent=(state==='green'?'🟢 ':state==='red'?'🔴 ':state==='yellow'?'🟡 ':'🟣 ')+title;
  const b=document.createElement('span');
  b.className='tool-meta';
  b.textContent=lines.join('\n');
  c.append(h,b);
  messages.append(c);
  messages.scrollTop=messages.scrollHeight;
}
async function getJson(url){
  const r=await fetch(url,{cache:'no-store',credentials:'same-origin'});
  let d={};try{d=await r.json()}catch{}
  if(!r.ok)throw new Error(d?.error?.message||('HTTP '+r.status));
  return d;
}
async function refreshOps(){
  const tasks=[
    getJson(cfg.workbenchUrl).then(d=>{
      const connectors=Array.isArray(d?.connectors)?d.connectors:[];
      const proven=connectors.filter(x=>x?.proven===true||x?.ready===true||x?.state==='ready').length;
      setOp('infrastructure',connectors.length&&proven===connectors.length?'green':'purple',connectors.length?(proven+'/'+connectors.length+' PROVEN'):'CHECKED');
    }).catch(()=>setOp('infrastructure','yellow','ATTENTION')),
    getJson(cfg.signalsUrl).then(d=>{
      const ready=Boolean(d?.ready&&d?.signals_valid&&Number(d?.signal_count)===21);
      setOp('intelligence',ready?'green':'yellow',ready?'21/21 PROVEN':'PROOF REQUIRED');
    }).catch(()=>setOp('intelligence','yellow','ATTENTION')),
    getJson(cfg.warRoomStatusUrl).then(()=>setOp('war-room','purple','STATUS CHECKED')).catch(()=>setOp('war-room','yellow','ATTENTION')),
    getJson(cfg.functionHealthUrl).then(d=>{
      const gate=d?.green_gate||{};
      const green=Boolean(d?.whole_smi_green===true&&gate?.green===true);
      setOp('green-gate',green?'green':'yellow',green?'PROVEN':'NOT GREEN');
    }).catch(()=>setOp('green-gate','yellow','ATTENTION'))
  ];
  await Promise.allSettled(tasks);
}
window.addEventListener('oap-smi-complete',event=>{
  const d=event?.detail||{};
  const durable=Boolean(
    d?.behaviour_receipt?.durable===true||
    d?.behaviour_score_receipt?.durable===true||
    d?.behaviour_learning_receipt?.durable===true||
    d?.behaviour_step4_receipt?.durable===true
  );
  const proven=Boolean(d?.response&&d?.conversation_id&&durable);
  setOp('chat',proven?'green':'yellow',proven?'PROVEN THIS SESSION':'RECEIPT UNPROVEN');
  if(truth){
    truth.querySelector('.truth-dot').className='truth-dot'+(proven?' green':'');
    truth.lastElementChild.textContent=proven?'Chat proven · response + durable receipt':'Chat response received · durable receipt unproven';
  }
  refreshOps();
});

auto.addEventListener('click',async()=>{
  if(auto.disabled)return;
  auto.disabled=true;
  auto.textContent='🟣 AUTO FIX RUNNING';
  const ids=['alignment-check','aegis-check','function-health','green-gate','hrm-receipt'];
  const results=[];
  for(const id of ids){
    try{
      const r=await fetch(cfg.warRoomActionsUrl+'/'+encodeURIComponent(id),{
        method:'POST',
        credentials:'same-origin',
        headers:{'Content-Type':'application/json','X-OAP-CSRF':window.csrfToken||cfg.csrfToken||''},
        body:'{}'
      });
      let d={};try{d=await r.json()}catch{}
      results.push({id,ok:r.ok,signal:d?.signal||d?.result?.signal||'',state:d?.state||d?.result?.state||'',message:d?.message||d?.result?.message||d?.error?.message||('HTTP '+r.status)});
    }catch(e){results.push({id,ok:false,message:e?.message||'unavailable'});}
  }
  let health={},gate={};
  try{health=await getJson(cfg.functionHealthUrl);}catch{}
  try{gate=await getJson(cfg.greenGateUrl);}catch{}
  const missing=Array.isArray(gate?.missing)?gate.missing:(Array.isArray(health?.green_gate?.missing)?health.green_gate.missing:[]);
  const allSafe=results.every(x=>x.ok);
  const fullGreen=Boolean(health?.whole_smi_green===true&&gate?.green===true);
  const lines=[
    'Safe checks: '+results.filter(x=>x.ok).length+'/'+results.length,
    'Runtime-ready: '+String(health?.runtime_ready_count??'?')+'/'+String(health?.expected_count??'?'),
    'Green Gate: '+(gate?.green===true?'PASS':'NOT PASSED'),
    missing.length?'Missing: '+missing.join(', '):'Missing: not exposed by current safe status',
    fullGreen?'No repair required.':'AUTO FIX stopped at the truth boundary. Code/deploy repair requires governed proposal + Founder approval.',
    'Consequential execution: NOT PERFORMED'
  ];
  appendResult('SMI AUTO FIX',lines,fullGreen?'green':allSafe?'purple':'yellow');
  await refreshOps();
  auto.disabled=false;
  auto.textContent='🟣 AUTO FIX';
});
setOp('chat','purple','UNPROVEN');
refreshOps();
})();

;(()=> {
  "use strict";
  const cfg=window.OAP_SMI_UI||{};
  const q=(selector,root=document)=>root.querySelector(selector);
  const qa=(selector,root=document)=>[...root.querySelectorAll(selector)];

  function bootControlSurfaceV2(){
    const menu=q("#attach-menu");
    const plus=q("#plus-button");
    const input=q("#message");
    const messages=q("#messages");
    const status=q("#status");
    if(!menu||!plus||!input||!messages)return;

    const setStatus=(text)=>{if(status)status.textContent=String(text||"");};
    const addCard=(title,text,state="purple")=>{
      const card=document.createElement("div");
      card.className="msg tool-result smi-v2-result";
      const heading=document.createElement("strong");
      heading.textContent=(state==="green"?"🟢":state==="red"?"🔴":state==="yellow"?"🟡":"🟣")+" "+title;
      const body=document.createElement("span");
      body.className="tool-meta";
      body.textContent=String(text||"");
      card.append(heading,body);
      messages.append(card);
      messages.scrollTop=messages.scrollHeight;
      return card;
    };
    const receiptId=(value)=>{
      const receipt=value&&value.chronicle_receipt;
      return receipt&&typeof receipt==="object"
        ? String(receipt.receipt_id||receipt.id||"")
        : "";
    };
    const endpoint=(template,id)=>String(template||"").replace("__VIDEO_ID__",encodeURIComponent(String(id||"")));
    const interactionRuntimeId=(()=>{
      const key="oap_smi_interaction_runtime_id";
      try{
        const existing=sessionStorage.getItem(key);
        if(existing)return existing;
        const created=(crypto.randomUUID?.()||("runtime-"+Date.now()+"-"+Math.random().toString(16).slice(2)));
        sessionStorage.setItem(key,created);
        return created;
      }catch{
        return crypto.randomUUID?.()||("runtime-"+Date.now()+"-"+Math.random().toString(16).slice(2));
      }
    })();

    async function recordInteractionProof(surfaceId,interactionId,statusCode=200){
      if(!cfg.interactionProofUrl)return null;
      const id=String(interactionId||crypto.randomUUID?.()||("interaction-"+Date.now()+"-"+Math.random().toString(16).slice(2)));
      try{
        const response=await fetch(cfg.interactionProofUrl,{
          method:"POST",
          credentials:"same-origin",
          headers:{
            "Content-Type":"application/json",
            "X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""
          },
          body:JSON.stringify({
            surface_id:String(surfaceId||""),
            runtime_instance_id:interactionRuntimeId,
            interaction_id:id,
            status_code:Number(statusCode||0),
            runtime_acknowledged:true,
            interaction_completed:true
          })
        });
        const payload=await response.json().catch(()=>({}));
        if(!response.ok||payload.proven!==true)return null;
        const receipt=payload.chronicle_receipt||null;
        if(receipt?.receipt_id){
          try{sessionStorage.setItem("oap_smi_interaction_proof:"+surfaceId,String(receipt.receipt_id));}catch{}
        }
        if(receipt?.receipt_id)await syncFunctionHealth();
        return receipt;
      }catch{return null;}
    }
    window.OAP_SMI_RECORD_INTERACTION_PROOF=recordInteractionProof;

    async function recordButtonProof(actionId,target,statusCode){
      if(!cfg.buttonProofUrl)return null;
      try{
        const response=await fetch(cfg.buttonProofUrl,{
          method:"POST",
          credentials:"same-origin",
          headers:{
            "Content-Type":"application/json",
            "X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""
          },
          body:JSON.stringify({
            action_id:actionId,
            target,
            status_code:Number(statusCode||0)
          })
        });
        const payload=await response.json().catch(()=>({}));
        if(!response.ok||payload.proven!==true)return null;
        const receipt=payload.chronicle_receipt||null;
        if(receipt?.receipt_id){
          try{sessionStorage.setItem("oap_smi_button_proof:"+actionId,String(receipt.receipt_id));}catch{}
        }
        return receipt;
      }catch{return null;}
    }

    async function fetchAck(actionId,target,{json=true}={}){
      let response;
      try{
        response=await fetch(target,{
          method:"HEAD",
          credentials:"same-origin",
          cache:"no-store",
          redirect:"follow"
        });
        if(response.status===405||response.status===501){
          response=await fetch(target,{credentials:"same-origin",cache:"no-store"});
        }
      }catch(error){
        throw new Error("Runtime route unavailable");
      }
      if(!response.ok)throw new Error("Runtime route returned "+response.status);
      const proof=await recordButtonProof(actionId,target,response.status);
      if(!json)return {response,proof,payload:null};
      let payload=null;
      try{
        const full=await fetch(target,{credentials:"same-origin",cache:"no-store"});
        if(!full.ok)throw new Error("Runtime route returned "+full.status);
        payload=await full.json();
      }catch{
        payload=null;
      }
      return {response,proof,payload};
    }

    function openMap(path="/on-any-place"){
      const workspace=q("#smi-map-workspace");
      const frame=q("#smi-map-frame");
      const full=q("#smi-map-open-full");
      if(!workspace||!frame)return;
      workspace.hidden=false;
      document.body.classList.add("smi-map-open");
      frame.src=path;
      if(full)full.href=path;
      qa("[data-map-view]").forEach(button=>button.classList.toggle("active",button.dataset.mapView===path));
      menu.classList.remove("show");
      plus.setAttribute("aria-expanded","false");
      setStatus("Map Intelligence open · OAP Spatial Core");
    }

    function makeOption({id,label,icon,state="Open",studioTool=""}){
      let button=q('[data-oap-action="'+id+'"]',menu);
      if(button)return button;
      button=document.createElement("button");
      button.type="button";
      button.className="attach-option connector smi-v2-option";
      if(studioTool){
        button.dataset.studioTool=studioTool;
      }else{
        button.dataset.oapAction=id;
      }
      button.innerHTML='<span class="connector-copy"><span>'+icon+'</span><span>'+label+'</span></span><span class="connector-state">'+state+'</span>';
      return button;
    }

    if(!q(".smi-tool-search",menu)){
      const search=document.createElement("input");
      search.type="search";
      search.className="smi-tool-search";
      search.placeholder="Search SMI tools…";
      search.setAttribute("aria-label","Search SMI tools");
      search.addEventListener("input",()=>{
        const term=search.value.trim().toLowerCase();
        qa(".attach-option",menu).forEach(button=>{
          if(button.id==="image-button"||button.id==="file-button")return;
          button.hidden=Boolean(term&&!button.innerText.toLowerCase().includes(term));
        });
      });
      menu.prepend(search);
    }

    const note=q(".attach-note",menu);
    const intelligenceLabel=document.createElement("div");
    intelligenceLabel.className="attach-section-label smi-v2-label";
    intelligenceLabel.textContent="SMI Intelligence";
    const intelligenceButtons=[
      {id:"signals-21",label:"21 Signals",icon:"📡",state:"Check"},
      {id:"guardian",label:"Guardian",icon:"🛡️",state:"Check"},
      {id:"routes",label:"Routes",icon:"🧭",state:"Check"},
      {id:"brain",label:"SMI Brain",icon:"🧬"},
      {id:"agents",label:"Agents",icon:"🧩"},
      {id:"infrastructure",label:"Infrastructure",icon:"🏗️"},
      {id:"judgement",label:"Judgement",icon:"⚖️"}
    ].map(makeOption);
    if(note&&!q(".smi-v2-label",menu)){
      note.before(intelligenceLabel,...intelligenceButtons);
    }

    const studioButton=q("#studio-button",menu);
    if(studioButton&&!q('[data-studio-workspace="build"]',menu)){
      const workspaceLabel=document.createElement("div");
      workspaceLabel.className="attach-section-label smi-studio-workspaces-label";
      workspaceLabel.textContent="Studio Workspaces";
      const workspaceDefs=[
        ["build","🏗️","Build","deep_dive",true],
        ["data","🗄️","Data","think",false],
        ["code","⌘","Code","deep_dive",true],
        ["fast","⚡","Fast","instant",false],
        ["motion","🎞️","Motion","think",false],
        ["music","🎵","Music","think",false],
        ["omni","◎","Omni","auto",false],
        ["research","🔎","Research","deep_dive",false]
      ];
      const workspaceButtons=workspaceDefs.map(([id,icon,label,depth,useCode])=>{
        const b=document.createElement("button");
        b.type="button";
        b.className="attach-option connector smi-studio-workspace";
        b.dataset.studioWorkspace=id;
        b.innerHTML='<span class="connector-copy"><span>'+icon+'</span><span>'+label+'</span></span><span class="connector-state">Open</span>';
        b.onclick=async()=>{
          window.OAP_SMI_STUDIO_WORKSPACE=id;
          studioMode=true;
          studioButton.classList.add("active");
          const state=q("#studio-state"),chip=q(".connector-state",b);
          if(state)state.textContent=label;
          if(chip)chip.textContent="Checking";
          if(thinkingLevel&&depth){thinkingLevel.value=depth;thinkingLevel.dispatchEvent(new Event("change",{bubbles:true}));}
          if(typeof codeMode!=="undefined"){
            codeMode=Boolean(useCode);
            q("#code-button")?.classList.toggle("active",codeMode);
            q("#code-button")?.setAttribute("aria-pressed",String(codeMode));
          }
          qa("[data-studio-workspace]",menu).forEach(x=>x.classList.toggle("active",x===b));
          q("#status").textContent="OAP Studio · "+label+" workspace checking…";
          if(!input.value.trim())input.placeholder=label==="Music"?"Create or develop original music, release and audio ideas…":label==="Motion"?"Create motion, scenes or video from text and images…":label==="Build"?"Build an app, site, dashboard or product surface…":label==="Data"?"Inspect, model or explain OAP Data…":"Ask SMI in "+label+" workspace…";
          try{
            const target=String(cfg.studioWorkspaceUrl||"").replace("__WORKSPACE_ID__",encodeURIComponent(id));
            if(!target)throw new Error("Workspace preflight unavailable");
            const response=await fetch(target,{credentials:"same-origin",cache:"no-store"});
            const payload=await response.json().catch(()=>({}));
            if(!response.ok)throw new Error(payload?.error?.message||"Workspace preflight failed");
            const proof=await recordButtonProof("studio-workspace-"+id,target,response.status);
            const signal=payload.signal==="green"?"green":payload.signal==="red"?"red":"yellow";
            addCard("OAP Studio · "+label,[payload.message||"Workspace ready",payload.action?"Action: "+payload.action:"",proof?.receipt_id?"Button Proof "+proof.receipt_id:"Button Proof pending"].filter(Boolean).join("\n"),signal);
            if(chip){chip.textContent=proof?.receipt_id?"Proven":payload.state==="ready"?"Ready":"Locked";chip.classList.toggle("ready",Boolean(proof?.receipt_id));chip.classList.toggle("attention",payload.signal!=="green");}
            q("#status").textContent="OAP Studio · "+label+" · "+String(payload.state||"ready");
          }catch(error){
            if(chip){chip.textContent="Blocked";chip.classList.add("attention");}
            addCard("OAP Studio · "+label,error.message||"Workspace unavailable","red");
            q("#status").textContent="OAP Studio · "+label+" blocked";
          }finally{
            input.focus();menu?.classList.remove("show");plus?.setAttribute("aria-expanded","false");
          }
        };
        return b;
      });

      const buildPreview=document.createElement("button");
      buildPreview.type="button";
      buildPreview.className="attach-option connector smi-build-preview";
      buildPreview.dataset.proofAction="studio-build-preview";
      buildPreview.innerHTML='<span class="connector-copy"><span>🖥️</span><span>Build Preview</span></span><span class="connector-state">Open</span>';
      buildPreview.onclick=()=>{
        studioMode=true;window.OAP_SMI_STUDIO_WORKSPACE="build";studioButton.classList.add("active");
        menu?.classList.remove("show");plus?.setAttribute("aria-expanded","false");
        const card=document.createElement("div");card.className="msg action-card smi-build-preview-card";
        const starter=input.value.trim().startsWith("<")?input.value.trim():"<main><h1>OAP Build Preview</h1><p>Edit this candidate, then create an isolated preview.</p><button id=\"demo\">Test button</button></main>";
        card.innerHTML='<strong>🏗️ OAP Studio · Build Preview</strong><span class="tool-meta">Candidate files only · browser isolated · no network · no production deploy.</span><label>index.html<textarea data-build-html></textarea></label><label>styles.css<textarea data-build-css>body{font-family:system-ui;margin:0;padding:24px;background:#07120c;color:#ecfff2}button{padding:10px 14px;border-radius:10px}</textarea></label><label>app.js<textarea data-build-js>document.querySelector("#demo")?.addEventListener("click",()=>alert("Preview function works"));</textarea></label><div class="action-row"><button type="button" class="action-btn primary" data-build-create>Create isolated preview</button></div><span class="tool-meta" data-build-state>Not created.</span>';
        card.querySelector("[data-build-html]").value=starter;
        messages.append(card);messages.scrollTop=messages.scrollHeight;
        let current=null;
        const headers=()=>({"Content-Type":"application/json","X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""});
        const files=()=>({
          "index.html":card.querySelector("[data-build-html]").value,
          "styles.css":card.querySelector("[data-build-css]").value,
          "app.js":card.querySelector("[data-build-js]").value
        });
        const showPreview=(result)=>{
          current=result;
          let frame=card.querySelector("iframe[data-build-frame]");
          if(!frame){
            frame=document.createElement("iframe");
            frame.dataset.buildFrame="1";
            frame.className="smi-build-preview-frame";
            frame.sandbox="allow-scripts";
            frame.referrerPolicy="no-referrer";
            frame.title="OAP Studio isolated build preview";
            frame.style.cssText="width:100%;min-height:360px;border:1px solid var(--line);border-radius:12px;background:white;margin-top:10px";
            card.append(frame);
            const row=document.createElement("div");row.className="action-row";
            const inspect=document.createElement("button");inspect.type="button";inspect.className="action-btn";inspect.textContent="Inspect";
            const revise=document.createElement("button");revise.type="button";revise.className="action-btn primary";revise.textContent="Revise & Retest";
            row.append(inspect,revise);card.append(row);
            inspect.onclick=async()=>{
              const url=String(cfg.studioBuildPreviewInspectUrl||"").replace("__PREVIEW_ID__",encodeURIComponent(current.preview_id));
              const response=await fetch(url,{credentials:"same-origin",cache:"no-store"});
              const data=await response.json().catch(()=>({}));
              if(!response.ok){card.querySelector("[data-build-state]").textContent=data?.error?.message||"Inspect blocked";return;}
              addCard("Build Preview · Inspect",[
                "Version "+data.version,
                "Title: "+(data.title||"(none)"),
                "Buttons "+data.counts.buttons+" · Inputs "+data.counts.inputs+" · Links "+data.counts.links+" · Sections "+data.counts.sections,
                "Digest "+data.digest,
                "Network blocked · server execution blocked · deploy blocked"
              ].join("\n"),"green");
            };
            revise.onclick=async()=>{
              revise.disabled=true;
              try{
                const url=String(cfg.studioBuildPreviewReviseUrl||"").replace("__PREVIEW_ID__",encodeURIComponent(current.preview_id));
                const response=await fetch(url,{method:"POST",credentials:"same-origin",headers:headers(),body:JSON.stringify({
                  files:files(),prompt:input.value.trim(),expected_last_hash:current.digest,stopped:Boolean(window.OAP_SMI_STOPPED)
                })});
                const data=await response.json().catch(()=>({}));
                if(!response.ok)throw new Error(data?.error?.message||"Revision blocked");
                showPreview(data);
                card.querySelector("[data-build-state]").textContent="Version "+data.version+" · revised, read-back verified · retest ready";
              }catch(error){card.querySelector("[data-build-state]").textContent=error.message||"Revision blocked";}
              finally{revise.disabled=false;}
            };
          }
          const contentUrl=String(cfg.studioBuildPreviewContentUrl||"").replace("__PREVIEW_ID__",encodeURIComponent(result.preview_id));
          frame.src=contentUrl+"?v="+encodeURIComponent(result.version);
        };
        card.querySelector("[data-build-create]").onclick=async event=>{
          const button=event.currentTarget,state=card.querySelector("[data-build-state]");button.disabled=true;state.textContent="Creating…";
          try{
            const response=await fetch(cfg.studioBuildPreviewCreateUrl,{method:"POST",credentials:"same-origin",headers:headers(),body:JSON.stringify({
              files:files(),prompt:input.value.trim(),stopped:Boolean(window.OAP_SMI_STOPPED)
            })});
            const data=await response.json().catch(()=>({}));
            if(!response.ok)throw new Error(data?.error?.message||"Build preview blocked");
            const proof=await recordButtonProof("studio-build-preview","/mission/studio/build-preview",response.status);
            showPreview(data);
            state.textContent="Version "+data.version+" · read-back "+(data.read_back_verified?"verified":"pending")+" · "+(proof?.receipt_id?"Button Proof "+proof.receipt_id:"proof pending");
            button.textContent="Created ✓";
          }catch(error){state.textContent=error.message||"Build preview blocked";button.disabled=false;}
        };
        q("#status").textContent="Build Preview ready · isolated candidate runtime";
      };

      const threat=document.createElement("button");
      threat.type="button";
      threat.className="attach-option connector smi-studio-threat";
      threat.dataset.studioThreat="1";
      threat.innerHTML='<span class="connector-copy"><span>🛡️</span><span>Studio Threat Posture</span></span><span class="connector-state">Check</span>';
      threat.onclick=async()=>{
        const chip=q(".connector-state",threat);if(chip)chip.textContent="Checking";
        try{
          const response=await fetch(cfg.studioThreatPostureUrl,{credentials:"same-origin",cache:"no-store"});
          const payload=await response.json().catch(()=>({}));
          if(!response.ok)throw new Error(payload?.error?.message||"Threat posture unavailable");
          addCard("Studio Threat Posture",JSON.stringify(payload,null,2).slice(0,2600),"green");
          if(chip)chip.textContent="Ready";
        }catch(error){addCard("Studio Threat Posture",error.message||"Unavailable","red");if(chip)chip.textContent="Blocked";}
        menu?.classList.remove("show");
      };
      const orchestrate=document.createElement("button");
      orchestrate.type="button";
      orchestrate.className="attach-option connector smi-studio-orchestrate";
      orchestrate.dataset.proofAction="studio-orchestrate";
      orchestrate.innerHTML='<span class="connector-copy"><span>🧩</span><span>Orchestrate</span></span><span class="connector-state">Plan</span>';
      orchestrate.onclick=async()=>{
        const prompt=input.value.trim();
        if(!prompt){setStatus("Add a mission brief first.");input.focus();return;}
        const chip=q(".connector-state",orchestrate);orchestrate.disabled=true;if(chip)chip.textContent="Planning";
        try{
          const headers={"Content-Type":"application/json","X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""};
          const planned=await fetch(cfg.studioOrchestratePlanUrl,{
            method:"POST",credentials:"same-origin",headers,
            body:JSON.stringify({prompt})
          });
          const mission=await planned.json().catch(()=>({}));
          if(!planned.ok)throw new Error(mission?.error?.message||"Orchestration plan unavailable");
          const saved=await fetch(cfg.studioOrchestrateCheckpointUrl,{
            method:"POST",credentials:"same-origin",headers,
            body:JSON.stringify({mission,expected_last_hash:"",stopped:Boolean(window.OAP_SMI_STOPPED)})
          });
          const checkpoint=await saved.json().catch(()=>({}));
          if(!saved.ok)throw new Error(checkpoint?.error?.message||"Orchestration checkpoint unavailable");
          const proof=await recordButtonProof("studio-orchestrate","/mission/studio/orchestrate/plan",planned.status);
          window.OAP_SMI_ORCHESTRATION={mission,checkpoint};
          const steps=(mission.steps||[]).map(step=>step.step+". "+step.name+(step.depends_on?.length?" ← "+step.depends_on.join(", "):"")).join("\n");
          addCard("OAP Studio · Orchestrator",[
            "Mission "+mission.mission_id,
            steps||"No workspace steps",
            "Checkpoint v"+checkpoint.version+" · resumable",
            checkpoint.read_back_verified?"Read-back verified":"Read-back pending",
            proof?.receipt_id?"Button Proof "+proof.receipt_id:"Button Proof pending",
            "Execution remains locked · Human Authority final"
          ].join("\n"),checkpoint.read_back_verified?"green":"yellow");
          if(chip){chip.textContent=checkpoint.read_back_verified?"Proven":"Saved";chip.classList.toggle("ready",Boolean(checkpoint.read_back_verified));}
          setStatus("Studio orchestration planned and checkpointed · no execution granted");
        }catch(error){
          addCard("OAP Studio · Orchestrator",error.message||"Orchestration unavailable","red");
          if(chip){chip.textContent="Blocked";chip.classList.add("attention");}
          setStatus(error.message||"Orchestration unavailable");
        }finally{
          orchestrate.disabled=false;menu?.classList.remove("show");plus?.setAttribute("aria-expanded","false");
        }
      };
      studioButton.after(workspaceLabel,...workspaceButtons,buildPreview,orchestrate,threat);
    }
    if(studioButton&&!q('[data-studio-tool="imagine"]',menu)){
      const studioLabel=document.createElement("div");
      studioLabel.className="attach-section-label smi-studio-tools-label";
      studioLabel.textContent="Create with Studio";
      const imagine=makeOption({id:"studio-imagine",studioTool:"imagine",label:"Imagine · Text → Image",icon:"✨",state:"Run"});
      imagine.dataset.proofAction="studio-imagine";
      const alive=makeOption({id:"studio-bring-alive",studioTool:"bring_alive",label:"Bring Alive · Image → Video",icon:"🎞️",state:"Run"});
      alive.dataset.proofAction="studio-bring-alive";
      const scene=makeOption({id:"studio-scene-builder",studioTool:"scene_builder",label:"Scene Builder · Text → Video",icon:"🎬",state:"Run"});
      scene.dataset.proofAction="studio-scene-builder";
      studioButton.after(studioLabel,imagine,alive,scene);
    }

    function ensureInteractionProofBadge(){
      let badge=document.getElementById("smi-interaction-proof-count");
      if(badge)return badge;
      badge=document.createElement("button");
      badge.type="button";
      badge.id="smi-interaction-proof-count";
      badge.className="smi-proof-count";
      badge.textContent="🟣 Proof 0/9";
      badge.setAttribute("aria-label","SMI interaction proof progress");
      badge.title="Durable signed interaction receipts · physical acceptance excluded";
      badge.addEventListener("click",()=>safeInspect("Function Health",cfg.functionHealthUrl,badge));
      const host=q(".chat-head")||document.body;
      host.append(badge);
      return badge;
    }

    async function syncFunctionHealth(){
      if(!cfg.functionHealthUrl)return;
      try{
        const response=await fetch(cfg.functionHealthUrl,{credentials:"same-origin",cache:"no-store"});
        const data=await response.json();
        if(!response.ok||!Array.isArray(data.functions))return;
        const byId=new Map(data.functions.map(item=>[item.id,item]));
        const interaction=data.interaction_certification||{};
        const receiptSummary=interaction.receipt_summary||{};
        const provenCount=Number(receiptSummary.proven_count ?? interaction.live_proven_count ?? 0);
        const expectedCount=Number(receiptSummary.expected_count ?? interaction.expected_count ?? 9);
        const remainingCount=Math.max(0,Number(receiptSummary.remaining_count ?? (expectedCount-provenCount)));
        const badge=ensureInteractionProofBadge();
        badge.textContent=(remainingCount===0?"🟢":"🟣")+" Proof "+provenCount+"/"+expectedCount;
        badge.dataset.provenCount=String(provenCount);
        badge.dataset.expectedCount=String(expectedCount);
        badge.dataset.remainingCount=String(remainingCount);
        badge.dataset.complete=String(remainingCount===0&&expectedCount>0);
        badge.title=remainingCount===0
          ?"9/9 durable interaction proof complete"
          :remainingCount+" interaction proof"+(remainingCount===1?"":"s")+" remaining · no fake Green";
        qa("[data-oap-action]",menu).forEach(button=>{
          const item=byId.get(button.dataset.oapAction);
          if(!item)return;
          const chip=q(".connector-state",button);
          if(!chip)return;
          let receipt="";
          try{receipt=sessionStorage.getItem("oap_smi_button_proof:"+button.dataset.oapAction)||"";}catch{}
          const proven=Boolean(receipt);
          chip.textContent=proven?"Proven":item.state==="red"?"Blocked":item.state==="green"?"Ready":"Check";
          chip.classList.toggle("ready",proven);
          chip.classList.toggle("attention",item.state==="red");
          button.dataset.runtimeState=proven?"proven_this_session":(item.state||"unknown");
          button.dataset.proofReceipt=receipt;
          button.title=item.evidence||item.label||"";
        });
      }catch{}
    }

    // The canonical Plus handler stops propagation. Observe the actual drawer state,
    // rather than relying on a second click handler that cannot consistently fire.
    new MutationObserver(()=>{
      if(menu.classList.contains("show"))syncFunctionHealth();
    }).observe(menu,{attributes:true,attributeFilter:["class"]});

    async function inspectJson(actionId,title,target,button){
      button.disabled=true;
      const chip=q(".connector-state",button);
      if(chip)chip.textContent="Checking";
      try{
        const response=await fetch(target,{credentials:"same-origin",cache:"no-store"});
        const payload=await response.json().catch(()=>({}));
        if(!response.ok)throw new Error(payload?.error?.message||title+" unavailable");
        const proof=await recordButtonProof(actionId,target,response.status);
        const proofText=proof?.receipt_id?"\nButton Proof "+proof.receipt_id:"\nButton Proof pending";
        if(actionId==="founder-library"){
          const assets=Array.isArray(payload.assets)?payload.assets:[];
          const card=addCard("Founder Library · Saved Work",
            payload.ready!==true?"Index unavailable":assets.length
              ?"Metadata index · private originals require explicit save and verified retrieval."
              :"No indexed assets.", "purple");
          for(const job of (Array.isArray(payload.video_jobs)?payload.video_jobs:[])){
            const resume=document.createElement("button");
            resume.type="button";
            resume.className="action-btn";
            resume.textContent=job.video_id?"Resume saved video job":"Submission uncertain · review before retrying";
            resume.disabled=!job.video_id;
            resume.onclick=()=>appendVideoCard({artifact:{id:job.video_id,kind:"video_job",
              status:"submitted",artifact_proven:false}},job.tool_id||"Studio video");
            card.append(resume);
          }
          if(payload.ready===true){
            // Apply the already selected 30-day policy only to this owner's visible records.
            const cleanupIds=assets.map(asset=>asset.asset_id).filter(Boolean).slice(0,100);
            if(cleanupIds.length){
              const cleanupUrl=String(cfg.founderLibraryUrl).replace(/\/$/,"")+"/cleanup-expired";
              const cleanupState=document.createElement("span");
              cleanupState.className="tool-meta";
              cleanupState.textContent="Private expiry cleanup checking";
              card.append(cleanupState);
              try{
                const cleaned=await fetch(cleanupUrl,{method:"POST",credentials:"same-origin",
                  headers:{"Content-Type":"application/json","X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""},
                  body:JSON.stringify({asset_ids:cleanupIds})});
                const result=await cleaned.json();
                if(!cleaned.ok)throw new Error("Private cleanup unavailable");
                cleanupState.textContent="Expired private copies removed: "+String(result.expired_removed)+
                  " · metadata retained · skipped: "+String(result.skipped);
              }catch{
                cleanupState.textContent="Private expiry cleanup unavailable";
              }
            }
            const importMedia=document.createElement("button");
            importMedia.type="button";importMedia.className="action-btn";
            importMedia.textContent="Import original audio or MP4 privately · 30-day access";
            importMedia.onclick=()=>{
              if(!conversationId){setStatus("Open or start a saved conversation first");return;}
              const choose=document.createElement("input");
              choose.type="file";choose.accept="audio/wav,audio/x-wav,audio/mpeg,audio/mp3,video/mp4";
              choose.onchange=async()=>{
                const file=choose.files?.[0];
                if(!file)return;
                importMedia.disabled=true;
                try{
                  const form=new FormData();
                  form.append("consent","retain_private_30_days");
                  form.append("conversation_id",conversationId);
                  form.append("original",file);
                  const url=String(cfg.founderLibraryUrl).replace(/\/$/,"")+"/import-original";
                  const response=await fetch(url,{method:"POST",credentials:"same-origin",
                    headers:{"X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""},body:form});
                  const result=await response.json();
                  if(!response.ok||result.readback_verified!==true)throw new Error("Private import failed");
                  setStatus("Original saved privately · read-back verified");
                  await inspectJson(actionId,title,target,button);
                }catch(error){setStatus(error?.message||"Private import unavailable");}
                finally{importMedia.disabled=false;}
              };
              choose.click();
            };
            card.append(importMedia);
            for(const asset of assets){
              const line=document.createElement("div");
              line.className="tool-meta";
              const eligible=asset.kind==="studio_image"||
                (asset.kind==="audio"&&["audio/wav","audio/x-wav","audio/mpeg","audio/mp3"].includes(asset.mime_type))||
                (["video","studio_video"].includes(asset.kind)&&asset.mime_type==="video/mp4");
              line.textContent=String(asset.filename||"Saved asset")+" · "+
                (eligible?"Private original availability requires retrieval":"Fresh upload required");
              card.append(line);
              const kind=String(asset.kind||"").toLowerCase();
              const selector=["image","studio_image"].includes(kind)?"#image-input":
                ["video","studio_video","audio","document"].includes(kind)?"#media-input":null;
              if(!selector)continue;
              const action=document.createElement("button");
              action.type="button";
              action.className="action-btn";
              action.textContent="Re-upload for Studio";
              action.onclick=()=>{
                const picker=q(selector);
                if(!picker){setStatus("Compatible file picker unavailable · no media sent");return;}
                picker.value="";
                picker.click();
              };
              card.append(action);
              if(eligible&&asset.asset_id){
                const target=String(cfg.founderLibraryUrl).replace(/\/$/,"")+"/"+
                  encodeURIComponent(asset.asset_id)+"/original";
                const csrf=()=>window.csrfToken||cfg.csrfToken||"";
                const save=document.createElement("button");
                save.type="button";save.className="action-btn";
                save.textContent="Save exact original privately · 30-day access";
                save.onclick=()=>{
                  const choose=document.createElement("input");
                  choose.type="file";choose.accept=kind==="studio_image"?"image/png,image/jpeg,image/webp":String(asset.mime_type);
                  choose.onchange=async()=>{
                    const file=choose.files?.[0];
                    if(!file)return;
                    save.disabled=true;
                    try{
                      const form=new FormData();
                      form.append("consent","retain_private_30_days");
                      form.append("original",file);
                      const response=await fetch(target,{method:"POST",credentials:"same-origin",
                        headers:{"X-OAP-CSRF":csrf()},body:form});
                      const result=await response.json();
                      if(!response.ok||result.readback_verified!==true)
                        throw new Error("Private save unavailable or original does not match");
                      setStatus("Private original saved · read-back verified; access expires in 30 days");
                    }catch(error){setStatus(error?.message||"Private save failed");}
                    finally{save.disabled=false;}
                  };
                  choose.click();
                };
                const reuse=document.createElement("button");
                reuse.type="button";reuse.className="action-btn";
                reuse.textContent="Load private original into Studio";
                reuse.onclick=async()=>{
                  reuse.disabled=true;
                  try{
                    const response=await fetch(target,{credentials:"same-origin",cache:"no-store"});
                    if(!response.ok)throw new Error("Private original unavailable");
                    const blob=await response.blob();
                    const picker=q(selector);
                    if(!picker||typeof DataTransfer==="undefined")throw new Error("Media picker unavailable");
                    const transfer=new DataTransfer();
                    transfer.items.add(new File([blob],String(asset.filename||"original.png"),{type:blob.type}));
                    picker.files=transfer.files;
                    picker.dispatchEvent(new Event("change",{bubbles:true}));
                    setStatus("Private original selected · no generation submitted");
                  }catch(error){setStatus(error?.message||"Private original unavailable");}
                  finally{reuse.disabled=false;}
                };
                const remove=document.createElement("button");
                remove.type="button";remove.className="action-btn";
                remove.textContent="Delete private copy";
                remove.onclick=async()=>{
                  if(!window.confirm("Delete the saved private copy? The metadata record remains."))return;
                  remove.disabled=true;
                  try{
                    const response=await fetch(target,{method:"DELETE",credentials:"same-origin",
                      headers:{"X-OAP-CSRF":csrf()}});
                    if(!response.ok)throw new Error("Private deletion unavailable");
                    const result=await response.json();
                    if(result.vault_copy_removed!==true)throw new Error("Deletion not confirmed");
                    setStatus("Private copy removed · metadata retained");
                  }catch(error){setStatus(error?.message||"Private deletion failed");}
                  finally{remove.disabled=false;}
                };
                card.append(save,reuse,remove);
              }
            }
          }
          if(chip){
            chip.textContent=payload.ready===true?"Index only":"Unavailable";
            chip.classList.remove("ready");
          }
          return;
        }
        addCard(title,JSON.stringify(payload,null,2).slice(0,2600)+proofText,proof?.receipt_id?"green":"purple");
        if(chip){
          chip.textContent=proof?.receipt_id?"Proven":"Reached";
          chip.classList.toggle("ready",Boolean(proof?.receipt_id));
          chip.classList.toggle("attention",!proof?.receipt_id);
        }
      }catch(error){
        addCard(title,error?.message||"Unavailable","red");
        if(chip){chip.textContent="Blocked";chip.classList.add("attention");}
      }finally{
        button.disabled=false;
        menu.classList.remove("show");
        plus.setAttribute("aria-expanded","false");
      }
    }

    async function navigateProven(actionId,target,button){
      button.disabled=true;
      const chip=q(".connector-state",button);
      if(chip)chip.textContent="Checking";
      try{
        const ack=await fetchAck(actionId,target,{json:false});
        if(chip)chip.textContent=ack.proof?.receipt_id?"Proven":"Reached";
        window.location.assign(target);
      }catch(error){
        addCard(button.innerText.trim(),error?.message||"Route unavailable","red");
        if(chip){chip.textContent="Blocked";chip.classList.add("attention");}
        button.disabled=false;
      }
    }

    function appendVideoCard(result,toolName){
      const artifact=result?.artifact||{};
      if(!artifact.id)return;
      const existing=Array.from(messages.querySelectorAll("[data-studio-video-job]"))
        .find(item=>item.dataset.studioVideoJob===String(artifact.id));
      if(existing){existing.scrollIntoView({block:"nearest"});return;}
      const card=document.createElement("div");
      card.className="msg tool-result smi-studio-artifact";
      card.dataset.studioVideoJob=String(artifact.id);
      const title=document.createElement("strong");
      title.textContent="🟣 "+toolName;
      const meta=document.createElement("span");
      meta.className="tool-meta";
      const receipt=receiptId(result);
      meta.textContent=[
        artifact.id?"Job "+artifact.id:"",
        artifact.status?"Status "+artifact.status:"",
        Number.isFinite(Number(artifact.progress))?"Progress "+Number(artifact.progress)+"%":"",
        receipt?"Chronicle "+receipt:"Chronicle receipt pending"
      ].filter(Boolean).join(" · ");
      const controls=document.createElement("div");
      controls.className="smi-studio-controls";
      const check=document.createElement("button");
      check.type="button";
      check.className="action-btn primary";
      check.textContent="Check progress";
      controls.append(check);
      card.append(title,meta,controls);
      messages.append(card);
      messages.scrollTop=messages.scrollHeight;
      const refresh=async()=>{
        check.disabled=true;
        try{
          const response=await fetch(endpoint(cfg.studioVideoStatusUrl,artifact.id),{credentials:"same-origin",cache:"no-store"});
          const payload=await response.json();
          if(!response.ok)throw new Error(payload?.error?.message||"Video status unavailable");
          const current=payload.artifact||{};
          const currentReceipt=receiptId(payload);
          meta.textContent=[
            current.id?"Job "+current.id:"",
            current.status?"Status "+current.status:"",
            Number.isFinite(Number(current.progress))?"Progress "+Number(current.progress)+"%":"",
            currentReceipt?"Chronicle "+currentReceipt:""
          ].filter(Boolean).join(" · ");
          if(current.artifact_proven){
            title.textContent="🟣 "+toolName+" · video decoded; release unverified";
            if(!q("video",card)){
              const video=document.createElement("video");
              video.controls=true;
              video.playsInline=true;
              video.preload="metadata";
              video.className="smi-studio-video";
              video.src=endpoint(cfg.studioVideoContentUrl,current.id);
              card.insertBefore(video,controls);
              const benchmark=document.createElement("button");
              benchmark.type="button";
              benchmark.className="action-btn";
              benchmark.textContent="Measure playback FPS";
              const observation=document.createElement("span");
              observation.className="tool-meta";
              controls.append(benchmark,observation);
              benchmark.onclick=()=>{
                if(video.paused||video.ended||document.hidden){
                  observation.textContent="Play the video in the visible tab first.";
                  return;
                }
                if(typeof video.getVideoPlaybackQuality!=="function"){
                  observation.textContent="Playback measurement unavailable on this browser.";
                  return;
                }
                const start=performance.now();
                const before=video.getVideoPlaybackQuality();
                const initialMediaTime=video.currentTime;
                let callbackCount=0;
                let frameRequest=0;
                let watchdog=0;
                let finished=false;
                benchmark.disabled=true;
                observation.textContent="Measuring actual playback for 3 seconds…";
                const finish=(valid)=>{
                  if(finished)return;
                  finished=true;
                  cancelAnimationFrame(frameRequest);
                  clearTimeout(watchdog);
                  document.removeEventListener("visibilitychange",visibility);
                  video.removeEventListener("pause",interrupted);
                  video.removeEventListener("seeking",interrupted);
                  video.removeEventListener("ended",interrupted);
                  video.removeEventListener("waiting",interrupted);
                  benchmark.disabled=false;
                  if(!valid||document.hidden||video.paused||video.ended||
                      video.currentTime<=initialMediaTime){
                    observation.textContent="Playback sample interrupted · no FPS result.";
                    return;
                  }
                  const elapsed=(performance.now()-start)/1000;
                  const after=video.getVideoPlaybackQuality();
                  const total=after.totalVideoFrames-before.totalVideoFrames;
                  const dropped=after.droppedVideoFrames-before.droppedVideoFrames;
                  if(!Number.isFinite(total)||!Number.isFinite(dropped)||
                      total<=0||dropped<0||dropped>total||elapsed<3){
                    observation.textContent="Insufficient playback evidence.";
                    return;
                  }
                  observation.textContent="Observed playback: "+((total-dropped)/elapsed).toFixed(1)+
                    " FPS · dropped "+dropped+"/"+total+
                    " · browser callback cadence "+(callbackCount/elapsed).toFixed(1)+
                    " Hz · not a display or render-engine certificate.";
                };
                const interrupted=()=>finish(false);
                const visibility=()=>{if(document.hidden)interrupted();};
                const tick=()=>{
                  if(finished)return;
                  callbackCount++;
                  if(performance.now()-start>=3000)finish(true);
                  else frameRequest=requestAnimationFrame(tick);
                };
                document.addEventListener("visibilitychange",visibility);
                for(const event of ["pause","seeking","ended","waiting"])
                  video.addEventListener(event,interrupted);
                watchdog=setTimeout(interrupted,5000);
                frameRequest=requestAnimationFrame(tick);
              };
            }
            check.textContent="Decoded · review pending";
            check.disabled=true;
          }else{
            check.disabled=false;
            check.textContent="Check progress";
          }
        }catch(error){
          meta.textContent=error?.message||"Video status unavailable";
          check.disabled=false;
        }
      };
      check.addEventListener("click",refresh);
    }

    const pendingVideoRequests=new Map();
    async function runStudioTool(toolId,button){
      const projectShell=toolId==="scene_builder"?window.OAP_SMI_PENDING_PROJECT_SHELL:null;
      window.OAP_SMI_PENDING_PROJECT_SHELL=null;
      const prompt=input.value.trim();
      const sourceImage=(typeof selectedImage!=="undefined"&&selectedImage)?selectedImage:"";
      if(projectShell&&!sourceImage){
        setStatus("PROJECT SHELL needs the approved OAP character reference attached in SMI. No render submitted.");
        return;
      }
      if((toolId==="imagine"||toolId==="scene_builder")&&!prompt){
        setStatus("Add a written brief first.");
        input.focus();
        return;
      }
      if(toolId==="edit_image"&&!prompt){
        setStatus("Edit needs an instruction first.");
        input.focus();
        return;
      }
      if(["bring_alive","edit_image","refine_image"].includes(toolId)&&!sourceImage){
        setStatus((toolId==="bring_alive"?"Animate":toolId==="edit_image"?"Edit":"Refine")+" needs a reference image first · attach, capture or reuse one.");
        return;
      }
      button.disabled=true;
      const chip=q(".connector-state",button);
      if(chip)chip.textContent="Running";
      try{
        if(toolId==="scene_builder"||toolId==="bring_alive"){
          const readinessResponse=await fetch(cfg.studioStatusUrl,{credentials:"same-origin",cache:"no-store"});
          const readiness=await readinessResponse.json().catch(()=>({}));
          if(!readinessResponse.ok||readiness?.generation_backend_configured!==true){
            throw new Error("OAP Studio video renderer unavailable or unconfigured. No generation was submitted.");
          }
        }
        const payload={
          tool_id:toolId,
          prompt:prompt||(toolId==="bring_alive"?"Bring this image alive with natural cinematic motion.":""),
          source_image_data:sourceImage,
          character_lock:Boolean(window.OAP_SMI_CHARACTER_LOCK),
          ...(projectShell?{
            character_lock:true,
            video_size:projectShell.video_size,
            video_seconds:projectShell.video_seconds
          }:{}),
          conversation_id:conversationId||""
        };
        const isVideo=["scene_builder","bring_alive"].includes(toolId);
        let pendingKey="";
        if(isVideo){
          if(!globalThis.crypto?.subtle||!globalThis.crypto?.randomUUID)
            throw new Error("Secure request identity unavailable; no video submitted.");
          const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(payload)));
          pendingKey=Array.from(new Uint8Array(hash),value=>value.toString(16).padStart(2,"0")).join("");
          if(!pendingVideoRequests.has(pendingKey)){
            if(pendingVideoRequests.size>=20)throw new Error("Resolve pending video requests in the Founder Library first.");
            pendingVideoRequests.set(pendingKey,crypto.randomUUID());
          }
        }
        payload.studio_request_id=isVideo?pendingVideoRequests.get(pendingKey):(globalThis.crypto?.randomUUID?.()||"");
        const response=await fetch(cfg.studioGenerateUrl,{
          method:"POST", credentials:"same-origin",
          headers:{"Content-Type":"application/json","X-OAP-CSRF":window.csrfToken||cfg.csrfToken||""},
          body:JSON.stringify(payload)
        });
        const result=await response.json();
        if(!response.ok)throw new Error(result?.error?.message||"Studio generation unavailable");
        const proofAction=button.dataset.proofAction;
        const proof=await recordButtonProof(proofAction,"/mission/studio/generate",response.status);
        const artifact=result.artifact||{};
        const toolName=result?.tool?.name||toolId;
        const receipt=receiptId(result);
        if(artifact.kind==="image"&&artifact.b64_json){
          const card=document.createElement("div");
          card.className="msg tool-result smi-studio-artifact";
          const heading=document.createElement("strong");
          heading.textContent="🟣 "+toolName+" · image decoded; review pending";
          const image=document.createElement("img");
          image.className="smi-studio-image";
          image.alt="OAP Studio generated image";
          image.src="data:"+(artifact.mime_type||"image/png")+";base64,"+artifact.b64_json;
          const meta=document.createElement("span");
          meta.className="tool-meta";
          const indexed=Boolean(result?.founder_asset?.indexed);
          meta.textContent=(receipt?"Chronicle "+receipt:"Chronicle receipt pending")+(indexed?" · Founder Library indexed":" · Founder Library pending")+(proof?.receipt_id?" · Button Proof "+proof.receipt_id:"");
          card.append(heading,image,meta);
          messages.append(card);
          messages.scrollTop=messages.scrollHeight;
        }else if(artifact.kind==="video_job"&&artifact.id){
          appendVideoCard(result,toolName);
          if(pendingKey)pendingVideoRequests.delete(pendingKey);
        }else{
          addCard(toolName,JSON.stringify(result,null,2).slice(0,2600),result.output_generated?"green":"purple");
        }
        if(chip){
          chip.textContent=artifact.kind==="video_job"?"Job submitted":result.output_generated?"Generated":"Started";
          chip.classList.toggle("ready",false);
        }
        menu.classList.remove("show");
        plus.setAttribute("aria-expanded","false");
        setStatus(artifact.kind==="video_job"&&!artifact.artifact_proven
          ?toolName+" job submitted · final MP4 unverified"
          :toolName+" result recorded · Human Authority final");
      }catch(error){
        addCard("OAP Studio",error?.message||"Studio generation unavailable","red");
        if(chip){chip.textContent="Blocked";chip.classList.add("attention");}
        setStatus(error?.message||"Studio generation unavailable");
      }finally{
        button.disabled=false;
      }
    }

    // Explicit Founder commands reuse the canonical Studio runner.
    // Normal conversation does not start generation or create another Factory.
    function isExplicitFactoryVideoCommand(value){
      const command=String(value||"").trim();
      return /^(?:🎬\s*)?SMI\s*[—–:-]\s*EXECUTE\s+OAP\s+FACTORY\s+VIDEO\s+GENERATION\b/i.test(command)
        || /^\/(?:oap-factory|studio)\s+(?:video|scene)\s+\S/i.test(command);
    }
    document.addEventListener("submit",event=>{
      if(event.target?.id!=="chat-form")return;
      if(!isExplicitFactoryVideoCommand(input.value))return;
      event.preventDefault();
      event.stopImmediatePropagation();
      const form=event.target;
      if(form.dataset.oapFactoryPending==="1"){
        setStatus("OAP Factory job request already in progress");
        return;
      }
      form.dataset.oapFactoryPending="1";
      const trigger=document.createElement("button");
      trigger.type="button";
      trigger.dataset.proofAction="studio-scene-builder";
      const sourceImage=(typeof selectedImage!=="undefined"&&selectedImage)?selectedImage:"";
      runStudioTool(sourceImage?"bring_alive":"scene_builder",trigger)
        .finally(()=>{delete form.dataset.oapFactoryPending;});
    },true);

    const inspectTargets={
      "function-health":["Function Health",cfg.functionHealthUrl],
      "green-gate":["Green Gate",cfg.greenGateUrl],
      "hrm":["HRM / Jog Memory",cfg.hrmUrl],
      "founder-library":["Founder Library",cfg.founderLibraryUrl],
      "signals-21":["21 Signals",cfg.signalsUrl],
      "guardian":["Guardian",cfg.guardianUrl],
      "routes":["Routes",cfg.routesUrl]
    };
    const navTargets={
      "war-room":cfg.warRoomUrl,
      "improvement":cfg.improvementUrl,
      "brain":cfg.brainUrl,
      "agents":cfg.agentsUrl,
      "infrastructure":cfg.infrastructureUrl,
      "judgement":cfg.judgementUrl
    };

    menu.addEventListener("click",async event=>{
      const studio=event.target.closest("[data-studio-tool]");
      if(studio){
        event.preventDefault();
        event.stopImmediatePropagation();
        await runStudioTool(studio.dataset.studioTool,studio);
        return;
      }
      const button=event.target.closest("[data-oap-action]");
      if(!button)return;
      const id=button.dataset.oapAction;
      if(id==="github-governed")return;
      event.preventDefault();
      event.stopImmediatePropagation();
      if(id==="map-intelligence"){
        // Visibility is never gated by proof collection. Open the real map first;
        // runtime evidence may update the control state afterwards.
        openMap("/on-any-place");
        button.disabled=true;
        try{
          const ack=await fetchAck(id,"/on-any-place",{json:false});
          const chip=q(".connector-state",button);
          if(chip)chip.textContent=ack.proof?.receipt_id?"Proven":"Reached";
        }catch(error){
          const chip=q(".connector-state",button);
          if(chip)chip.textContent="Open";
          addCard("Map Intelligence",error?.message||"Map proof unavailable","yellow");
        }finally{button.disabled=false;}
        return;
      }
      if(id==="swot"||id==="behaviour"||id==="ux"||id==="alignment"||id==="infrastructure-intelligence"||id==="security"||id==="evidence"){
        const lensPrompts={
          swot:["Run SWOT Intelligence on this:\n","SWOT Intelligence ready"],
          behaviour:["Run Behaviour Intelligence on this:\n","Behaviour Intelligence ready · evidence-backed percentages only"],
          ux:["Run UX Intelligence on this:\n","UX / UI Intelligence ready · layout · interaction · accessibility"],
          alignment:["Run Alignment Intelligence on this:\n","Alignment Intelligence ready · naming · ownership · routes · boundaries"],
          "infrastructure-intelligence":["Run Architecture Dependency Performance Resilience Intelligence on this:\n","Infrastructure Intelligence ready · architecture · dependency · performance · resilience"],
          security:["Run Security Intelligence on this:\n","Security Intelligence ready · auth · permissions · secrets · fail-closed"],
          evidence:["Run Evidence Intelligence on this:\n","Evidence Intelligence ready · proof · freshness · confidence"]
        };
        const [prefix,statusText]=lensPrompts[id];
        input.value=input.value.trim()?prefix+input.value.trim():prefix;
        input.dispatchEvent(new Event("input",{bubbles:true}));
        input.focus();
        menu.classList.remove("show");
        plus.setAttribute("aria-expanded","false");
        setStatus(statusText);
        return;
      }
      if(inspectTargets[id]){
        const [title,target]=inspectTargets[id];
        await inspectJson(id,title,target,button);
        return;
      }
      if(navTargets[id]){
        await navigateProven(id,navTargets[id],button);
      }
    },true);

    window.addEventListener("oap-smi-complete",event=>{
      const result=event.detail||{};
      const provider=q("#provider-state");
      const resolved=Number(result.resolved_depth||0);
      const auto=Boolean(result.auto_selected);
      if(provider&&resolved){
        provider.textContent=(auto?"AUTO → ":"Depth ")+resolved+" · Ready";
      }
      if(auto&&resolved){
        const system=document.createElement("div");
        system.className="msg system smi-depth-proof";
        system.textContent="🧠 AUTO resolved to "+resolved+" · governed completion metadata";
        messages.append(system);
        messages.scrollTop=messages.scrollHeight;
      }
    });

    syncFunctionHealth();
    window.OAP_SMI_CONTROL_SURFACE={
      version:"2.0",
      liveButtonProof:true,
      directStudioTools:true,
      autoDepthVisible:true,
      completedVideoPlayback:true,
      functionHealthSync:true,
      clickOnlyProof:false,
      functionHealthIsNotButtonProof:true,
      greenRequiresCurrentSessionReceipt:true,
      liveFullscreen:true,
      persistentThinkingProcess:true,
      thoughtProcessTopPinned:true,
      chatFirstDashboard:true
    };
    window.OAP_SMI_CONTROL_SURFACE_V2_PENDING=false;
  }

  if(document.readyState==="loading"){
    document.addEventListener("DOMContentLoaded",bootControlSurfaceV2,{once:true});
  }else{
    bootControlSurfaceV2();
  }

/* SMI automatic reviewer + evidence-vote surface.
 * Uses only the completed governed result returned by the server.
 * It never invents reviewer votes client-side.
 */
window.addEventListener('oap-smi-complete',event=>{
  const result=event?.detail||{};
  const review=result.auto_review;
  if(!review||review.automatic!==true||!Array.isArray(review.votes))return;
  const messages=document.getElementById('messages');
  if(!messages)return;

  const card=document.createElement('div');
  card.className='msg receipt-card smi-auto-review-card';
  card.dataset.smiAutoReview='true';

  const title=document.createElement('strong');
  title.textContent='🧠 SMI AUTO · Evidence Vote Board';
  const meta=document.createElement('span');
  meta.className='receipt-meta';
  const roles=Array.isArray(result.active_reviewers)?result.active_reviewers:[];
  meta.textContent=(roles.length?roles.join(' · '):'Automatic review')+' · Human Authority final';
  card.append(title,meta);

  const grid=document.createElement('div');
  grid.className='receipt-grid';
  review.votes.forEach(item=>{
    const pill=document.createElement('div');
    pill.className='receipt-pill';
    pill.dataset.vote=String(item.vote||'CONDITIONAL');
    const name=document.createElement('b');
    name.textContent=String(item.reviewer||'Reviewer');
    const vote=document.createElement('span');
    const signal=item.vote==='PASS'?'🟢':item.vote==='FAIL'?'🔴':'🟣';
    vote.textContent=signal+' '+String(item.vote||'CONDITIONAL');
    const lens=document.createElement('small');
    lens.textContent=String(item.lens||item.reason||'Governed evidence review');
    pill.append(name,vote,lens);
    grid.append(pill);
  });
  card.append(grid);

  const summary=document.createElement('div');
  summary.className='receipt-meta';
  const counts=review.summary||{};
  summary.textContent='PASS '+String(counts.PASS||0)+' · FAIL '+String(counts.FAIL||0)+' · CONDITIONAL '+String(counts.CONDITIONAL||0)+' · Votes advise only; they grant no authority.';
  card.append(summary);

  messages.append(card);
  messages.scrollTop=messages.scrollHeight;
});
})();
