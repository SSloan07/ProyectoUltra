'use strict';

function durationLabel(minutes){
  const hours=Math.floor(minutes/60);
  return [hours?hours+' h':'',minutes%60?minutes%60+' min':''].filter(Boolean).join(' ');
}

// Solo una petición escrita por el usuario o el botón de Dirección abre el
// borrador. Las respuestas del chat y las actualizaciones nunca se interpretan.
function directorPanel(panel,speak,previousMessage){
  const find=selector=>panel.querySelector(selector);
  const root=find('#mandate'),opener=find('#mandate-open');
  const states={running:'En curso',paused:'En pausa',completed:'Finalizado',failed:'Falló',blocked:'Detenido'};
  const issues={
    plan:'El plan está listo. Revísalo y aprueba la edición en la aplicación de escritorio o la terminal.',
    permission:'Hay un permiso pendiente. Revísalo en la aplicación de escritorio o la terminal.',
    decision:'Necesito una aclaración. Consulta el informe y responde desde el escritorio o la terminal.',
    uncertain:'Se interrumpió una operación. Revisa los archivos y el registro antes de continuar.',
    time_limit:'Se cumplió el plazo. He detenido el trabajo.',
    turn_limit:'No quedan turnos suficientes para terminar y verificar otro intento.',
    stalled:'Dos revisiones seguidas sin avance. He detenido el trabajo para que revises el resultado.',
    review:'Hace falta revisar el registro. Consulta el detalle con ultra status . --all en tu proyecto.'
  };
  let page='',draft=null,confirmation=null,pending=false,lastState='';
  const live=()=>root.isConnected&&panel.open;
  const enabled=()=>online&&directorToken&&directorState;
  const intentFor=value=>directorToken?directorIntent(value):null;
  const label=job=>job.stopping?'Pausando…':states[job.status];
  const action=(key,caption,primary=false)=>`<button type="button" data-order="${key}" class="${primary?'press':'plain'}">${caption}</button>`;

  function back(){
    if(!page)return false;
    if(pending)return true;
    page='';draft=confirmation=null;
    root.hidden=true;
    root.replaceChildren();
    find('#reply').hidden=find('#thread').hidden=false;
    panel.scrollTop=0;
    if(!opener.hidden&&!find('#questions').hidden)opener.focus({preventScroll:true});
    else find('#reply textarea').focus({preventScroll:true});
    return true;
  }
  function show(next,title,content){
    const repaint=next==='status'&&page===next;
    const focused=repaint&&root.contains(document.activeElement)?document.activeElement.dataset.order:null;
    const scroll=repaint?root.scrollTop:0;
    page=next;
    find('#thread').hidden=find('#reply').hidden=true;
    root.hidden=false;
    root.innerHTML=`<div class="mandate-head">${action('back','← Conversación')}<span>Modo persistente</span></div>
      <h3 tabindex="-1">${title}</h3>
      ${projectPicker.path?`<div class="mandate-folder">
        <div><strong>Carpeta de trabajo</strong><button type="button" data-order="folder" aria-haspopup="dialog" aria-controls="project-picker">Cambiar carpeta</button></div>
        <bdi dir="ltr">${text(projectPicker.path)}</bdi>
      </div>`:''}
      ${content}<p role="status" class="order-error" hidden></p>`;
    panel.scrollTop=0;
    root.scrollTop=scroll;
    update();
    if(focused)root.querySelector(`[data-order="${focused}"]`)?.focus({preventScroll:true});
    if(!repaint||document.activeElement===document.body)root.querySelector('h3').focus({preventScroll:true});
  }
  function message(value){
    const output=root.querySelector('.order-error');
    output.textContent=value;
    output.hidden=!value;
    if(value)output.scrollIntoView({block:'nearest'});
  }
  function update(){
    const job=directorState?.current;
    opener.hidden=!directorToken||!directorState;
    opener.disabled=!enabled();
    const caption='Modo persistente'+(job?' · '+label(job):'');
    if(opener.firstChild.textContent!==caption+' ')opener.firstChild.textContent=caption+' ';
    if(!page)return;
    if(page==='status'&&!pending&&lastState!==JSON.stringify(directorState)){
      status();
      return;
    }
    for(const button of root.querySelectorAll('button,input,textarea')){
      button.disabled=pending||(button.dataset.order!=='back'&&button.dataset.order!=='edit'&&!enabled());
    }
    const start=root.querySelector('[data-order="start"]');
    const prepare=root.querySelector('#mandate-editor [type="submit"]');
    if(prepare&&!directorState?.can_start)prepare.disabled=true;
    if(start&&(!directorState?.can_start||confirmation.token!==directorToken))start.disabled=true;
    if(!enabled())message('Sin conexión con Dirección. El encargo no se enviará.');
    else if(prepare&&!pending&&prepare.disabled)message('Ya hay un encargo en curso en esta carpeta. Puedes cambiar de carpeta o esperar a que termine.');
    else if(start&&!pending&&start.disabled)message('Cambió la oficina. Vuelve a revisar el encargo.');
    else if(pending)message(page==='edit'?'Preparando el encargo…':'Consultando a Dirección…');
    else if(prepare&&prepare.dataset.busy)message('');
    if(prepare)prepare.dataset.busy=prepare.disabled?'yes':'';
  }
  function edit(copied=false){
    confirmation=null;
    show('edit','¿Qué quieres que consiga?',`
      <form id="mandate-editor">
        <label for="objective">${copied?'Objetivo · revisa tu mensaje':'Objetivo del encargo'}</label>
        <textarea id="objective" rows="4" required maxlength="1200" autocomplete="off" placeholder="Corrige el carrito y verifica que pasen las pruebas."></textarea>
        <div class="order-limits">
          <label>Plazo en minutos<input name="minutes" type="number" inputmode="numeric" required min="1" max="1440"></label>
          <label>Turnos de Codex<input name="turns" type="number" inputmode="numeric" required min="3" max="60"></label>
        </div>
        <p>Me detendré al verificar el resultado o alcanzar un límite. El plazo incluye las pausas.</p>
        <label class="plan-check"><input type="checkbox" name="plan"> Pedirme aprobación antes de editar</label>
        <div class="order-actions">${action('back','Cancelar')}<button type="submit" class="press">Revisar encargo</button></div>
      </form>`);
    const form=find('#mandate-editor');
    find('#objective').value=draft.objective;
    form.elements.minutes.value=draft.minutes;
    form.elements.turns.value=draft.max_turns;
    form.elements.plan.checked=draft.plan;
    if(!pending)find('#objective').focus({preventScroll:true});
  }
  function review(order,token){
    confirmation={ticket:order.ticket,token};
    show('review','¿Doy la orden?',`
      ${projectPicker.path?'':`<p class="order-project">Proyecto · ${text(order.project)}</p>`}
      <blockquote>${text(order.objective)}</blockquote>
      <dl class="order-lines">
        <div><dt>Plazo máximo</dt><dd>${durationLabel(order.minutes)}</dd></div>
        <div><dt>Turnos de Codex</dt><dd>Hasta ${order.max_turns}</dd></div>
        <div><dt>Edición</dt><dd>${order.plan?'Previa aprobación':'Autorizada al activar'}</dd></div>
      </dl>
      <p>${order.plan?'Aprueba el plan en la aplicación o la terminal antes de editar.':'Podremos editar archivos de este proyecto.'} Cada turno usa cuota de Codex. Los permisos especiales se piden aparte.</p>
      <p>Seguiremos si cierras la pestaña. Si se interrumpe el proceso, intentaré retomarlo al abrir la oficina.</p>
      <div class="order-actions">${action('edit','Ajustar')}${action('start','Activar modo persistente',true)}</div>`);
    speak('¿Doy la orden? Revisa el objetivo y los límites antes de activar el modo persistente.');
  }
  function status(){
    const job=directorState?.current;
    lastState=JSON.stringify(directorState);
    const canStart=directorState?.can_start;
    const title=job?label(job):canStart?'Sin encargo persistente':'Hay otro encargo en curso';
    const note=job?(issues[job.attention]||(
      job.stopping?'Estoy cerrando el turno actual.':
      job.status==='completed'?'El equipo terminó y la revisión aprobó el resultado.':
      job.status==='paused'?'El plazo sigue corriendo mientras el trabajo está en pausa.':
      'Puedes cerrar la pestaña. Seguiremos trabajando mientras tu computador esté encendido.')):
      (canStart?'Dime qué quieres conseguir para empezar.':'Espera a que finalice antes de activar el modo persistente.');
    const control=job?.can_pause?action('pause','Pausar encargo',true):
      job?.can_resume?action('resume','Reanudar encargo',true):'';
    show('status',title,`
      ${job?`<p class="order-project">${text(job.title)}</p>
        <dl class="order-lines">
          ${job.role?`<div><dt>${job.status==='running'?'En turno':'Pendiente'}</dt><dd>${text(job.role)}</dd></div>`:''}
          <div><dt>Turnos de Codex</dt><dd>${job.used} de ${job.max_turns}</dd></div>
          <div><dt>Plazo · Bogotá</dt><dd>${date(job.deadline*1000)}</dd></div>
          ${job.cycle>1?`<div><dt>Ronda</dt><dd>${job.cycle}</dd></div>`:''}
          ${job.restarts?`<div><dt>Recuperaciones</dt><dd>${job.restarts}</dd></div>`:''}
        </dl>`:''}
      <p>${text(note)}</p>
      <div class="order-actions">${canStart?action('new','Nuevo encargo',!control):''}${control}</div>`);
  }
  async function send(actionName,params){
    if(!enabled()||pending)return;
    const token=directorToken;
    pending=true;
    update();
    try{
      const response=await fetch('/api/director',{
        method:'POST',headers:{'Content-Type':'application/json','X-Ultra-Director':token},
        body:JSON.stringify({role:'director',action:actionName,...params}),
        signal:AbortSignal.timeout(15000)
      });
      if(!response.ok)throw Error(String(response.status));
      const value=await response.json();
      if(token!==directorToken)throw Error('403');
      pending=false;
      if(actionName==='prepare'){
        if(live())review(value,token);
      }else{
        directorState=value;
        draft=confirmation=null;
        if(live()){
          status();
          speak(actionName==='pause'?'He solicitado la pausa.':'He dado la orden al equipo.');
        }
        refresh();
      }
    }catch(error){
      pending=false;
      if(live()){
        if(actionName==='start')edit();
        update();
        message(({
          400:'Revisa el objetivo y los límites indicados.',
          403:'La sesión ha cambiado. Vuelve a entrar en Dirección.',
          409:'La orden caducó o cambió el encargo. Comprueba el estado antes de continuar.'
        })[error.message]||'No pude confirmar el resultado. Comprueba el estado del encargo. No he repetido la orden.');
      }
      refresh();
    }
  }
  function open(intent=null){
    if(!enabled()||(!intent&&directorState.current)||!directorState.can_start){
      status();
      return;
    }
    const copied=intent?.fromConversation?(intent.objective||previousMessage()):'';
    draft={...directorState.defaults,objective:copied||intent?.objective||'',plan:false};
    if(intent?.minutes!=null)draft.minutes=intent.minutes;
    edit(!!copied);
    if(draft.minutes>1440)message('El plazo máximo es de 24 horas. Ajusta los minutos antes de continuar.');
    else if(copied)speak('Revisa tu mensaje y ajusta el objetivo antes de dar la orden.');
    else if(draft.objective)send('prepare',draft);
    else speak('¿Qué quieres que consiga?');
  }
  function fromChat(value){
    open({fromConversation:true,objective:value});
  }
  function restore(saved){
    if(saved.draft){
      draft=saved.draft;
      edit();
    }else status();
  }
  function readDraft(){
    const fields=find('#mandate-editor').elements;
    return {objective:find('#objective').value,minutes:fields.minutes.value,
      max_turns:fields.turns.value,plan:fields.plan.checked};
  }
  function handle(question,remote){
    if(!directorToken)return false;
    const intent=intentFor(question);
    if(intent){open(intent);return true}
    if(!remote&&/\bmodo\s+persistente\b/iu.test(question)){
      status();
      return true;
    }
    return false;
  }
  root.addEventListener('submit',event=>{
    event.preventDefault();
    if(page!=='edit'||pending)return;
    const values=readDraft();
    draft={...values,objective:values.objective.trim(),minutes:Number(values.minutes),
      max_turns:Number(values.max_turns)};
    if(!draft.objective){message('Indícame un objetivo concreto.');return}
    send('prepare',draft);
  });
  root.addEventListener('click',event=>{
    const button=event.target.closest('[data-order]');
    if(!button||button.disabled||pending)return;
    const key=button.dataset.order;
    if(key==='back')back();
    else if(key==='folder'){
      const saved=page==='edit'?readDraft():page==='review'?draft:null;
      projectPicker.open(button,{draft:saved});
    }
    else if(key==='edit')edit();
    else if(key==='new')open({});
    else if(key==='start'&&confirmation?.token===directorToken)send('start',{ticket:confirmation.ticket});
    else if((key==='pause'||key==='resume')&&directorState.current)send(key,{ref:directorState.current.ref});
  });
  return {open,fromChat,handle,intentFor,update,back,restore};
}

if(typeof module!=='undefined')module.exports={durationLabel};
