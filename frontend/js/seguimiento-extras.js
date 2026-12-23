// Archivos adjuntos y avisos en el celular
const listaAdjuntos = (lista) => lista.map((a) => `<span class="btn-group btn-group-sm me-1 mt-1"><button class="btn btn-outline-secondary" data-adj="${a.id}"><i class="bi bi-${a.tipo.startsWith('image/') ? 'image' : 'paperclip'}"></i> ${esc(a.nombre)}</button>${admin() ? `<button class="btn btn-outline-secondary" data-borrar="adjuntos/${a.id}" title="Borrar"><i class="bi bi-x"></i></button>` : ''}</span>`).join('');

// El archivo va directo a S3 con un permiso temporal que da el backend
async function subirAdjunto(archivo, de) {
  const r = await api.post('/seguimiento/adjuntos', { ...de, nombre: archivo.name, tipo: archivo.type, tamano: archivo.size });
  const datos = new FormData();
  Object.entries(r.campos).forEach(([k, v]) => datos.append(k, v));
  datos.append('file', archivo);
  const res = await fetch(r.url, { method: 'POST', body: datos });
  if (!res.ok) throw new Error(`No se pudo subir "${archivo.name}"`);
  await api.post(`/seguimiento/adjuntos/${r.id}/listo`);
}

async function subirVarios(archivos, de) {
  const fallas = [];
  for (const a of archivos) {
    try { await subirAdjunto(a, de); } catch (e) { fallas.push(`${a.name}: ${e.message}`); }
  }
  if (fallas.length) throw new Error(`Lo demás se guardó. No se pudo adjuntar: ${fallas.join(' · ')}`);
}

const contenidoArchivos = () => `<div class="card border-0 shadow-sm p-2">${OPC.adjuntos
  ? '<label class="small text-muted mb-1" for="ar-input">Formulario del proyecto, informes, fotos (hasta 10 MB cada uno)</label><input type="file" class="form-control form-control-sm mb-1" id="ar-input" multiple accept="image/*,.pdf,.docx,.xlsx"><div class="mb-2"><button type="button" class="btn btn-sm btn-outline-secondary" data-pegar="ar-input"><i class="bi bi-clipboard"></i> Pegar captura</button> <span class="small text-muted">o Ctrl+V / ⌘V</span></div>'
  : vacio('Los adjuntos todavía no están configurados.')}<div>${listaAdjuntos(FICHA.adjuntos) || vacio('Sin archivos.')}</div></div>`;

const abrirAdjunto = (id) => abrirEnlace(`/seguimiento/adjuntos/${id}`);

// Pide el link temporal de un archivo y lo abre
async function abrirEnlace(ruta) {
  const ventana = window.open('', '_blank');  // se abre ya, para que el celular no la bloquee
  await intentar(async () => {
    const { url } = await api.get(ruta);
    if (ventana) { ventana.opener = null; ventana.location = url; } else window.location = url;
  });
}

const aBytes = (b64) => Uint8Array.from(atob((b64 + '='.repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));

// El botón muestra si este teléfono o computadora ya tiene los avisos activados
function botonAvisos(activos) {
  document.querySelectorAll('.btn-avisos').forEach((b) => {
    b.innerHTML = `<i class="bi bi-bell${activos ? '-fill' : ''}"></i> ${activos ? 'Avisos activados' : 'Activar avisos'}`;
    b.classList.toggle('btn-success', activos);
    b.classList.toggle('btn-outline-secondary', !activos);
    b.title = activos ? 'Tocá para mandar un aviso de prueba' : '';
  });
}

async function guardarSuscripcion(sub) {
  const j = sub.toJSON();
  await api.post('/seguimiento/push', { endpoint: j.endpoint, p256dh: j.keys.p256dh, auth: j.keys.auth });
}

// Al abrir la página. Vuelve a registrar el teléfono a nombre de quien ingresó
async function revisarAvisos() {
  try {
    if (!('serviceWorker' in navigator) || !('PushManager' in window) || Notification.permission !== 'granted') return;
    const registro = await navigator.serviceWorker.getRegistration('/');
    const sub = await registro?.pushManager.getSubscription();
    if (!sub || String(new Uint8Array(sub.options.applicationServerKey)) !== String(aBytes(OPC.clave_push))) return;
    await guardarSuscripcion(sub);
    botonAvisos(true);
  } catch { /* queda como "Activar avisos" */ }
}

async function activarAvisos() {
  await intentar(async () => {
    if (!('serviceWorker' in navigator) || !('PushManager' in window)) {
      throw new Error('Este navegador no permite avisos. En iPhone: abrí CORApp en Safari, tocá Compartir → "Agregar a inicio", entrá desde ese ícono y volvé a tocar "Activar avisos".');
    }
    await navigator.serviceWorker.register('/sw.js');
    const registro = await navigator.serviceWorker.ready;
    if (await Notification.requestPermission() !== 'granted') throw new Error('No se dio permiso para los avisos. Se puede cambiar en los ajustes del navegador.');
    const clave = aBytes(OPC.clave_push);
    let sub = await registro.pushManager.getSubscription();
    if (sub && String(new Uint8Array(sub.options.applicationServerKey)) !== String(clave)) { await sub.unsubscribe(); sub = null; }
    sub = sub || await registro.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: clave });
    await guardarSuscripcion(sub);
    botonAvisos(true);
    const r = await api.post('/seguimiento/push/prueba');
    alert(r.enviados ? 'Avisos activados: te tiene que llegar uno de prueba.' : 'Quedaron activados, pero el aviso de prueba no salió.');
  });
}

