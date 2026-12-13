'use strict';

// La hoja es autónoma. Solo admite cifras y fechas del corte público.
function weeklySheet(week) {
  const zone = 'America/Bogota';
  const calendar = new Intl.DateTimeFormat('es-CO', {
    timeZone:zone, day:'numeric', month:'short', year:'numeric'
  });
  const hour = new Intl.DateTimeFormat('es-CO',{
    timeZone:zone, hour:'2-digit', minute:'2-digit', hourCycle:'h23'
  });
  const cut = new Date(week.as_of);
  const dates = calendar.formatRange(new Date(week.start),cut).replace(' a ', ' – ').replaceAll(' de ', ' ');
  const num = n => Number.isFinite(n) ? n.toLocaleString('es-CO') : 'N/D';
  const ratio = r => r.percent == null ? 'N/D' : num(r.percent)+' %';
  const pending = num(week.pending_decisions);
  const rows = [
    ['Entregas',num(week.deliveries)],
    ['A la primera',ratio(week.first_approval)],
    ['Autonomía',ratio(week.autonomy)]
  ];
  const serif = "Baskerville,Georgia,'Liberation Serif',serif";
  const brass = '#8e642c';
  const ink = '#0e3228';
  const rules = [0,1,2].map(i=>`<path d="M66 ${86+i*7}H159M561 ${86+i*7}H654"/>`).join('');
  return `<svg xmlns="http://www.w3.org/2000/svg" width="1440" height="1296" viewBox="0 0 720 648" role="img" aria-labelledby="label">
  <title id="label">ProyectoUltra. Balance del ${dates}. Por decidir, ${pending}. ${rows.map(r=>r.join(', ')).join('. ')}.</title>
  <defs>
    <filter id="grain" x="0" y="0" width="100%" height="100%">
      <feTurbulence type="fractalNoise" baseFrequency=".45 .62" numOctaves="3" seed="26"/>
      <feColorMatrix values="0 0 0 0 .24  0 0 0 0 .11  0 0 0 0 .04  .11 .11 0 0 -.09"/>
    </filter>
  </defs>
  <path fill="#f8efd7" d="M0 0H720V648H0Z"/>
  <path fill="none" filter="url(#grain)" d="M0 0H720V648H0Z"/>
  <g fill="none" stroke="${brass}" stroke-width="2">
    <path stroke-width="4" d="M18 18H702V630H18Z"/>
    <path d="M29 52H52V29H668V52H691V596H668V619H52V596H29Z"/>
    <path d="M29 29H42V42H29ZM678 29H691V42H678ZM29 606H42V619H29ZM678 606H691V619H678Z"/>
    ${rules}
    <path d="M66 417H654M66 486H654M66 550H654M66 557H654"/>
  </g>
  <g text-anchor="middle" fill="${ink}" font-family="${serif}">
    <text x="363" y="104" font-size="30" font-weight="bold" letter-spacing="5">PROYECTOULTRA</text>
    <text x="360" y="181" font-size="71" letter-spacing="-2">Balance semanal</text>
    <text x="360" y="229" font-size="35" font-style="italic" fill="#64461c">${dates}</text>
  </g>
  <path fill="${ink}" d="M58 260H662V340H58Z"/>
  <g font-family="${serif}" font-size="44">
    <text x="80" y="315" fill="#fff6df">Por decidir</text>
    <text x="638" y="317" fill="#ffe3a3" font-weight="bold" text-anchor="end" font-size="53">${pending}</text>
    ${rows.map(([title,value],i)=>`<g transform="translate(0 ${397+68*i})" fill="${ink}">
      <text x="80" y="-3">${title}</text>
      <text x="638" y="-3" text-anchor="end" font-weight="bold">${value}</text>
    </g>`).join('')}
  </g>
  <text x="360" y="592" font-family="${serif}" text-anchor="middle" font-style="italic" font-size="31" fill="#63481e">Corte de las ${hour.format(cut)} · Bogotá</text>
</svg>`;
}

function downloadBalance(week) {
  const svg = new Blob([weeklySheet(week)],{type:'image/svg+xml;charset=utf-8'});
  const source = URL.createObjectURL(svg);
  const save = (url,ext) => {
    const link = document.createElement('a');
    link.download='ProyectoUltra-'+week.start.slice(0,10)+'.'+ext;
    link.href=url;
    link.click();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  };
  const img = new Image();
  img.onerror = () => save(source,'svg');
  img.onload = () => {
    const canvas = document.createElement('canvas');
    canvas.width=img.naturalWidth;
    canvas.height=img.naturalHeight;
    try {
      canvas.getContext('2d').drawImage(img,0,0);
      canvas.toBlob(png=>{
        if (!png) return save(source,'svg');
        URL.revokeObjectURL(source);
        save(URL.createObjectURL(png),'png');
      });
    } catch {
      save(source,'svg');
    }
  };
  img.src=source;
}
