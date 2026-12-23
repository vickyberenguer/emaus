// Espacios Educativos de la ficha: mapa (Leaflet), ubicación, alta, baja y reactivación
const TILES = 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Street_Map/MapServer/tile/{z}/{y}/{x}';
let mapaEE = null, pinesEE = {}, mapaUbi = null, pinUbi = null, ubiEE = null, ubiPunto = null;

const nuevoMapa = (caja, opc) => {
  const m = L.map(caja, opc);
  L.tileLayer(TILES, { maxZoom: 19, attribution: 'Mapa © Esri' }).addTo(m);
  return m;
};
const FUENTES = { manual: 'cargada a mano', link: 'leída del link', planillas: 'de las planillas', aprox: 'aproximada' };

function contenidoEE() {
  const F = FICHA;
  if (!F.mapa) return `<div class="card border-0 shadow-sm p-3">${vacio('Cargando ubicaciones…')}</div>`;
  const datos = Object.fromEntries(F.espacios.map((e) => [e.id, e]));
  const activos = F.mapa.filter((e) => e.activo), bajas = F.mapa.filter((e) => !e.activo);
  const sin = activos.filter((e) => e.lat === null);
  const fila = (e) => `<tr><td>${esc(e.nombre)}<div class="small text-muted">${esc(datos[e.id]?.direccion || '')}</div></td>
    <td>${datos[e.id]?.asistentes ?? '—'}</td>
    <td class="text-nowrap">${e.lat === null ? '<span class="badge text-bg-light border me-1">Sin ubicación</span>'
      : `<button class="btn btn-sm btn-outline-secondary me-1" data-ee-ver="${e.id}" title="Ver en el mapa (${FUENTES[e.fuente] || ''})"><i class="bi bi-geo-alt"></i></button>`}
      <button class="btn btn-sm btn-outline-secondary me-1" data-ee-ubicar="${e.id}"><i class="bi bi-pencil"></i> Ubicación</button>
      <button class="btn btn-sm btn-outline-danger" data-ee-baja="${e.id}">Dar de baja</button></td></tr>`;
  return `${F.avisoEE ? `<div class="alert alert-info py-2 small">${esc(F.avisoEE)}</div>` : ''}
    <div class="card border-0 shadow-sm p-2 mb-2"><div id="ee-mapa" style="height:22rem"></div>
      <div class="small text-muted pt-1">${activos.length - sin.length} de ${activos.length} en el mapa.${sin.length ? ` <span class="text-danger">Sin ubicación: ${esc(sin.map((e) => e.nombre).join(', '))}.</span>` : ''}</div></div>
    <div class="card border-0 shadow-sm p-2">
      <form class="input-group input-group-sm mb-2" id="form-ee"><input class="form-control" id="ee-nombre" maxlength="150" placeholder="Nombre del nuevo Espacio Educativo" required><button class="btn btn-primary">Dar de alta</button></form>
      ${tabla(['Espacio Educativo', 'Asistentes', 'Ubicación'], activos.map(fila), 'Sin Espacios Educativos activos.')}
      ${bajas.length ? `<h6 class="mt-3 text-muted">Dados de baja (${bajas.length})</h6>${bajas.map((e) => `<div class="d-flex gap-2 align-items-center text-muted small mb-1"><span>${esc(e.nombre)}</span><button class="btn btn-sm btn-outline-secondary ms-auto" data-ee-reactivar="${e.id}">Reactivar</button></div>`).join('')}` : ''}
    </div>`;
}

// Se llama después de pintar la pestaña: pide las ubicaciones la primera vez y dibuja
async function prepararEE() {
  if (!FICHA.mapa) {
    const ficha = FICHA;
    await intentar(async () => {
      ficha.mapa = await api.get(`/seguimiento/emaus/${ficha.resumen.id}/mapa`);
      if (FICHA === ficha && tabFicha === 'ee') pintarFicha();
    });
    return;
  }
  const caja = $('ee-mapa');
  if (mapaEE) { mapaEE.remove(); mapaEE = null; }
  if (!caja || !window.L) return;
  mapaEE = nuevoMapa(caja, { scrollWheelZoom: false });
  pinesEE = {};
  const con = FICHA.mapa.filter((e) => e.activo && e.lat !== null);
  con.forEach((e) => {
    pinesEE[e.id] = L.circleMarker([e.lat, e.lng], { radius: 9, color: '#fff', weight: 2, fillColor: e.fuente === 'aprox' ? '#d98200' : '#1565c0', fillOpacity: 1 })
      .bindPopup(`<b>${esc(e.nombre)}</b><br><a target="_blank" rel="noopener" href="https://www.google.com/maps?q=${e.lat},${e.lng}">Cómo llegar</a>${e.fuente === 'aprox' ? '<div class="small text-muted">Ubicación aproximada</div>' : ''}`)
      .bindTooltip(esc(e.nombre), { direction: 'top' }).addTo(mapaEE);
  });
  if (con.length) mapaEE.fitBounds(L.latLngBounds(con.map((e) => [e.lat, e.lng])).pad(0.25), { maxZoom: 15, animate: false });
  else mapaEE.setView([-38.4, -63.6], 4);
}

