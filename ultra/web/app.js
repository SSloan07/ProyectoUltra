'use strict';

const $ = selector => document.querySelector(selector);
const main = $('#content');
const modal = $('dialog');
const departments = {
  planificacion: ['Planificación', 'Descompone cada encargo y define cómo comprobarlo.'],
  analisis: ['Análisis', 'Revisa requisitos, límites y supuestos del proyecto.'],
  diseno: ['Diseño', 'Define la interfaz, los datos y la arquitectura.'],
  implementacion: ['Implementación', 'Construye e integra los cambios del proyecto.'],
  pruebas: ['Pruebas e integración', 'Comprueba el resultado y solicita correcciones.'],
  mantenimiento: ['Mantenimiento', 'Revisa las entregas y prepara mejoras.'],
  direccion: ['Dirección', 'Organiza el trabajo y reúne a los seis departamentos.'],
};
const rooms = Object.keys(departments).slice(0, 6);
const dateFormat = new Intl.DateTimeFormat('es-CO', {
  timeZone: 'America/Bogota', day:'numeric',month:'short', hour:'2-digit', minute:'2-digit', hourCycle:'h23'
});
const clock = new Intl.DateTimeFormat('es-CO',{timeZone:'America/Bogota',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const calendar = new Intl.DateTimeFormat('es-CO',{timeZone:'America/Bogota',day:'numeric',month:'long',year:'numeric'});
const text = value => String(value).replaceAll('&','&amp;').replaceAll('<','&lt;')
  .replaceAll('>','&gt;').replaceAll('"','&quot;').replaceAll("'",'&#39;');
const date = value => value ? dateFormat.format(new Date(value)) : 'Sin fecha';
const name = id => departments[id]?.[0] || 'Sin asignar';
const noun = (n,one,many) => n == null ? 'Sin datos' : `${n} ${n===1?one:many}`;
const pct = stat => stat.percent == null ? 'N/D' : stat.percent.toLocaleString('es-CO')+' %';
const blank = message => `<p class="empty">${message}</p>`;
const chevron = '<svg class="chevron" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>';
const arrow = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 12h16m-7-7 7 7-7 7"/></svg>';
let data, byJob, byRole, online=false, signature, lastRead, filter='', limit=30, detailStack=[];
let hasPlan=false;
let people={},chatToken=null;
let directorState=null,directorToken=null;
const section = () => location.hash.slice(1).split('/')[0] || 'oficina';
const selectedRoom = () => {
  const id = location.hash.slice(1).split('/')[1];
  return section()==='sala' && Object.hasOwn(departments,id) ? id : '';
};
const roomImage = id => `picture ${id}`;
const activeIn = id => data.cards.find(card => card.active && card.department===id);
const eventsFor = id => data.activity.filter(e => e.department===id);
const roleName = key => {
  const agent=byRole.get(key);
  return text(people[agent?.role]?.label || agent?.label || 'Sin asignar');
};
const current = card => card.active && online;
const linkTo = id => `#sala/${id}`;
const total = values => values.reduce((v,x)=>v+x,0);

function renderOverview() {
  const tiles = rooms.map(id => {
    const tasks = data.cards.filter(c=>c.department===id);
    const active = activeIn(id);
    const pending = total(tasks.map(c=>c.decisions||0));
    let detail = noun(eventsFor(id).length,'turno','turnos');
    if (pending) detail += ' · '+noun(pending,'decisión','decisiones');
    if (active && online) detail = 'En turno · '+roleName(active.agent);
    return `<a href="${linkTo(id)}" class="room-link">
      <div class="${roomImage(id)}"></div>
      <div class="room-title"><h2>${name(id)}</h2>
        <span class="${active && online?'working':pending?'important':''}">${detail}</span>
      </div></a>`;
  });
  return `<h1 class="sr">Oficina de ProyectoUltra</h1><div class="floor">${tiles.join('')}</div>`;
}

function renderStrip(){
  const w=data.weekly;
  const metric=(label,value) => `<span class="measure"><span>${label}</span><strong>${value}</strong></span>`;
  $('#strip').innerHTML=`<a class="director" href="#sala/direccion">Dirección ${chevron}</a>
    <button class="week" data-open="week" aria-label="Ver indicadores de la semana">
      ${metric('Entregas',w.deliveries??'N/D')}
      ${metric('A la primera',pct(w.first_approval))}
      ${metric('Autonomía',pct(w.autonomy))}
    </button>
    <button class="attention" data-open="decisions">
      ${w.pending_decisions===0?'Sin decisiones pendientes':noun(w.pending_decisions,'decisión pendiente','decisiones pendientes')} ${chevron}
    </button>`;
  const bell=$('#bell');
  bell.disabled=false;
  $('#count').hidden=!w.pending_decisions;
  $('#count').textContent=w.pending_decisions||'';
  bell.setAttribute('aria-label',`Decisiones pendientes, ${w.pending_decisions??'sin datos'}`);
}

function taskButton(card,compact=false){
  const line = card.decisions ? noun(card.decisions,'decisión pendiente','decisiones pendientes')
    : current(card)?'En turno · '+roleName(card.agent)
    : card.status==='Bloqueada' && card.decisions===0 ? 'Bloqueo técnico' : date(card.finished||card.created);
  return `<button class="job ${compact?'compact':''}" data-job="${card.key}">
    <span class="job-top">${compact?text(card.status):name(card.department)}</span>
    <strong>${text(card.title)}</strong>
    <span class="job-sub ${card.decisions?'important':''}">${line}</span></button>`;
}
function activity(events,max=limit){
  if(!events.length) return blank('No hay turnos registrados en esta selección.');
  return `<ol class="timeline">${events.slice(0,max).map(e=>`<li>
    <button data-job="${e.job}">
    <span class="entry"><strong>${roleName(e.agent)}</strong>
    <small>${text(byJob.get(e.job)?.title||'Encargo') }${e.correction?'<em>Pidió cambios</em>':''}</small></span>
    <time>${date(e.finished)}</time></button></li>`).join('')}</ol>
    ${events.length>max?'<button class="more" data-more>Ver más turnos</button>':''}`;
}

function roomJobs(id,group=eventsFor(id)){
  const jobs = new Set(group.map(e=>e.job));
  return data.cards.filter(c=>c.department===id || jobs.has(c.key));
}
function roomPage(id){
  const tab=location.hash.split('/')[2]||'equipo';
  const group = eventsFor(id);
  const related = roomJobs(id,group);
  const active=activeIn(id);
  const members=data.team.filter(t=>t.department===id).sort((a,b)=>
    Number(b.role===id || b.role==='director')-Number(a.role===id || a.role==='director') || a.label.localeCompare(b.label,'es'));
  const roster=members.map(agent=>{
    const n=group.filter(e=>e.agent===agent.key).length;
    const working=online && active?.agent===agent.key;
    const person=people[agent.role];
    const title=person?.name||agent.label;
    return `<div class="member-row">
      <button class="member" data-member="${agent.key}"><span class="initials" aria-hidden="true">${text(title.split(' ').slice(0,2).map(x=>x[0]).join(''))}</span>
        <span><strong>${text(title)}</strong><small class="${working?'working':''}">${text(person?.label||agent.label)} · ${working?'En turno':noun(n,'turno','turnos')}</small></span></button>
        ${person?`<button class="consult" data-chat="${agent.role}" aria-label="Hablar con ${text(title)}">Hablar ${chevron}</button>`:''}
        </div>`;
  }).join('');
  const nav=[['equipo','Equipo'],['encargos','Encargos'],['actividad','Actividad']].map(([key,label])=>
    `<a href="${linkTo(id)}/${key}" ${tab===key?'aria-current="page"':''}>${label}</a>`).join('');
  const prev=rooms.at(Math.max(0,rooms.indexOf(id))-1);
  const next=rooms[(rooms.indexOf(id)+1)%rooms.length];
  return `<article class="inside">
    <div class="portrait">
      <div class="${roomImage(id)}"></div>
      <div class="room-controls">
      <a href="#oficina">← Oficina</a>
      <span><a href="${linkTo(prev)}" aria-label="Ir a ${name(prev)}">←</a>
      <a href="${linkTo(next)}" aria-label="Ir a ${name(next)}">→</a></span>
      </div>
      <div class="caption"><h1>${name(id)}</h1><p>${id==='direccion'&&directorToken?
        'Habla con Rafael Ocampo para encargarle un trabajo en modo persistente.':departments[id][1]}</p>
        ${hasPlan?`<a class="enter-room" href="#visita/${id}">Entrar en 3D ${arrow}</a>`:''}
      </div>
    </div>
    <div class="desk">
      ${active && online?`<button class="on-duty" data-job="${active.key}"><span class="working">En turno · ${roleName(active.agent)}</span><strong>${text(active.title)}</strong></button>`:
      `<p class="info">${noun(group.length,'turno registrado','turnos registrados')} · ${noun(related.length,'encargo','encargos')}</p>`}
      <nav aria-label="Contenido de ${name(id)}">${nav}</nav>
      ${tab==='actividad'?activity(group):tab==='encargos'?`<div class="tasks">${related.length?related.map(c=>taskButton(c,true)).join(''):blank('Este departamento aún no ha participado en encargos.')}</div>`:roster}
    </div>
  </article>`;
}

function workPage(isKanban){
  const options = Object.keys(departments).map(id=>
    `<option value="${id}" ${id===filter?'selected':''}>${name(id)}</option>`).join('');
  const events = filter ? eventsFor(filter) : data.activity;
  const cards = filter ? data.cards.filter(c=>c.department===filter) : data.cards;
  const board = () => `<div class="board">${data.states.map((state,i)=>{
    const group=cards.filter(c=>c.status===state);
    return `<section class="lane s${i}"><h2>${text(state)} <span>${group.length}</span></h2>
      ${group.map(c=>taskButton(c)).join('')||blank('Sin encargos')}</section>`;
    }).join('')}</div>`;
  return `<section class="work ${isKanban?'':'journal'}">
    <div class="work-title"><h1>${isKanban?'Kanban':'Actividad'}</h1>
    <select id="department" aria-label="Filtrar por departamento"><option value="">Toda la oficina</option>${options}</select></div>
    <p class="info">${isKanban?'Cada encargo figura en su departamento actual o en el último que intervino.':noun(events.length,'turno registrado','turnos registrados')+' · Hora de Bogotá'}</p>
    ${isKanban?board():(events.length?'<div class="columns" aria-hidden="true"><span>Responsable</span><span>Encargo</span><span>Fecha y hora</span></div>':'')+activity(events)}
    </section>`;
}

function render(){
  if(!data)return;
  const id=selectedRoom(), view=section();
  const isPlan=(view==='plano'||view==='visita') && hasPlan;
  const nav=isPlan?'visita':view==='kanban'||view==='actividad'?view:'oficina';
  document.title=(id?name(id):nav==='visita'?'Oficina 3D':nav[0].toUpperCase()+nav.slice(1))+' · ProyectoUltra';
  $('header nav').querySelectorAll('a').forEach(a=>{
    if(a.hash.split('/')[0]==='#'+nav) a.setAttribute('aria-current','page');
    else a.removeAttribute('aria-current');
  });
  if(isPlan){
    visit.render(view);
  } else {
    visit.stop();
    main.innerHTML=id?roomPage(id):view==='kanban'||view==='actividad'?workPage(view==='kanban'):renderOverview();
  }
  renderStrip();
  dialogue.refresh();
  if(modal.open)showDetail();
}

function detailContent(type,key) {
  const w=data.weekly;
  if(type==='board'){
    const jobs=roomJobs(key).sort((a,b)=>Number(current(b))-Number(current(a)) ||
      Number(!!b.decisions)-Number(!!a.decisions) || (b.created||'').localeCompare(a.created||''));
    return ['Tablón de '+name(key),`<p>Encargos asignados o con turnos de este equipo.</p>
      <div class="tasks">${jobs.map(job=>taskButton(job,true)).join('')||blank('Todavía no hay encargos en la sala.')}</div>`];
  }
  if(type==='decisions'){
    const waiting=data.cards.filter(c=>c.decisions);
    const technical=data.cards.filter(c=>c.status==='Bloqueada' && c.decisions===0);
    return ['Decisiones pendientes',`<p>Gestiona los permisos y aclaraciones desde Ultra en tu equipo.</p>
      <div class="tasks">${waiting.map(t=>taskButton(t,true)).join('')||blank(w.pending_decisions===null?'Falta comprobar el registro de permisos.':'Nada requiere tu intervención.')}</div>
      ${technical.length?`<h3>Bloqueos técnicos</h3><div class="tasks">${technical.map(t=>taskButton(t,true)).join('')}</div>`:''}`];
  }
  if(type==='week'){
    const showStat=(label,value)=>`<li><strong>${label} · ${pct(value)}</strong>
      <small>${value.denominator?noun(value.numerator,'entrega','entregas')+' de '+value.denominator+' evaluables':'Sin entregas con datos suficientes'} · ${value.total} en total</small></li>`;
    return ['Esta semana',`<p>Desde el ${date(w.start)} hasta el ${date(w.as_of)}, hora de Bogotá.</p>
      <ul class="figures"><li><strong>${noun(w.deliveries,'entrega','entregas')}</strong></li>
      ${showStat('Aprobadas a la primera',w.first_approval)}${showStat('Sin intervención humana',w.autonomy)}</ul>
      <button class="more" data-open="decisions">Ver decisiones</button>
      <button class="more" data-save>Guardar balance</button>`];
  }
  if(type==='job'){
    const c=byJob.get(key);
    if(!c)return ['Encargo no disponible',''];
    const events=data.activity.filter(a=>a.job===key);
    const jobDetail=c.awaiting_approval?'Plan pendiente de aprobación':c.decisions?
      noun(c.decisions,'decisión pendiente','decisiones pendientes'):c.status==='Bloqueada'&&c.decisions===0?'Bloqueo técnico':c.status;
    return [c.title,`<p class="important">${text(jobDetail)}</p>
      <p>Inicio · ${date(c.created)}${c.finished?'<br>Entrega · '+date(c.finished):''}</p>
      ${c.agent?`<a class="room-jump" href="${linkTo(c.department)}">${current(c)?'En turno':'Último turno'} · ${roleName(c.agent)} ${chevron}</a>`:''}
      <h3>${noun(events.length,'turno registrado','turnos registrados')}</h3>
      <ol class="timeline">${events.map(e=>`<li><span><strong>${roleName(e.agent)}</strong>
      ${e.correction?'<small>Pidió cambios</small>':''}</span><time>${date(e.finished)}</time></li>`).join('')}</ol>`];
  }
  const member=byRole.get(key);
  if(!member)return ['Rol no disponible',''];
  const events=data.activity.filter(a=>a.agent===key);
  const job=data.cards.find(c=>current(c)&&c.agent===key);
  const person=people[member.role];
  return [person?.name||member.label,`<p>${text(person?.label||member.label)} · ${noun(events.length,'turno','turnos')}</p>
      ${person?`<button class="more" data-chat="${member.role}">Hablar con ${text(person.name)}</button>`:''}
      ${job?taskButton(job,true):''}${activity(events,Infinity)}`];
}

function showDetail(){
  const [heading,body]=detailContent(...detailStack.at(-1));
  $('#detail').innerHTML=`<h2 id="dialog-title">${text(heading)}</h2>${body}`;
  $('[data-return]').hidden=detailStack.length<2;
}
function openDetail(type,key){
  detailStack.push([type,key]);
  showDetail();
  if(!modal.open){
    if(!dialogue.active())visit.control('pause',true);
    modal.showModal();
  }
  modal.scrollTop=0;
  $('[data-close]').focus({preventScroll:true});
}
modal.addEventListener('close',()=>{
  detailStack=[];
  if(!dialogue.active()){
    visit.control('pause',false);
    visit.control('focus');
  }
});
document.addEventListener('click',e=>{
  if(e.target===modal && e.clientX>=0){
    const r=modal.getBoundingClientRect();
    if(e.clientX<r.left || e.clientX>r.right || e.clientY<r.top || e.clientY>r.bottom)modal.close();
  }
  const b=e.target.closest('button,a');
  if(!b)return;
  const d=b.dataset;
  if('close' in d || (b.tagName==='A'&&modal.open))modal.close();
  else if('return' in d){detailStack.pop();showDetail();modal.scrollTop=0}
  else if(d.open)openDetail(d.open);
  else if('save' in d)downloadBalance(data.weekly);
  else if(d.job)openDetail('job',d.job);
  else if(d.member)openDetail('member',d.member);
  else if(d.chat)dialogue.open(d.chat);
  else if('more' in d){
    const position=$('.desk')?.scrollTop;
    limit+=30;
    render();
    if(position)$('.desk').scrollTop=position;
  }
});
document.addEventListener('change',e=>{
  if(e.target.id==='department'){filter=e.target.value;limit=30;render();$('#department').focus()}
});
window.addEventListener('hashchange',()=>{
  if(modal.open)modal.close();
  dialogue.close();
  filter='';limit=30;
  render();
  main.focus({preventScroll:true});
  window.scrollTo(0,0);
});
const projectPicker=projectSelector();
let requesting=false, readVersion=0;
async function refresh(force=false){
  if(((requesting||document.hidden)&&force!==true) || projectPicker.switching)return;
  requesting=true;
  const version=++readVersion;
  const stale=()=>version!==readVersion||projectPicker.switching;
  try{
    const res=await fetch('/api/visit',{cache:'no-store'});
    if(stale())return;
    if(res.status===409&&force!==true){
      return refresh(true);
    }
    if(!res.ok)throw Error();
    const packet=await res.json();
    if(stale())return;
    const nextProject=res.headers.get('X-Ultra-Project');
    const changedProject=projectPicker.token && nextProject!==projectPicker.token;
    const path=nextProject && nextProject!==projectPicker.token
      ? (await projectRequest({},nextProject)).path : null;
    if(stale())return;
    const incoming=packet.office;
    if(incoming.version!==1 || !incoming.weekly)throw Error();
    const token=res.headers.get('X-Ultra-Dialog');
    if(changedProject || (data && data.project!==incoming.project)){
      if(modal.open)modal.close();
      dialogue.clear();
      filter='';limit=30;signature=null;
    }
    if(path)projectPicker.bind(nextProject,path);
    directorToken=res.headers.get('X-Ultra-Director');
    directorState=packet.director||null;
    const next=JSON.stringify({...incoming,weekly:{...incoming.weekly,as_of:null},token,people:packet.people,directorToken,directorState});
    chatToken=token;
    people=packet.people;
    const changed=next!==signature || !online;
    online=true;
    lastRead=clock.format(new Date(incoming.weekly.as_of));
    $('#dateline').dateTime=incoming.weekly.as_of;
    $('#dateline').textContent=calendar.format(new Date(incoming.weekly.as_of));
    data=incoming;
    if(changed){
      byJob=new Map(data.cards.map(c=>[c.key,c]));
      byRole=new Map(data.team.map(t=>[t.key,t]));
      render();
      signature=next;
    }
    $('#connection').textContent='Local';
    $('#connection').title='Última lectura local a las '+lastRead+' de Bogotá';
    $('#connection').classList.add('connected');
    projectPicker.ready();
  }catch{
    if(stale())return;
    const changed=online;
    online=false;
    $('#connection').textContent=lastRead?'Sin conexión · '+lastRead:'Sin conexión';
    $('#connection').classList.remove('connected');
    if(changed)render();
    if(!data)main.innerHTML=blank('No se pudo leer la oficina. Se volverá a intentar en unos segundos.');
  }finally{if(version===readVersion)requesting=false}
}
async function detectPlan(){
  try{
    const res=await fetch('/plano/index.html',{method:'HEAD'});
    if(res.ok){
      hasPlan=true;
      $('#explore').hidden=false;
      if(['plano','sala','visita'].includes(section()))render();
    }
  }catch{ /* El plano descargable es opcional. */ }
}
detectPlan();
refresh();
setInterval(refresh,5000);
document.addEventListener('visibilitychange',refresh);
