'use strict';

// Las preguntas locales se resuelven en la pestaña. Una frase desconocida
// nunca se reenvía a Codex, ni siquiera si el servicio está disponible.
function localQuestion(value){
  const words=value.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
  if(/bloque|pendient|atasc|espera|permis|aprob|necesita|falta|decisi|ayud|impide|intervencion mia/.test(words))return 'pending';
  if(/\b(funcion|funciones|oficio|rol|cargo|encargas|dedicas|especialidad|responsabilidades)\b|quien eres|para que sirves/.test(words))return 'duty';
  if(/\bhoy\b/.test(words)&&/hiciste|terminaste|hecho|complet|trabajaste|cuantos turnos|entregaste|avanzaste/.test(words))return 'today';
  if(/reciente|historial|ultim[ao]s|cuantos turnos|intervenciones|que has hecho|en que has trabajado/.test(words))return 'recent';
  if(/ultimo|ultima|hiciste|hizo|terminaste|correcci|entregaste|acabaste|resultado/.test(words))return 'last';
  if(/trabajas|estas trabajando|en que vas/.test(words))return 'work';
  if(/sala|departamento|equipo|oficina|proyecto|vamos|companeros|cuantos encargos/.test(words))return 'team';
  if(/trabaj|haces|haciendo|ahora|estado|turno|ocupad|avance|como va|actividad|tarea|progreso|encargo/.test(words))return 'work';
  if(/^(hola|buenas|buenos dias|saludos)\b/.test(words))return 'duty';
  return '';
}

function codexHistory(turns){
  return turns.filter(t=>t.source==='Codex'&&t.ok).slice(-4)
    .map(t=>({question:t.question,reply:t.reply}));
}

// Solo reutilizar texto escrito por la persona en este diálogo. Las respuestas,
// los atajos del menú y los mensajes de otros personajes no son objetivos.
function lastUserMessage(turns){
  const value=turns.findLast(turn=>!turn.suggested&&turn.question)?.question.trim()||'';
  if(/^[¡¿]?(?:hola|gracias|ok|vale|listo|sí|no|c[oó]mo va(?:mos)?)[.!?\s]*$/iu.test(value))return '';
  return value;
}

if(typeof module!=='undefined')module.exports={localQuestion,codexHistory,lastUserMessage};

