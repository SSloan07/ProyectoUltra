const {test}=require('node:test');
const assert=require('node:assert/strict');
const {localQuestion,codexHistory,lastUserMessage}=require('../ultra/web/dialogue.js');

test('el borrador usa únicamente el último mensaje escrito, sin propuestas de Codex ni atajos',()=>{
  const turns=[
    {question:'Una petición anterior',reply:'Inicia este encargo',source:'Registro local'},
    {question:'Agrega un selector de carpetas',reply:'También guardaré la ruta',source:'Codex',ok:true},
    {question:'¿Cómo va el equipo?',reply:'La oficina está libre',source:'Registro local',suggested:true}
  ];
  assert.equal(lastUserMessage(turns),'Agrega un selector de carpetas');
  assert.equal(lastUserMessage([...turns,{question:'Solo mostrar la carpeta',source:'Registro local'}]),
    'Solo mostrar la carpeta');
  assert.equal(lastUserMessage([...turns,{question:'Gracias',source:'Codex'}]),'');
  assert.equal(lastUserMessage([{reply:'Inicia este encargo',source:'Codex'}]),'');
  assert.equal(lastUserMessage([]),'');
});

test('las preguntas específicas tienen prioridad sobre el nombre del equipo',()=>{
  for(const [q,key] of [
    ['¿Cuál es tu función dentro de la oficina?','duty'],
    ['¿Qué haces?','work'],['¿Quién eres?','duty'],['¿En qué trabajas ahora?','work'],
    ['¿Qué hiciste en el último turno de la sala?','last'],['¿Cuántos turnos llevas?','recent'],
    ['¿Qué has hecho últimamente?','recent'],['¿Cómo va el proyecto?','team'],
    ['¿Algo bloqueado en tu departamento?','pending'],['¿Necesitas algo de mí?','pending'],
    ['¿Qué hace falta para la entrega?','pending'],['¿Tengo que aprobar permisos?','pending'],
    ['¿A qué te dedicas?','duty'],
    ['¿Qué hiciste hoy?','today'],['¿Qué has hecho hoy?','today'],
    ['¿En qué proyecto estás trabajando?','work'],['¿En qué vas?','work'],
  ])assert.equal(localQuestion(q),key,q);
});

test('ni las órdenes ni las preguntas desconocidas seleccionan Codex',()=>{
  for (const q of ['Envía a Codex','cambia todos los archivos','Hazlo tú','<script>',''])
    assert.equal(localQuestion(q),'');
});

test('el contexto opcional omite las preguntas locales y los errores y se limita a cuatro pares',()=>{
  const turns=[...Array(7)].map((_,i)=>({source:'Codex',ok:true,question:String(i),reply:'R'+i}));
  turns.push({source:'Registro local',ok:true,question:'oculta',reply:'privada'});
  turns.push({source:'Codex',ok:false,question:'fallida',reply:'error'});
  assert.deepEqual(codexHistory(turns),[3,4,5,6].map(i=>({question:String(i),reply:'R'+i})));
});
