'use strict';

// La ruta completa se obtiene por un canal local separado. No forma parte del
// informe público, el chat, las URL ni el almacenamiento del navegador.
async function projectRequest(payload,token){
  const response=await fetch('/api/project',{
    method:'POST',headers:{'Content-Type':'application/json','X-Ultra-Project':token},
    body:JSON.stringify(payload),signal:AbortSignal.timeout(15000)
  });
  if(response.status===403||response.status===409)throw Error('Cambió la carpeta en otra pestaña. Actualizando la oficina…');
  if(response.status===400)throw Error('No puedo abrir esa carpeta. Comprueba la ruta completa y los permisos de lectura.');
  if(!response.ok)throw Error('No se pudo consultar la carpeta. Vuelve a intentarlo.');
  return {...await response.json(),token:response.headers.get('X-Ultra-Project')};
}

function projectSelector(){
  const picker=$('#project-picker'),input=$('#project-input'),folders=$('#project-folders');
  const status=$('#project-status'),up=$('#project-up'),apply=$('#project-apply');
  const current=$('#project-current'),bar=$('#project-path');
  let token=null,path='',parent=null,reading=0,switching=false,verified='';
  let opener=null,returnTo=null,pending=null;

  function message(value,error=false){
    status.classList.toggle('important',error);
    status.textContent=value;
    input.setAttribute('aria-invalid',String(error));
  }
  function bind(nextToken,nextPath){
    if(picker.open)picker.close();
    token=nextToken;
    path=nextPath;
    const split=path.lastIndexOf('/')+1;
    const parentLabel=document.createElement('span');
    const prefix=document.createElement('bdi');
    prefix.dir='ltr';
    prefix.textContent=path.slice(0,split);
    parentLabel.append(prefix);
    const label=document.createElement('strong');
    label.textContent=path.slice(split);
    bar.replaceChildren(parentLabel,label);
    bar.title=path;
    $('#project-bar').hidden=false;
  }
  function ready(){
    if(!pending)return;
    const destination=pending;
    pending=null;
    // Solo recuperar un borrador si esta pestaña eligió la carpeta y la
    // respuesta de la oficina aún pertenece a esa misma selección.
    if(destination.token===token&&destination.director){
      dialogue.open('director',false,destination.director);
    }
  }
  function reset(){
    reading++;
    parent=null;
    verified='';
    folders.replaceChildren();
    up.disabled=true;
    apply.disabled=!input.value||input.value===path;
    current.disabled=input.value===path;
    message('');
  }
  function folderButton(folder){
    const button=document.createElement('button');
    button.type='button';
    button.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><use href="#folder-shape"/></svg><bdi dir="ltr"></bdi>'+chevron;
    button.querySelector('bdi').textContent=folder.slice(folder.lastIndexOf('/')+1);
    if(folder===path){
      const mark=document.createElement('small');
      mark.textContent='Actual';
      button.insertBefore(mark,button.lastElementChild);
    }
    button.addEventListener('click',()=>browse(folder));
    return button;
  }
  async function browse(value,focusList=true){
    if(switching||!value)return false;
    input.value=value;
    reset();
    const request=reading;
    apply.disabled=true;
    message('Leyendo carpetas…');
    try{
      const result=await projectRequest({browse:value},token);
      if(request!==reading||!picker.open)return false;
      input.value=result.path;
      input.scrollLeft=input.scrollWidth;
      parent=result.parent;
      up.disabled=!parent;
      current.disabled=result.path===path;
      const options=result.folders.map(folderButton);
      folders.replaceChildren(...options);
      folders.scrollTop=0;
      if(!options.length){
        const empty=document.createElement('p');
        empty.textContent='No hay subcarpetas visibles.';
        folders.append(empty);
      }
      verified=result.selectable?result.path:'';
      apply.disabled=!verified||verified===path;
      message(!verified?'Abre una carpeta de proyecto para continuar.':
        (verified===path?'Actual · ':'Destino · ')+result.path);
      if(focusList)(options[0]||(!apply.disabled?apply:input)).focus();
      return true;
    }catch(error){
      if(request!==reading||!picker.open)return false;
      message(error instanceof TypeError||error.name==='TimeoutError'?'No se pudo leer la carpeta. Vuelve a intentarlo.':error.message,true);
      input.focus();
      refresh();
      return false;
    }
  }
  function open(source,director=null){
    if(!token||switching||picker.open)return;
    opener=source;
    returnTo=director;
    $('#project-help').textContent=director?.draft
      ?'Se conservará tu borrador para revisarlo en la nueva carpeta. El cambio se aplica a todas las pestañas.'
      :'Cambiarás la carpeta en todas las pestañas. Los encargos en curso seguirán en su proyecto.';
    visit.control('pause',true);
    picker.showModal();
    browse(path,false);
    input.select();
  }
  $('#project-open').addEventListener('click',e=>open(e.currentTarget));
  $('#project-form').addEventListener('submit',event=>{
    event.preventDefault();
    browse(input.value);
  });
  input.addEventListener('input',reset);
  up.addEventListener('click',()=>browse(parent));
  current.addEventListener('click',()=>browse(path));
  folders.addEventListener('keydown',event=>{
    const target=event.target.closest('button');
    if(!target)return;
    const next={ArrowDown:target.nextElementSibling,ArrowUp:target.previousElementSibling,
      Home:folders.firstElementChild,End:folders.lastElementChild}[event.key];
    if(next){event.preventDefault();next.focus()}
  });
  for(const id of ['#project-cancel','#project-close'])$(id).addEventListener('click',()=>picker.close());
  picker.addEventListener('cancel',event=>{if(switching)event.preventDefault()});
  picker.addEventListener('close',()=>{
    reset();
    visit.control('pause',false);
    if(opener?.isConnected)opener.focus({preventScroll:true});
    else if(!dialogue.active())$('#project-open').focus({preventScroll:true});
    opener=returnTo=null;
  });
  apply.addEventListener('click',async()=>{
    if(switching||!input.reportValidity())return;
    if(input.value!==verified){
      const value=input.value;
      if(!await browse(value,false)||apply.disabled)return;
      if(verified!==value){
        message('La ruta lleva a '+verified+'. Confirma si quieres usar esta carpeta.');
        apply.focus();
        return;
      }
    }
    if(!verified||verified===path||switching)return;
    switching=true;
    reading++;
    const controls=Array.from($('#project-form').elements).filter(control=>!control.disabled);
    controls.forEach(control=>control.disabled=true);
    message('Cambiando de carpeta…');
    try{
      const result=await projectRequest({path:verified},token);
      pending={token:result.token,director:returnTo};
      picker.close();
      // Una confirmación anterior nunca se puede usar en el nuevo proyecto.
      online=false;
      directorToken=chatToken=null;
      dialogue.clear();
    }catch(error){
      message(error instanceof TypeError||error.name==='TimeoutError'?'No se pudo confirmar el cambio. Revisa la carpeta actual antes de continuar.':error.message,true);
    }finally{
      switching=false;
      controls.forEach(control=>control.disabled=false);
      if(picker.open)input.focus();
      refresh(true);
    }
  });
  return {open,bind,ready,get path(){return path},get token(){return token},get switching(){return switching}};
}