document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-adj]');
  if (t) { e.preventDefault(); abrirAdjunto(Number(t.dataset.adj)); }
});

document.addEventListener('change', (e) => {
  if (e.target.id !== 'ar-input' || !e.target.files.length) return;
  intentar(async () => {
    try { await subirVarios([...e.target.files], { proyecto_id: FICHA.resumen.id }); } finally { await refrescar(); }
  });
});

// ===== Pegar capturas sin guardarlas antes =====
const comoCaptura = (blob, n) => {
  const sello = new Date().toLocaleString('sv').replace(/\D/g, '').slice(0, 14);
  return new File([blob], `captura-${sello}${n ? '-' + n : ''}.${blob.type.split('/')[1] || 'png'}`, { type: blob.type });
};

function mostrarElegidos() {
  $('a-lista').innerHTML = [...$('a-archivos').files].map((f) => `<span class="badge text-bg-light border me-1">${esc(f.name)}</span>`).join('');
}

function recibirCapturas(destino, imagenes) {
  if (destino === 'ar-input') {
    intentar(async () => {
      try { await subirVarios(imagenes, { proyecto_id: FICHA.resumen.id }); } finally { await refrescar(); }
    });
    return;
  }
  const todos = new DataTransfer();
  [...$('a-archivos').files, ...imagenes].forEach((f) => todos.items.add(f));
  $('a-archivos').files = todos.files;
  mostrarElegidos();
}

document.addEventListener('paste', (e) => {
  if (!OPC?.adjuntos) return;
  const imagenes = [...(e.clipboardData?.items || [])].filter((i) => i.kind === 'file' && i.type.startsWith('image/'))
    .map((i, n) => comoCaptura(i.getAsFile(), n));
  const destino = $('modal-act').classList.contains('show') ? 'a-archivos' : $('ar-input') && !$('vista-ficha').classList.contains('hidden') && !document.querySelector('.modal.show') ? 'ar-input' : null;
  if (!imagenes.length || !destino) return;
  e.preventDefault();
  recibirCapturas(destino, imagenes);
});

document.addEventListener('click', async (e) => {
  const t = e.target.closest('[data-pegar]');
  if (!t) return;
  e.preventDefault();
  try {
    const imagenes = [];
    for (const item of await navigator.clipboard.read()) {
      const tipo = item.types.find((x) => x.startsWith('image/'));
      if (tipo) imagenes.push(comoCaptura(await item.getType(tipo), imagenes.length));
    }
    if (!imagenes.length) throw new Error('vacio');
    recibirCapturas(t.dataset.pegar, imagenes);
  } catch {
    alert('No encontré una imagen copiada. Copiá la captura y volvé a tocar "Pegar captura", o elegí el archivo.');
  }
});

document.addEventListener('change', (e) => { if (e.target.id === 'a-archivos') mostrarElegidos(); });

// ===== Mails de los ATL =====
let listaAtl = [];

async function abrirATL() {
  $('form-atl').reset();
  $('atl-error').classList.add('hidden');
  $('atl-ok').textContent = '';
  $('atl-lista').innerHTML = vacio('Cargando…');
  modal('modal-atl').show();
  await intentar(cargarATL);
}

