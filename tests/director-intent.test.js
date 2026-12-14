'use strict';

const {test}=require('node:test');
const assert=require('node:assert/strict');
const {readFileSync}=require('node:fs');
const {runInNewContext}=require('node:vm');
const {directorIntent}=require('../ultra/web/director-intent.js');
const {durationLabel}=require('../ultra/web/director.js');

test('la confirmación muestra el plazo exacto del borrador',()=>{
  for(const [minutes,label] of [[1,'1 min'],[60,'1 h'],[90,'1 h 30 min'],[1440,'24 h']]){
    assert.equal(durationLabel(minutes),label);
  }
});

test('interpreta los dos formatos de activación solicitados',()=>{
  assert.deepEqual(directorIntent('Rafael, activa el modo persistente durante dos horas para mejorar las pruebas'),
    {objective:'mejorar las pruebas',minutes:120});
  assert.deepEqual(directorIntent('modo persistente: corrige el carrito'),
    {objective:'corrige el carrito',minutes:null});
});

test('una referencia al encargo abre un borrador editable sin exigir una frase técnica',()=>{
  for(const [text,minutes] of [
    ['Inicia este encargo',null],
    ['¡Rafael, inicia este encargo!',null],
    ['Director, empieza con la tarea, por favor',null],
    ['Inicia el encargo en modo persistente durante dos horas',120],
    ['Ejecuta esa tarea por media hora',30],
    ['Arranca este trabajo por 15 min',15]
  ])assert.deepEqual(directorIntent(text),{objective:'',minutes,fromConversation:true},text);
});

test('un objetivo explícito o nuevo no arrastra la charla anterior',()=>{
  for(const [text,objective,minutes] of [
    ['Inicia un encargo','',null],
    ['Inicia un encargo nuevo','',null],
    ['Prepara una nueva tarea','',null],
    ['Inicia este encargo: añade el selector de carpeta','añade el selector de carpeta',null],
    ['Rafael, comienza la tarea por una hora para verificar el botón','verificar el botón',60],
  ])assert.deepEqual(directorIntent(text),{objective,minutes},text);
});

test('mencionar, negar o preguntar por un encargo no prepara órdenes',()=>{
  for(const text of [
    '¿Por qué no inicia el encargo?', 'Inicia este encargo?', 'Iniciar este encargo usa cuota',
    'No inicies este encargo', 'Inicia este encargo: mejor no lo actives',
    'El director dice «Inicia este encargo»', 'Inicia el encargo cuando vuelva',
    'Inicia este encargo durante cero horas', 'Cómo inicia este trabajo',
    'Inicia el encargo anterior en otra carpeta'
  ])assert.equal(directorIntent(text),null,text);
});

test('interpreta órdenes con «en» y duraciones sin conjunción',()=>{
  for(const [text,objective,minutes] of [
    ['Rafael, ponte en modo persistente para revisar el carrito','revisar el carrito',null],
    ['Trabaja en modo persistente por 30 minutos para mejorar las pruebas','mejorar las pruebas',30],
    ['Director, activa el modo persistente durante 1h 30min para revisar','revisar',90],
  ])assert.deepEqual(directorIntent(text),{objective,minutes},text);
});

test('admite una activación sin objetivo o sin duración',()=>{
  for(const [text,minutes] of [
    ['Activa el modo persistente',null],
    ['Activa el modo persistente, por favor',null],
    ['Modo persistente',null],
    ['Rafael, activa modo persistente durante una hora.',60],
    ['Inicia el modo persistente por 45 minutos',45],
    ['Habilita el modo persistente durante un minuto',1],
    ['Activa el modo persistente durante media hora',30],
    ['Activa el modo persistente durante cuarenta y cinco minutos',45],
    ['Activa el modo persistente 2h',120],
  ])assert.deepEqual(directorIntent(text),{objective:'',minutes},text);
});

