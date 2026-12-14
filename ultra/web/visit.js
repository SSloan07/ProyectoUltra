'use strict';

// El puente del plano solo conoce roles, modelos y el turno real. Los textos y
// el permiso de consulta permanecen en la página principal.
const visit = (() => {
  let room='', ready=false, hint='', previous='', menu='', entered=false;
  let quality='auto';
  const presets={
    auto:['Automática','Ajusta la resolución 3D según la fluidez del recorrido.'],
    save:['Ahorro','Limita la escena a 30 FPS y reduce los efectos.'],
    detail:['Detalle','Mantiene los efectos y prioriza la nitidez de la escena.']
  };
  const frame=()=>document.querySelector('#plan');
  const send=message=>frame()?.contentWindow?.postMessage(message,location.origin);
  const control=(command,value='')=>send({type:'ultra-control',command,value});
  const motion=matchMedia('(prefers-reduced-motion: reduce)');
  const compact=matchMedia('(any-pointer: coarse)');
  const floor=()=>Object.keys(departments);
  const objects={
    door:['Ver el plano','Directorio de salas'],
    board:['Leer el tablón','Encargos del departamento'],
    clock:['Ver el balance','Esta semana en la oficina']
  };
  const present=id=>!!room && data?.team.some(t=>t.role===id && t.department===room) && Object.hasOwn(people,id);
  const roster=()=>data.team.filter(t=>t.department===room && people[t.role]).sort((a,b)=>
    Number(b.role===room||b.role==='director')-Number(a.role===room||a.role==='director') ||
    people[a.role].model-people[b.role].model);
  function sync(){
    if(!ready||!frame())return;
    const worker=online && data.cards.find(c=>c.active);
    if(!room){
      send({type:'ultra-active',room:rooms.includes(worker?.department)?worker.department:''});
      return;
    }
    const crew=roster().map(t=>({role:t.role,model:people[t.role].model}));
    send({type:'ultra-visit',id:room,crew,quality,reduced:motion.matches,
      active:online?byRole.get(activeIn(room)?.agent)?.role||'':''});
  }
  function mark(role){
    const button=$('#talk-action');
    if(!button)return;
    hint=role;
    const who=present(role) && data.team.find(t=>t.role===role);
    button.hidden=!who && !Object.hasOwn(objects,role);
    if(button.hidden)return;
    const [subject,subtitle]=who?['Hablar con '+people[role].name.split(' ')[0],people[role].label]:objects[role];
    button.innerHTML=`<kbd>E</kbd><span>${text(subject)}<small>${text(subtitle)}</small></span>${chevron}`;
  }
  function interact(id){
    if(!entered||!room||menu||dialogue.active()||modal.open||document.querySelector('#project-picker[open]'))return;
    if(id==='door')location.hash='plano';
    else if(id==='board')openDetail('board',room);
    else if(id==='clock')openDetail('week');
    else if(present(id))dialogue.open(id);
  }
  function selectMap(id){
    const link=$('#plan-link');
    if(!link||room)return;
    link.hidden=!rooms.includes(id);
    if(link.hidden)return;
    link.href='#visita/'+id;
    const active=online && activeIn(id);
    const detail=active?'En turno · '+roleName(active.agent):noun(eventsFor(id).length,'turno','turnos');
    link.innerHTML=`<span>Entrar en ${name(id)}<small>${detail}</small></span>${arrow}`;
  }
  function hideMenu(focus=false){
    menu='';
    const list=$('#walk-menu');
    if(!list)return;
    list.hidden=true;
    list.replaceChildren();
    document.querySelectorAll('#walk [aria-expanded]').forEach(el=>el.setAttribute('aria-expanded','false'));
    if(room&&!document.querySelector('#project-picker[open]'))control('pause',false);
    if(focus)control('focus');
  }
  function toggleMenu(which){
    if(menu===which){hideMenu(true);return}
    hideMenu();
    menu=which;
    control('pause',true);
    const list=$('#walk-menu');
    const opener=$('#walk [data-menu="'+menu+'"]');
    opener?.setAttribute('aria-expanded','true');
    list.hidden=false;
    if(menu==='rooms') {
      list.innerHTML=floor().map((id,i)=>`<a href="#visita/${id}" ${room===id?'aria-current="location"':''}>
        <small>${String(i+1).padStart(2,'0')}</small> ${name(id)} ${chevron}</a>`).join('')+
        `<a href="#plano">Ver plano general ${arrow}</a>`;
    } else if(menu==='crew'){
      list.innerHTML=roster().map(t=>`<button data-person="${t.role}">
        <span>${text(people[t.role].name)}<small>${text(people[t.role].label)}${online&&people[t.role].active?' · En turno':''}</small></span>${chevron}</button>`).join('')+
        `<a href="#sala/${room}">Historial del equipo ${arrow}</a>`;
    } else {
      list.innerHTML=`<div class="guide"><div class="video-heading">
        <strong>Calidad gráfica</strong><span id="video-stats"></span></div>
        <div role="group" aria-label="Calidad gráfica" class="quality">
          ${Object.entries(presets).map(([id,[title]])=>`<button data-quality="${id}" aria-pressed="${quality===id}">${title}</button>`).join('')}
        </div>
        <small id="quality-note" aria-live="polite">${presets[quality][1]}</small>
        <strong>Cómo recorrer la oficina</strong>
        <p>Arrastra para mirar. Camina con WASD o con el mando táctil. Las flechas también permiten girar y avanzar.</p>
        <p>Toca a una persona o apunta y pulsa E. En Equipo puedes elegir a cualquiera.</p>
        <p>El reloj abre el balance semanal. El tablón de la pared derecha muestra los encargos de la sala.</p>
        <p>Pulsa Inicio para volver a la entrada y M para abrir el plano.</p>
        <button data-walk="reset">Volver a la entrada ${arrow}</button>
        <a href="https://godotengine.org/license/" target="_blank" rel="noopener noreferrer">Godot Engine · Licencia MIT ${arrow}</a></div>`;
    }
    list.querySelector('a,button')?.focus({preventScroll:true});
  }
  function tools(){
    const area=$('#walk');
    area.innerHTML=`
      <div class="corners">
        <div class="walk-choices">
          <button data-menu="rooms" aria-expanded="false" aria-controls="walk-menu">
          <span class="numeral">${String(floor().indexOf(room)+1).padStart(2,'0')}</span>
          <span>${name(room)}</span>${chevron}</button>
          <button data-menu="crew" aria-expanded="false" aria-controls="walk-menu">Equipo</button>
        </div>
        <div class="walk-choices">
          <a href="#plano" title="Ver el plano de la oficina"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2zM9 3v16m6-14v16"/></svg> Plano</a>
          <button data-menu="help" aria-label="Controles de la visita" aria-expanded="false" aria-controls="walk-menu">?</button>
          <button data-walk="expand" aria-label="Ocultar o mostrar la cabecera" aria-pressed="${document.body.classList.contains('wide')}">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M8 4H4v4m12-4h4v4M4 16v4h4m8 0h4v-4"/></svg>
          </button>
        </div>
      </div>
      <div id="walk-menu" hidden></div>
      <div class="sight" aria-hidden="true"></div>
      <button id="talk-action" hidden></button>
      <div class="keyguide" aria-hidden="true">${compact.matches?'Arrastra para mirar · Toca a una persona':'WASD para caminar　·　Arrastra para mirar　·　Clic para hablar'}</div>`;
    area.hidden=false;
  }
  function render(view){
    const id=location.hash.split('/')[1];
    const next=view==='plano'?'':floor().includes(id)?id:'planificacion';
    const fresh=!frame();
    if(fresh){
      main.innerHTML=`<div id="tour"><iframe id="plan" title="Oficina 3D" src="plano/index.html"></iframe>
        <a id="plan-link" aria-live="polite" hidden></a><section id="walk" aria-label="Recorrido" hidden></section>
        <a id="fallback" class="enter-room" hidden>Ver el equipo sin 3D ${arrow}</a></div>`;
      ready=false;
    }
    document.body.classList.add('touring');
    if(fresh || room!==next){
      hideMenu();
      room=next; entered=false; hint='';
      $('#plan-link').hidden=true;
      $('#walk').hidden=true;
      if(room){
        previous=room;
        $('#explore').href='#visita/'+room;
        frame().title='Recorrido por '+name(room);
        tools();
        $('#walk').classList.add('loading');
      }else{
        frame().title='Plano de los seis departamentos';
        document.body.classList.remove('wide');
        if(previous) selectMap(previous);
      }
      $('#fallback').href=linkTo(room||previous||'planificacion');
    }
    if(entered)mark(hint);
    sync();
  }
  function stop(){
    if(!frame())return;
    room=''; hint=''; menu=''; ready=false; entered=false;
    document.body.classList.remove('touring','wide','in-person');
  }
  window.addEventListener('message',event=>{
    if(!frame()||event.origin!==location.origin||event.source!==frame().contentWindow||!event.data)return;
    const msg=event.data;
    switch(msg.type){
      case 'ultra-ready': ready=true;sync();break;
      case 'ultra-room': selectMap(msg.room);break;
      case 'ultra-hint': if(room)mark(msg.role);break;
      case 'ultra-video': {
        const stats=$('#video-stats');
        if(stats && menu==='help' && [msg.fps,msg.width,msg.height].every(n=>Number.isFinite(n)&&n>0&&n<65536))
          stats.textContent=`${Math.round(msg.fps)} FPS · ${msg.width} × ${msg.height}`;
        break;
      }
      case 'ultra-entered':
        if(room===msg.room){entered=true;$('#walk').classList.remove('loading')}
        break;
      case 'ultra-talk':
        if(present(msg.role)&&!menu&&!dialogue.active()&&!modal.open&&!document.querySelector('#project-picker[open]'))dialogue.open(msg.role,true);
        else if(!dialogue.active())control('dismiss');
        break;
      case 'ultra-inspect':
        if(Object.hasOwn(objects,msg.object))interact(msg.object);
        break;
      case 'ultra-exit':
        if(room&&!dialogue.active()&&!document.querySelector('#project-picker[open]'))location.hash='plano';
        break;
      case 'ultra-unavailable':
        $('#walk').hidden=true;
        $('#fallback').hidden=false;
        break;
    }
  });
  document.addEventListener('click',event=>{
    if(!room || !frame())return;
    const target=event.target.closest('button,a');
    if(target?.dataset.menu){toggleMenu(target.dataset.menu);return}
    const preset=target?.dataset.quality;
    if(preset && Object.hasOwn(presets,preset)){
      quality=preset;
      document.querySelectorAll('#walk-menu [data-quality]').forEach(button=>
        button.setAttribute('aria-pressed',String(button.dataset.quality===quality)));
      $('#quality-note').textContent=presets[quality][1];
      sync();
      return;
    }
    if(menu)hideMenu(!target);
    if(!target)return;
    if(target.dataset.person)dialogue.open(target.dataset.person);
    if(target.id==='talk-action')interact(hint);
    if(target.dataset.walk==='reset')control('reset');
    if(target.dataset.walk==='expand'){
      const wide=document.body.classList.toggle('wide');
      target.setAttribute('aria-pressed',String(wide));
      control('focus');
    }
  });
  document.addEventListener('keydown',event=>{
    if(!room||!frame()||document.querySelector('dialog[open]'))return;
    if(event.key==='Escape' && menu)hideMenu(true);
    if(event.key==='Escape' && !menu && !event.defaultPrevented)control('focus');
    if(event.key.toLowerCase()==='e'&&!event.repeat&&!event.ctrlKey&&!event.metaKey)interact(hint);
  });
  motion.addEventListener('change',sync);
  return {render,stop,control,hasPerson:id=>entered&&present(id)};
})();