function abrirUbicacion(id) {
  ubiEE = FICHA.mapa.find((e) => e.id === id);
  ubiPunto = null;
  $('u-nombre').textContent = ubiEE.nombre;
  $('u-texto').value = '';
  $('u-guardar').disabled = true;
  avisoUbi('Tocá el mapa donde está, o pegá el link de Google Maps o las coordenadas.');
  modal('modal-ubi').show();
}
const avisoUbi = (t, error) => { $('u-aviso').textContent = t; $('u-aviso').className = `small pt-2 ${error ? 'text-danger' : 'text-muted'}`; };

function marcarPunto(lat, lng, acercar) {
  ubiPunto = [lat, lng];
  if (!pinUbi) pinUbi = L.circleMarker(ubiPunto, { radius: 10, color: '#fff', weight: 3, fillColor: '#c0392b', fillOpacity: 1 }).addTo(mapaUbi);
  else pinUbi.setLatLng(ubiPunto);
  if (acercar) mapaUbi.setView(ubiPunto, 16, { animate: false });
  $('u-guardar').disabled = false;
  avisoUbi(`Punto: ${lat.toFixed(6)}, ${lng.toFixed(6)}`);
}

async function guardarUbicacion(cuerpo) {
  $('u-guardar').disabled = true;
  try {
    await api.put(`/seguimiento/ee/${ubiEE.id}/ubicacion`, cuerpo);
    modal('modal-ubi').hide();
    FICHA.mapa = null;
    pintarFicha();
  } catch (e) {
    avisoUbi(e.message, true);
  }
}

async function cambiarEE(pedido) {
  await intentar(async () => {
    const res = await pedido();
    FICHA.avisoEE = res.sheets;
    const aviso = res.sheets;
    FICHA.mapa = null;
    await refrescar();
    FICHA.avisoEE = aviso;
    pintarFicha();
  });
}

document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-ee-ver],[data-ee-ubicar],[data-ee-baja],[data-ee-reactivar],#u-buscar,#u-gps,#u-guardar');
  if (!t) return;
  e.preventDefault();
  const d = t.dataset;
  if (d.eeVer) {
    const p = pinesEE[d.eeVer];
    if (p) { $('ee-mapa').scrollIntoView({ block: 'center' }); mapaEE.setView(p.getLatLng(), 16, { animate: false }); p.openPopup(); }
  } else if (d.eeUbicar) abrirUbicacion(Number(d.eeUbicar));
  else if (d.eeBaja) {
    const ee = FICHA.mapa.find((x) => x.id === Number(d.eeBaja));
    if (confirm(`¿Dar de baja "${ee.nombre}"? Sus datos se conservan y se oculta su hoja en la planilla del Emaús. Se avisa a coordinación.`)) cambiarEE(() => api.patch(`/seguimiento/ee/${d.eeBaja}/baja`));
  } else if (d.eeReactivar) {
    const ee = FICHA.mapa.find((x) => x.id === Number(d.eeReactivar));
    if (confirm(`¿Reactivar "${ee.nombre}"? Vuelve a mostrarse su hoja en la planilla del Emaús y se avisa a coordinación.`)) cambiarEE(() => api.patch(`/seguimiento/ee/${d.eeReactivar}/reactivar`));
  }
  else if (t.id === 'u-buscar') {
    const texto = $('u-texto').value.trim();
    if (!texto) avisoUbi('Pegá primero el link o las coordenadas.', true);
    else guardarUbicacion({ texto });
  } else if (t.id === 'u-gps') {
    if (!navigator.geolocation) return avisoUbi('Este navegador no permite obtener la ubicación.', true);
    avisoUbi('Buscando tu ubicación…');
    navigator.geolocation.getCurrentPosition(
      (g) => marcarPunto(g.coords.latitude, g.coords.longitude, true),
      () => avisoUbi('No se pudo obtener tu ubicación: revisá el permiso.', true), { enableHighAccuracy: true, timeout: 10000 });
  } else if (ubiPunto) guardarUbicacion({ lat: ubiPunto[0], lng: ubiPunto[1] });
});

document.addEventListener('submit', (e) => {
  if (e.target.id !== 'form-ee') return;
  e.preventDefault();
  const nombre = $('ee-nombre').value.trim();
  if (nombre && confirm(`¿Dar de alta "${nombre}"? Se crea también su hoja en la planilla del Emaús y se avisa a coordinación.`)) {
    cambiarEE(() => api.post(`/seguimiento/emaus/${FICHA.resumen.id}/ee`, { nombre }));
  }
});

document.addEventListener('shown.bs.modal', (e) => {
  if (e.target.id !== 'modal-ubi' || !window.L) return;
  if (!mapaUbi) {
    mapaUbi = nuevoMapa($('u-mapa'));
    mapaUbi.on('click', (c) => marcarPunto(c.latlng.lat, c.latlng.lng));
  }
  mapaUbi.invalidateSize();
  if (pinUbi) { pinUbi.remove(); pinUbi = null; }
  const otros = FICHA.mapa.filter((x) => x.lat !== null);
  if (ubiEE.lat !== null) { mapaUbi.setView([ubiEE.lat, ubiEE.lng], 16); marcarPunto(ubiEE.lat, ubiEE.lng); }
  else if (otros.length) mapaUbi.fitBounds(L.latLngBounds(otros.map((x) => [x.lat, x.lng])).pad(0.3), { maxZoom: 14 });
  else mapaUbi.setView([-38.4, -63.6], 4);
});