const dialogue=typeof document==='undefined'?null:(()=>{
  const panel=document.querySelector('#conversation');
  const entries=new Map();
  const find=selector=>panel.querySelector(selector);
  const prompts={
    work:'¿En qué trabajas ahora?',recent:'¿Qué has hecho últimamente?',
    pending:'¿Necesitas algo de mí?',team:'¿Cómo va el equipo?',duty:'¿Cuál es tu función?'
  };
  let role='',remote=false,request=null,orders=null;
  const active=()=>panel.open;
  const log=()=>entries.get(role)||[];
  function updateForm(){
    if(!active())return;
    const enabled=!!chatToken&&online;
    const input=find('#reply textarea');
    const submit=find('[data-send]');
    const ask=find('[data-mode="codex"]');
    ask.disabled=!enabled;
    ask.title=!online?'Sin conexión con la oficina':chatToken?'':'Codex está desactivado en esta oficina';
    find('[data-mode="local"]').setAttribute('aria-pressed',String(!remote));
    ask.setAttribute('aria-pressed',String(remote));
    find('#questions').hidden=remote;
    find('#notice').hidden=!remote;
    input.placeholder=remote?'Escribe un mensaje para Codex…':orders&&directorToken?
      'Activa el modo persistente para…':'Pregunta por mi trabajo…';
    const order=orders?.intentFor(input.value);
    submit.textContent=order?(order.fromConversation?'Preparar encargo':'Revisar encargo'):remote?'Enviar a Codex':'Preguntar';
    submit.disabled=!input.value.trim()||(remote&&(!enabled||!!request))||!!(order&&!online);
    find('#erase').disabled=log().length===0 || request?.role===role;
    find('#busy').hidden=!remote||!request;
    find('#busy').textContent=request?.role===role?'Codex está respondiendo…':'Hay una consulta en curso en la oficina.';
    orders?.update();
    if(orders){
      const shortcut=find('#mandate-chat');
      shortcut.hidden=!remote||!directorToken||!directorState||!!order;
      shortcut.disabled=!online||!!request;
      shortcut.firstChild.textContent=directorState?.can_start?'Preparar encargo ':'Ver encargo en curso ';
    }
  }
  function refresh(){
    if(!active())return;
    const person=people[role];
    if(!person){close();return}
    const live=find('#duty');
    live.textContent=!online?'Sin conexión · Última lectura local':
      (person.active?'En turno':'Disponible')+' · '+noun(person.turns,'turno registrado','turnos registrados');
    const intro=find('#introduction');
    intro.textContent=person.answers.work+' '+(person.turns?person.answers.last:person.answers.duty);
    const agent=data.team.find(t=>t.role===role);
    const activeJob=data.cards.find(c=>c.active&&c.agent===agent.key);
    const lastJob=data.activity.find(event=>event.agent===agent.key);
    const job=find('#speaker-job');
    job.hidden=!activeJob&&!lastJob;
    if(!job.hidden){
      job.dataset.job=activeJob?.key||lastJob.job;
      job.textContent=activeJob?'Ver encargo en curso':'Ver último encargo';
    }
    updateForm();
  }
  function display(){
    if(!active())return;
    const thread=find('#thread');
    const content=find('#answers');
    content.replaceChildren();
    for(const entry of log()){
      const item=document.createElement('div');
      const question=document.createElement('strong');
      question.textContent=entry.question;
      const source=document.createElement('small');
      source.textContent=entry.source;
      const reply=document.createElement('p');
      reply.textContent=entry.reply;
      item.append(question,source,reply);
      content.append(item);
    }
    const last=content.lastElementChild;
    thread.scrollTop=last?last.getBoundingClientRect().top-thread.getBoundingClientRect().top+thread.scrollTop:0;
    updateForm();
  }
  function speak(reply){
    if(document.body.classList.contains('in-person'))visit.control('answer',Math.min(5.4,reply.length/31));
  }
  function append(id,item){
    const messages=entries.get(id);
    if(!messages)return;
    messages.push(item);
    if(messages.length>40)messages.shift();
    if(role===id&&active()){
      display();
      speak(item.reply);
    }
  }
  function answer(question,category,suggested=false){
    const person=people[role];
    let reply=person.answers[category];
    if(category==='work'&&!person.active)reply+=' '+person.answers.last;
    if(!reply)reply='Puedo contarte qué hago, mi último turno, cómo va el equipo o qué falta por decidir.'+
      (chatToken&&online?' Si quieres ampliar la conversación, elige Codex.':'');
    if(!online)reply='Según la última lectura guardada en esta pestaña, '+reply[0].toLowerCase()+reply.slice(1);
    append(role,{question,reply,source:'Registro local',suggested});
  }
  async function askCodex(question){
    if(!remote||!chatToken||!online||request)return;
    const id=role;
    const conversation=entries.get(id);
    const history=codexHistory(conversation);
    request={role:id};
    updateForm();
    let reply='',ok=false;
    try{
      const response=await fetch('/api/dialogue',{
        method:'POST',headers:{'Content-Type':'application/json','X-Ultra-Dialog':chatToken},
        body:JSON.stringify({role:id,question,history}),signal:AbortSignal.timeout(100000)
      });
      if(response.ok){
        const item=await response.json();
        if(typeof item.reply!=='string'||!item.reply.trim())throw Error();
        reply=item.reply; ok=true;
      }else{
        reply=({
          403:'La sesión ha cambiado o Codex está desactivado. Actualiza la oficina.',
          429:'Hay otra consulta en curso. Inténtalo cuando termine.',
          502:'Codex no pudo responder. Comprueba la instalación y la sesión con codex login status.',
          504:'Codex superó el tiempo de espera. No he repetido la consulta.'
        })[response.status]||'No se pudo completar la consulta en esta oficina.';
      }
    }catch{
      reply='No recibí la respuesta de Codex. No he repetido el envío.';
    }finally{
      request=null;
      if(entries.get(id)===conversation)append(id,{question,reply,source:'Codex',ok});
      updateForm();
    }
  }
  function open(id,fromScene=false,savedOrder=null){
    const person=people[id];
    const agent=data.team.find(t=>t.role===id);
    if(!person||!agent||active())return;
    role=id; remote=false;
    if(!entries.has(id))entries.set(id,[]);
    const inRoom=visit.hasPerson(id);
    document.body.classList.toggle('in-person',inRoom);
    if(inRoom&&!fromScene)visit.control('talk',id);
    panel.innerHTML=`
      <div class="letterhead">
        <div class="sender"><span>${text(name(agent.department))}</span>
          <button data-end aria-label="Cerrar conversación" autofocus>×</button>
        </div>
        <h2 id="speaker">${text(person.name)}</h2>
        <p>${text(person.label)}</p>
        <small id="duty"></small>
      </div>
      <div id="thread" tabindex="0" role="log" aria-label="Conversación" aria-live="polite" aria-relevant="additions">
        <p id="introduction"></p><button id="speaker-job" hidden></button><div id="answers"></div>
      </div>
      <div id="reply">
        <div class="source">
          <button data-mode="local" aria-pressed="true">Oficina local</button>
          <button data-mode="codex" aria-pressed="false">Conversar con Codex</button>
        </div>
        <div id="questions">
          ${id==='director'?`<button id="mandate-open" type="button" hidden>Modo persistente ${chevron}</button>`:''}
          ${(id==='director'&&directorToken?['pending','team']:['recent','pending','team','duty']).map(k=>`<button data-ask="${k}">${prompts[k]}${chevron}</button>`).join('')}
        </div>
        <p id="notice" hidden>${id==='director'&&directorToken?
          'El chat es de solo lectura. Codex usa cuota y recibe tu mensaje, el resumen y hasta cuatro intercambios. Para trabajar, escribe «Inicia este encargo».':
          'Cada envío usa tu cuota de Codex. Incluye tu mensaje, el resumen público del personaje y hasta cuatro intercambios previos con Codex. Sin archivos ni ediciones.'}</p>
        ${id==='director'?`<button id="mandate-chat" type="button" hidden>Preparar encargo ${chevron}</button>`:''}
        <small id="busy" role="status" hidden></small>
        <form>
          <textarea rows="2" maxlength="1200" aria-label="Tu pregunta" autocomplete="off" spellcheck="true" required></textarea>
          <div class="actions"><button type="button" id="erase">Borrar charla</button>
            <button type="submit" data-send disabled>Preguntar</button></div>
        </form>
      </div>
      ${id==='director'?'<section id="mandate" aria-label="Modo persistente" hidden></section>':''}`;
    if(id==='director')orders=directorPanel(panel,speak,()=>lastUserMessage(log()));
    panel.showModal();
    refresh();
    display();
    if(savedOrder&&orders&&directorToken)orders.restore(savedOrder);
  }
  function close(){
    if(!active())return;
    panel.close();
    if(document.body.classList.contains('in-person')){
      document.body.classList.remove('in-person');
      visit.control('dismiss');
    }
    orders=null;role='';remote=false;
    panel.replaceChildren();
  }
  function clear(){close();entries.clear()}
  panel.addEventListener('cancel',e=>{e.preventDefault();if(!orders?.back())close()});
  panel.addEventListener('click',event=>{
    if(event.target===panel){
      const r=panel.getBoundingClientRect();
      if(event.clientX<r.left||event.clientX>r.right||event.clientY<r.top||event.clientY>r.bottom)close();
      return;
    }
    const b=event.target.closest('button');
    if(!b||b.disabled)return;
    if(b.hasAttribute('data-end'))close();
    else if(b.id==='mandate-open')orders?.open();
    else if(b.id==='mandate-chat')orders?.fromChat(find('#reply textarea').value.trim());
    else if(b.dataset.mode){
      remote=b.dataset.mode==='codex';
      updateForm();
      find('#reply textarea').focus({preventScroll:true});
    }else if(b.dataset.ask){
      const category=b.dataset.ask;
      answer(prompts[category],category,true);
    }else if(b.id==='erase'){
      entries.set(role,[]);
      find('#reply textarea').value='';
      display();
    }
  });
  panel.addEventListener('input',event=>{if(event.target.closest('#reply'))updateForm()});
  panel.addEventListener('submit',event=>{
    event.preventDefault();
    if(!event.target.closest('#reply'))return;
    const input=find('#reply textarea');
    const question=input.value.trim();
    if(!question||find('[data-send]').disabled)return;
    input.value='';
    if(orders?.handle(question,remote)){updateForm();return}
    if(remote)askCodex(question);
    else answer(question,localQuestion(question));
    updateForm();
    input.focus({preventScroll:true});
  });
  panel.addEventListener('keydown',event=>{
    if(event.target.matches('#reply textarea')&&event.key==='Enter'&&!event.shiftKey&&!event.isComposing&&
      (!remote||orders?.intentFor(event.target.value))){
      event.preventDefault();
      find('#reply form').requestSubmit();
    }
  });
  return {active,open,close,clear,refresh};
})();