test('interpreta numerales comunes y horas y media sin alterar el objetivo',()=>{
  for(const [text,minutes] of [
    ['Activa el modo persistente durante veinticinco minutos para revisar',25],
    ['Activa el modo persistente durante una hora y media para revisar',90],
    ['Activa el modo persistente durante una hora y treinta minutos para revisar',90],
    ['Director general, activa el modo persistente para revisar por 2 horas y 5 min',125],
    ['modo persistente durante 1 hora y 15 minutos: revisar',75],
    ['Activa modo persistente para revisar durante dos horas y media',150],
    ['Activar el modo persistente por veintidós minutos para revisar',22],
    ['Inicia modo persistente durante ochenta y cinco minutos para revisar',85],
  ])assert.deepEqual(directorIntent(text),{objective:'revisar',minutes},text);
});

test('conserva el texto original del objetivo y sus cifras',()=>{
  for(const [text,objective,minutes] of [
    ['RAFAEL, ACTIVA EL MODO PERSISTENTE POR 3 HORAS: Revisa la API v2.','Revisa la API v2.',180],
    ['Activa el modo persistente para corregir 12 errores durante quince minutos','corregir 12 errores',15],
    ['modo persistente: reduce el tiempo de espera a 20 minutos','reduce el tiempo de espera a 20 minutos',null],
    ['Activa modo persistente durante 30 min para Revisar Áreas, IVA y envío.','Revisar Áreas, IVA y envío.',30],
    ['Por favor, activa el modo persistente para revisar el carrito','revisar el carrito',null],
    ['Rafael Ocampo, quiero que actives el modo persistente y revises el carrito','revises el carrito',null],
    ['Quiero activar el modo persistente por una hora para reparar la API','reparar la API',60],
    ['Quiero que trabajes en modo persistente para comprobar el pago','comprobar el pago',null],
  ])assert.deepEqual(directorIntent(text),{objective,minutes},text);
});

test('descarta preguntas, negaciones, menciones y duraciones inválidas',()=>{
  for(const text of [null,undefined,42,'','   ','Hola Rafael','Corrige el carrito',
    '¿Puedes activar el modo persistente?', 'Activa el modo persistente?',
    'Rafael, ¿activa el modo persistente durante dos horas?',
    'Rafael, no te pongas en modo persistente para revisar el carrito',
    'No trabajes en modo persistente por 30 minutos para mejorar las pruebas',
    'Director, activa el modo persistente durante 1h 30min: mejor no lo actives',
    'Rafael, ¿ponte en modo persistente para revisar el carrito?',
    'Trabaja en modo persistente por 30 minutos para mejorar las pruebas?',
    '¿Director, activa el modo persistente durante 1h 30min para revisar?',
    'Activa el modo persistente durante 1h 60min para revisar',
    'No actives el modo persistente','Rafael, no actives el modo persistente',
    'Nunca actives el modo persistente','Desactiva el modo persistente',
    'modo persistente: no lo actives','El modo persistente está activo',
    'modo persistente disponible','Explícame cómo activar el modo persistente',
    'Activar el modo persistente consume recursos',
    'Activar el modo persistente durante dos horas consume recursos',
    'Modo persistente: todavía no lo actives',
    'Modo persistente: por ahora no lo actives',
    'Activa el modo persistente durante una hora y sesenta minutos para revisar',
    'Iniciar el modo persistente requiere tiempo',
    'Modo persistente. Está disponible',
    'Modo persistente: ya no lo actives',
    'Modo persistente: desactiva el modo persistente',
    'Activa modo persistente durante una hora: mejor no lo actives',
    'Activa el modo persistente durante cero horas',
    'Activa el modo persistente por 0 minutos',
  ])assert.equal(directorIntent(text),null,String(text));
});

test('funciona como script clásico sin DOM, red ni ejecución del objetivo',()=>{
  const context={};
  const source=readFileSync(require.resolve('../ultra/web/director-intent.js'),'utf8');
  runInNewContext(source,context);
  assert.equal(typeof context.directorIntent,'function');
  const text='modo persistente: globalThis.ejecutado = true';
  const expected={objective:'globalThis.ejecutado = true',minutes:null};
  assert.deepEqual({...context.directorIntent(text)},expected);
  assert.deepEqual({...context.directorIntent(text)},expected);
  assert.deepEqual(Object.keys(context),['directorIntent']);
});
