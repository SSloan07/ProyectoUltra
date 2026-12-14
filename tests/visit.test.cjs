const {test}=require('node:test');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');

// Ejecuta el puente que se copia a la exportación, sin arrancar WebGL ni Codex.
function link(){
  const origin='http://127.0.0.1:8765';
  const listeners={}, messages=[], commands=[];
  const window={innerWidth:1280,innerHeight:638,devicePixelRatio:2,
    addEventListener:(name,callback)=>{listeners[name]=callback}};
  const parent={postMessage:(data,to)=>{
    assert.equal(to,origin);
    messages.push({...data});
  }};
  const canvas={setAttribute(){},getAttribute(){return 'Plano'},focus(){}};
  const nodes={'#config':{textContent:'{}'},'#status':{remove(){}},'#canvas':canvas,'#stick':{addEventListener(){}}};
  const document={querySelector:key=>nodes[key],querySelectorAll:()=>[],
    body:{classList:{add(){},remove(){}},dataset:{}}};
  class Engine {
    static getMissingFeatures(){return []}
    startGame(){return Promise.resolve()}
  }
  const script=fs.readFileSync(require.resolve('../godot/shell/bridge.js'),'utf8');
  vm.runInNewContext(script,{document,window,parent,location:{origin},Engine});
  const frame=window.office;
  frame.ready((command,value)=>commands.push([command,value]));
  const send=(data,override={})=>listeners.message({source:parent,origin,data,...override});
  return {frame,send,commands,messages,canvas,resize:(width,height)=>{
    window.innerWidth=width;
    window.innerHeight=height;
    listeners.resize();
  }};
}

const visit={type:'ultra-visit',id:'direccion',crew:[{role:'director',model:26}]};

test('cambiar la calidad conserva la misma sala y no vuelve a abrir el diálogo',()=>{
  const {send,commands,messages}=link();
  for(const quality of ['auto','save','detail'])send({...visit,quality});
  assert.deepEqual(commands.map(([name,body])=>[name,JSON.parse(body).quality]),
    [['visit','auto'],['visit','save'],['visit','detail']]);
  assert.deepEqual(messages,[{type:'ultra-ready'},{type:'ultra-entered',room:'direccion'}]);
});

test('se descartan ajustes desconocidos, datos incompletos y mensajes de otras ventanas',()=>{
  const {send,commands}=link();
  send({...visit,quality:'ultra'});
  send({...visit,quality:'__proto__'});
  send({...visit,quality:['save']});
  send({...visit,crew:[null]});
  send(visit,{origin:'https://example.org'});
  send(visit,{source:{}});
  assert.deepEqual(commands,[]);
  send(visit);
  assert.equal(commands[0][0],'visit');
});

test('el lienzo 3D respeta la densidad, el presupuesto y los cambios de tamaño',()=>{
  const {canvas,resize,send}=link();
  const size=()=>[canvas.width,canvas.height];
  assert.deepEqual(size(),[1280,638]);
  send({...visit,quality:'detail'});
  assert.ok(canvas.width>1280 && canvas.width*canvas.height<2402500);
  resize(390,340);
  assert.deepEqual(size(),[780,680]);
  send({...visit,quality:'save'});
  assert.deepEqual(size(),[390,340]);
  resize(1920,1080);
  assert.ok(canvas.width*canvas.height<481000);
  assert.ok(Math.abs(canvas.width/canvas.height-16/9)<.003);
  resize(0,0);
  assert.ok(canvas.width>0 && canvas.height>0);
  resize(1280,638);
  send({type:'ultra-active',room:''});
  assert.deepEqual(size(),[1280,638]);
});

test('la medición local se limita al recorrido y deja de enviarse en el plano',()=>{
  const {frame,send,commands,messages}=link();
  frame.video(42,800,600);
  send(visit);
  frame.video(32,1280,720);
  send({type:'ultra-active',room:''});
  frame.video(40,960,540);
  assert.deepEqual(messages.filter(event=>event.type==='ultra-video'),
    [{type:'ultra-video',fps:32,width:1280,height:720}]);
  assert.deepEqual(commands.map(([name])=>name),['visit','map','active']);
});

test('la escala automática persiste al actualizar el equipo y se restablece al salir',()=>{
  const {canvas,resize,send,frame}=link();
  send(visit);
  frame.resolution(.8);
  assert.equal(canvas.width,1024);
  send({...visit,active:'director'});
  assert.equal(canvas.width,1024);
  resize(390,320);
  assert.equal(canvas.width,390);
  resize(1280,638);
  frame.resolution(.7);
  assert.ok(canvas.width*canvas.height>=479000);
  send({type:'ultra-active',room:''});
  assert.equal(canvas.width,1280);
});

test('el primer plano vacío se monta una sola vez aunque no haya turno activo',()=>{
  const {commands,send}=link();
  send({type:'ultra-active',room:''});
  send({type:'ultra-active',room:''});
  assert.deepEqual(commands,[['active','']]);
});
