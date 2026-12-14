'use strict';

// Interpreta una petición local sin ejecutar ni enviar el objetivo.
function directorIntent(text){
  if(typeof text!=='string'||/[¿?]/.test(text))return null;
  const input=text.trim().replace(/^¡\s*/u,'').replace(/,?\s+por\s+favor[.!]?$/iu,'')
    .replace(/^(?:rafael(?:\s+ocampo)?|director(?:\s+general)?)[,:]?\s+/iu,'')
    .replace(/^por\s+favor[, ]+/iu,'');
  const order=input.match(/^(?:inicia|empieza|comienza|arranca|ejecuta|lanza|prepara|crea)\s+(?:con\s+)?(este|ese|el|un|esta|esa|la|una)\s+(?:nuev[oa]\s+)?(?:encargo|trabajo|tarea)(?:\s+nuev[oa])?(?:\s+en\s+modo\s+persistente)?\b/iu);
  const command=order||input.match(/^(?:(activa|activar|inicia|iniciar|habilita|habilitar|enciende|pon|(?:ponte|trabaja)\s+en|quiero\s+(?:activar|que\s+(?:actives|inicies|trabajes\s+en)))\s+(?:el\s+)?)?modo\s+persistente\b/iu);
  if(!command)return null;

  let rest=input.slice(command[0].length).trim();
  // Las menciones sin verbo y los infinitivos requieren una orden delimitada.
  const needsDelimiter=!!order||!command[1]||/r$/iu.test(command[1]);
  if(/^[.!]$/u.test(rest))rest='';
  const negative=/^(?:(?:ya|ahora|mejor|todav[ií]a|a[uú]n|por\s+ahora)\s+)*(?:no|nunca|jamás|tampoco|sin\s+activar|desactiva|desactivar)\b/iu;
  if(negative.test(rest))return null;

  const numbers={un:1,una:1,uno:1,dos:2,tres:3,cuatro:4,cinco:5,seis:6,
    siete:7,ocho:8,nueve:9,diez:10,once:11,doce:12,trece:13,catorce:14,
    quince:15,dieciseis:16,diecisiete:17,dieciocho:18,diecinueve:19,
    veinte:20,veintiun:21,veintiuno:21,veintiuna:21,veintidos:22,veintitres:23,
    veinticuatro:24,veinticinco:25,veintiseis:26,veintisiete:27,veintiocho:28,
    veintinueve:29,treinta:30,cuarenta:40,cincuenta:50,sesenta:60,
    setenta:70,ochenta:80,noventa:90,cien:100};
  const quantity='(\\d+|[a-záéíóú]+(?:\\s+y\\s+[a-záéíóú]+)?)';
  const mins='(?:minutos?|mins?)\\b';
  const duration=quantity+'\\s*(?:(horas?|h)\\b(?:\\s+(?:y\\s+(media)\\b|(?:y\\s+)?'+quantity+'\\s*'+mins+'))?|'+mins+')';
  const leading=new RegExp('^[:,]?\\s*(?:(?:durante|por)\\s+)?'+duration,'iu');
  const trailing=new RegExp('(?:,?\\s+)(?:durante|por)\\s+'+duration+'[.!]?$','iu');
  function parseNumber(value){
    const number=value.normalize('NFD').replace(/\p{M}/gu,'').toLowerCase();
    const parts=number.split(/\s+y\s+/u);
    let amount=/^\d+$/u.test(number)?Number(number):numbers[parts[0]];
    if(parts.length===2){
      const units=numbers[parts[1]];
      if(!(amount>=30&&amount%10===0&&units>=1&&units<=9))return null;
      amount+=units;
    }
    return Number.isSafeInteger(amount)&&amount>0?amount:null;
  }
  const match=rest.match(leading)||rest.match(trailing);
  let minutes=null;
  if(match){
    const half=match[2]&&/^media$/iu.test(match[1]);
    const amount=half?0.5:parseNumber(match[1]);
    const extra=match[4]?parseNumber(match[4]):match[3]?30:0;
    if(!amount||extra===null||extra>=60||(half&&extra))return null;
    minutes=amount*(match[2]?60:1)+extra;
    if(!Number.isSafeInteger(minutes))return null;
    rest=(rest.slice(0,match.index)+rest.slice(match.index+match[0].length)).trim();
    if(/^[.!]$/u.test(rest))rest='';
  }
  if(needsDelimiter&&rest&&!/^(?:[:,\-]|para\s+)/iu.test(rest))return null;
  rest=rest.replace(/^[:,\-]\s*/u,'');
  if(/^(?:durante|por)\b/iu.test(rest))return null;
  const objective=rest.replace(/^(?:para|y)\s+/iu,'').trim();
  if(negative.test(objective))return null;
  if(order&&!objective&&!/^una?$/iu.test(order[1])&&!/\bnuev[oa]\b/iu.test(order[0])){
    return {objective,minutes,fromConversation:true};
  }
  return {objective,minutes};
}

if(typeof module!=='undefined')module.exports={directorIntent};