async function cargarATL() {
  const r = await api.get('/seguimiento/atl');
  listaAtl = r.atl;
  $('atl-lista').innerHTML = r.atl.map((a) => `<div class="border-bottom py-2" data-atl="${a.id}" data-busca="${esc(`${a.emaus} ${a.nombre}`.toLowerCase())}">
      <div class="small"><b>${esc(a.emaus)}</b> · ${esc(a.nombre)}${a.mail ? ` <span class="text-warning-emphasis">· todavía ingresa con ${esc(a.ingreso)}: al guardar pasa a ingresar con este (vacialo si no querés)</span>` : ''}</div>
      <div class="row g-1"><div class="col-sm-8"><input type="email" class="form-control form-control-sm atl-mail" value="${esc(a.mail || a.ingreso)}" placeholder="Mail del ATL" maxlength="200" aria-label="Mail de ${esc(a.nombre)}"></div>
      <div class="col-sm-4"><input type="tel" class="form-control form-control-sm atl-tel" value="${esc(a.telefono || '')}" placeholder="Teléfono" maxlength="30" aria-label="Teléfono de ${esc(a.nombre)}"></div></div></div>`).join('')
    + (r.sin_atl.length ? `<div class="small text-muted mt-2">Emaúses sin ATL cargado: ${esc(r.sin_atl.join(', '))}. Se dan de alta en Admin.</div>` : '');
}

async function guardarATL(e) {
  e.preventDefault();
  $('atl-error').classList.add('hidden');
  const boton = e.submitter;
  boton.disabled = true;
  let cambios = 0;
  const errores = [];
  for (const a of listaAtl) {
    const fila = document.querySelector(`[data-atl="${a.id}"]`);
    const mail = fila.querySelector('.atl-mail').value.trim(), telefono = fila.querySelector('.atl-tel').value.trim();
    if (!a.mail && mail === a.ingreso && telefono === (a.telefono || '')) continue;
    try {
      await api.put(`/seguimiento/atl/${a.id}`, { mail, telefono });
      cambios += 1;
    } catch (err) {
      errores.push(`${a.nombre} (${a.emaus}): ${err.message}`);
    }
  }
  await intentar(cargarATL);
  $('atl-ok').textContent = cambios ? `Guardado (${cambios}).` : errores.length ? '' : 'No había cambios.';
  if (errores.length) {
    $('atl-error').textContent = errores.join(' · ');
    $('atl-error').classList.remove('hidden');
  }
  boton.disabled = false;
}

document.addEventListener('submit', (e) => { if (e.target.id === 'form-atl') guardarATL(e); });
document.addEventListener('input', (e) => {
  if (e.target.id !== 'atl-filtro') return;
  const t = e.target.value.toLowerCase();
  document.querySelectorAll('[data-atl]').forEach((x) => x.classList.toggle('hidden', !x.dataset.busca.includes(t)));
});

// ===== Usuario ATL en Contactos =====
function tarjetaAtl() {
  if (FICHA.proyecto) return '';
  const cuentas = FICHA.atl || [];
  const filas = cuentas.map((a) => `<form class="row g-1 align-items-center mb-1" data-cuenta-atl="${a.id}">
      <div class="col-md-3 small"><b>${esc(a.nombre)}</b></div>
      <div class="col-md-5"><input type="email" class="form-control form-control-sm atl-mail" value="${esc(a.aparte || a.mail)}" maxlength="200" required aria-label="Mail de ${esc(a.nombre)}"></div>
      <div class="col-md-3"><input type="tel" class="form-control form-control-sm atl-tel" value="${esc(a.telefono || '')}" placeholder="Teléfono" maxlength="30" aria-label="Teléfono de ${esc(a.nombre)}"></div>
      <div class="col-md-1 d-grid"><button class="btn btn-sm btn-outline-primary">Guardar</button></div>
      ${a.aparte ? `<div class="col-12 small text-warning-emphasis">Todavía ingresa con ${esc(a.mail)}: tocá Guardar para que ingrese con este.</div>` : ''}
    </form>`).join('');
  return `<div class="card border-0 shadow-sm p-2 mb-2"><div class="fw-semibold mb-1"><i class="bi bi-person-badge"></i> ATL del Emaús</div>
    ${cuentas.length ? `<div class="small text-muted mb-2">Con este mail ingresa a cargar el relevamiento y ahí le llegan los avisos. Si lo cambiás, avisale: la contraseña es la misma.</div>${filas}`
    : '<div class="small text-muted">No tiene usuario ATL. Lo da de alta un administrador en Admin.</div>'}</div>`;
}

document.addEventListener('submit', (e) => {
  const form = e.target.closest('[data-cuenta-atl]');
  if (!form) return;
  e.preventDefault();
  intentar(async () => {
    await api.put(`/seguimiento/atl/${form.dataset.cuentaAtl}`, { mail: form.querySelector('.atl-mail').value, telefono: form.querySelector('.atl-tel').value });
    await refrescar();
  });
});
