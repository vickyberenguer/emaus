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
  ? '<label class="small text-muted mb-1" for="ar-input">Formulario del proyecto, informes, fotos (hasta 10 MB cada uno)</label><input type="file" class="form-control form-control-sm mb-2" id="ar-input" multiple accept="image/*,.pdf,.docx,.xlsx">'
  : vacio('Los adjuntos todavía no están configurados.')}<div>${listaAdjuntos(FICHA.adjuntos) || vacio('Sin archivos.')}</div></div>`;

async function abrirAdjunto(id) {
  const ventana = window.open('', '_blank');  // se abre ya, para que el celular no la bloquee
  await intentar(async () => {
    const { url } = await api.get(`/seguimiento/adjuntos/${id}`);
    if (ventana) { ventana.opener = null; ventana.location = url; } else window.location = url;
  });
}

const aBytes = (b64) => Uint8Array.from(atob((b64 + '='.repeat((4 - (b64.length % 4)) % 4)).replace(/-/g, '+').replace(/_/g, '/')), (c) => c.charCodeAt(0));

// El botón muestra si este teléfono o computadora ya tiene los avisos activados
function botonAvisos(activos) {
  const b = $('btn-avisos');
  b.innerHTML = `<i class="bi bi-bell${activos ? '-fill' : ''}"></i> ${activos ? 'Avisos activados' : 'Activar avisos'}`;
  b.classList.toggle('btn-success', activos);
  b.classList.toggle('btn-outline-secondary', !activos);
  b.title = activos ? 'Tocá para mandar un aviso de prueba' : '';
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
