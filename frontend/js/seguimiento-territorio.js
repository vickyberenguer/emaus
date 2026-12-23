// Ficha del Emaús: BTU (solo consulta), establecimientos articulados y talleres

// ===== BTU =====
function contenidoBTU() {
  const B = FICHA.btu;
  const tarjeta = (t, cuerpo) => `<div class="card border-0 shadow-sm p-2 mb-2"><h6>${t}</h6>${cuerpo}</div>`;
  const pendientes = B.pendientes.map((p, i) => `<div class="d-flex flex-wrap gap-2 align-items-start border-bottom py-1">
      <details class="flex-grow-1"><summary><b>${p.nombres.length}</b> · ${esc(p.titulo)}</summary><div class="small text-muted ms-3">${p.nombres.map(esc).join('<br>')}</div></details>
      <button class="btn btn-sm btn-outline-primary" data-btu-tarea="${i}"><i class="bi bi-check2-square"></i> Crear tarea</button></div>`).join('');
  const planillas = (m) => m.planillas.map((p) => `<button class="btn btn-sm btn-link p-0 me-2" data-planilla="${p.id}" title="${esc(p.nombre)}"><i class="bi bi-file-earmark-check"></i> Ver</button>`).join('') || '<span class="text-muted">—</span>';
  const meses = B.meses.map((m) => `<tr><td>${m.mes}</td><td>${m.rendidas} de ${m.becas}</td><td>${planillas(m)}</td><td>${m.rendidas >= m.becas ? '<span class="badge text-bg-success">Completa</span>' : m.rendidas ? '<span class="badge text-bg-warning">Parcial</span>' : '<span class="badge text-bg-light border">Sin cargar</span>'}</td></tr>`);
  const becados = B.becas.map((b) => `<details class="border-bottom py-1"><summary><b>${esc(b.nombre)}</b> <span class="small text-muted">· ${esc(b.espacio || b.componente || 'sin Espacio Educativo')}</span>${b.estado === 'activa' ? '' : ` <span class="badge text-bg-secondary">${esc(b.estado)}</span>`}</summary>
      <div class="small ms-3">${esc(b.institucion || 'Institución sin cargar')} · ${esc(b.carrera || 'carrera sin cargar')}${b.anio_cursada ? ` · ${b.anio_cursada}º año` : ''}<br>
      Certificado: ${esc(b.certificado)} · Último mes pagado: ${esc(b.rendido_hasta || 'ninguno')}</div></details>`).join('');
  return `<div class="alert alert-light border small py-2 mb-2"><i class="bi bi-eye"></i> Solo consulta. Las becas se administran en el módulo BTU. ${B.activas} activa(s)${B.cupo === null ? '' : ` de un cupo de ${B.cupo}`}.</div>
    ${tarjeta('Pendientes para que las becas sigan', pendientes || vacio('No hay pendientes.'))}
    ${tarjeta('Rendiciones por mes', tabla(['Mes', 'Becas rendidas', 'Planilla firmada', 'Estado'], meses, 'Todavía no hay meses para rendir.'))}
    ${tarjeta('Becados', becados || vacio('Sin becas cargadas este año.'))}`;
}

function tareaDesdeBTU(i) {
  const p = FICHA.btu.pendientes[i];
  nuevoMensaje(FICHA.resumen.id);
  $('n-titulo').value = `BTU: ${p.titulo}`;
  $('n-detalle').value = p.nombres.join('\n').slice(0, 4000);
  $('n-tema').value = ['rendiciones', 'diciembre', 'firmas'].includes(p.clave) ? 'Rendiciones' : 'Becas';
}

// ===== Establecimientos y talleres =====
const ACCIONES_ESTAB = {
  institucion: 'Institución a la que asisten', alfa: 'Articulación por alfabetización', seguimiento: 'Seguimiento a estudiantes',
  intercambio: 'Intercambio por problemáticas barriales', otros: 'Otros',
};
let artEnEdicion = null;

async function prepararTerritorio() {
  if (FICHA.terr) return;
  const ficha = FICHA;
  await intentar(async () => {
    ficha.terr = await api.get(`/seguimiento/emaus/${ficha.resumen.id}/territorio`);
    if (FICHA === ficha && ['est', 'tal'].includes(tabFicha)) pintarFicha();
  });
}

const cargando = () => `<div class="card border-0 shadow-sm p-3">${vacio('Cargando…')}</div>`;

function contenidoEstab() {
  const T = FICHA.terr;
  if (!T) return cargando();
  const activas = T.articulaciones.filter((a) => a.activa), bajas = T.articulaciones.filter((a) => !a.activa);
  const fila = (a) => `<tr><td>${esc(a.nombre)}<div class="small text-muted">${esc([a.localidad, a.origen].filter(Boolean).join(' · '))}</div></td>
    <td class="small">${a.acciones.map((c) => esc(ACCIONES_ESTAB[c] || c)).join('<br>') || '—'}${a.detalle ? `<div class="text-muted pre">${esc(a.detalle)}</div>` : ''}</td>
    <td class="text-nowrap"><button class="btn btn-sm btn-link p-0 me-2" data-art-editar="${a.clave}" title="Editar"><i class="bi bi-pencil"></i></button><button class="btn btn-sm btn-outline-danger" data-art-baja="${a.clave}">Quitar</button></td></tr>`;
  return `<div class="card border-0 shadow-sm p-2">
      <div><button class="btn btn-sm btn-outline-primary mb-2" data-art-editar=""><i class="bi bi-plus-lg"></i> Agregar articulación</button></div>
      ${tabla(['Establecimiento', 'Cómo articulan', ''], activas.map(fila), 'Todavía no hay articulaciones cargadas.')}
      ${bajas.length ? `<h6 class="mt-3 text-muted">Ya no articulan (${bajas.length})</h6>${bajas.map((a) => `<div class="d-flex gap-2 align-items-center text-muted small mb-1"><span>${esc(a.nombre)}${a.hasta ? ` · hasta ${fecha(a.hasta)}` : ''}</span><button class="btn btn-sm btn-outline-secondary ms-auto" data-art-volver="${a.clave}">Volver a sumar</button></div>`).join('')}` : ''}
    </div>`;
}

function contenidoTalleres() {
  const T = FICHA.terr;
  if (!T) return cargando();
  const fila = (t) => `<tr><td class="text-nowrap small">${t.fecha ? fecha(t.fecha) : esc(t.periodo)}</td><td>${esc(t.tematica)}<div class="small text-muted">${esc([t.eje, t.espacio, t.capacitadores].filter(Boolean).join(' · '))}</div>${t.notas ? `<div class="small pre">${esc(t.notas)}</div>` : ''}</td>
    <td>${t.participantes ?? '—'}</td><td>${t.id ? `<button class="btn btn-sm btn-link text-danger p-0" data-borrar="talleres/${t.id}" title="Borrar"><i class="bi bi-trash"></i></button>` : '<span class="small text-muted">relevamiento</span>'}</td></tr>`;
  return `<div class="card border-0 shadow-sm p-2">
      <div><button class="btn btn-sm btn-outline-primary mb-2" data-taller-nuevo><i class="bi bi-plus-lg"></i> Sumar taller</button></div>
      ${tabla(['Fecha', 'Taller', 'Participantes', ''], T.talleres.map(fila), 'Todavía no hay talleres cargados.')}
    </div>`;
}

function editarArticulacion(clave) {
  artEnEdicion = FICHA.terr.articulaciones.find((a) => a.clave === clave) || null;
  const a = artEnEdicion;
  $('form-art').reset();
  $('ar-error').classList.add('hidden');
  $('ar-titulo').textContent = a ? a.nombre : 'Agregar articulación';
  $('ar-buscar-caja').classList.toggle('hidden', Boolean(a));
  $('ar-resultados').innerHTML = '';
  $('ar-elegido').value = '';
  $('ar-acciones').innerHTML = Object.entries(ACCIONES_ESTAB).map(([v, t]) => `<label class="form-check"><input type="checkbox" class="form-check-input" value="${v}" ${a?.acciones.includes(v) ? 'checked' : ''}> ${t}</label>`).join('');
  $('ar-detalle').value = a?.detalle || '';
  modal('modal-art').show();
}

async function buscarEstablecimiento() {
  const q = $('ar-nombre').value.trim();
  $('ar-elegido').value = '';
  if (q.length < 3) { $('ar-resultados').innerHTML = ''; return; }
  const lista = await api.get(`/establecimientos?q=${encodeURIComponent(q)}`);
  if (q !== $('ar-nombre').value.trim()) return;
  $('ar-resultados').innerHTML = lista.slice(0, 8).map((e) => `<button type="button" class="list-group-item list-group-item-action py-1 small" data-estab="${e.id}" data-nombre="${esc(e.nombre)}">${esc(e.nombre)} <span class="text-muted">· ${esc([e.localidad, e.jurisdiccion].filter(Boolean).join(', '))}</span></button>`).join('')
    || '<div class="small text-muted">No está en el padrón: se guarda con el nombre que escribiste.</div>';
}

const cuerpoArt = (a) => ({ clave: a.clave, establecimiento_id: a.establecimiento_id, nombre: a.nombre, localidad: a.localidad, acciones: a.acciones, detalle: a.detalle });

async function cambiarTerritorio(f) {
  const ficha = FICHA;
  await f(`/seguimiento/emaus/${ficha.resumen.id}`);
  ficha.terr = await api.get(`/seguimiento/emaus/${ficha.resumen.id}/territorio`);
  pintarFicha();
}

async function guardarArticulacion(e) {
  e.preventDefault();
  const a = artEnEdicion;
  const datos = {
    ...(a ? cuerpoArt(a) : { establecimiento_id: Number($('ar-elegido').value) || null, nombre: $('ar-nombre').value, localidad: $('ar-localidad').value }),
    acciones: [...document.querySelectorAll('#ar-acciones input:checked')].map((c) => c.value), detalle: $('ar-detalle').value,
  };
  try {
    await cambiarTerritorio((base) => api.put(`${base}/articulaciones`, datos));
    modal('modal-art').hide();
  } catch (err) {
    $('ar-error').textContent = err.message;
    $('ar-error').classList.remove('hidden');
  }
}

function nuevoTaller() {
  $('form-taller').reset();
  $('tl-error').classList.add('hidden');
  $('tl-ejes').innerHTML = [...new Set(FICHA.terr.talleres.map((t) => t.eje).filter(Boolean))].map((x) => `<option value="${esc(x)}">`).join('');
  $('tl-fecha').value = hoyISO();
  $('tl-espacios').innerHTML = FICHA.espacios.map((x) => `<option value="${esc(x.nombre)}">`).join('');
  modal('modal-taller').show();
}

async function guardarTaller(e) {
  e.preventDefault();
  const boton = e.submitter;
  boton.disabled = true;
  try {
    await cambiarTerritorio((base) => api.post(`${base}/talleres`, {
      fecha: $('tl-fecha').value, eje: $('tl-eje').value, tematica: $('tl-tematica').value, participantes: $('tl-participantes').value === '' ? null : Number($('tl-participantes').value),
      espacio: $('tl-espacio').value, capacitadores: $('tl-capacitadores').value, notas: $('tl-notas').value,
    }));
    modal('modal-taller').hide();
  } catch (err) {
    $('tl-error').textContent = err.message;
    $('tl-error').classList.remove('hidden');
  } finally {
    boton.disabled = false;
  }
}

let esperaBusqueda = null;
document.addEventListener('input', (e) => {
  if (e.target.id !== 'ar-nombre') return;
  clearTimeout(esperaBusqueda);
  esperaBusqueda = setTimeout(() => buscarEstablecimiento().catch(() => {}), 300);
});

document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-planilla],[data-btu-tarea],[data-art-editar],[data-art-baja],[data-art-volver],[data-estab],[data-taller-nuevo]');
  if (!t) return;
  e.preventDefault();
  const d = t.dataset;
  const busca = (clave) => FICHA.terr.articulaciones.find((a) => a.clave === clave);
  if (d.planilla) abrirEnlace(`/btu/planillas/${d.planilla}`);
  else if (d.btuTarea !== undefined) tareaDesdeBTU(Number(d.btuTarea));
  else if (d.artEditar !== undefined) editarArticulacion(d.artEditar);
  else if (d.estab) {
    $('ar-elegido').value = d.estab;
    $('ar-nombre').value = d.nombre;
    $('ar-resultados').innerHTML = '<div class="small text-success"><i class="bi bi-check-lg"></i> Del padrón de establecimientos.</div>';
  } else if (d.artBaja) {
    if (confirm('¿Quitar esta articulación? Queda en "Ya no articulan" y se puede volver a sumar.')) intentar(() => cambiarTerritorio((base) => api.post(`${base}/articulaciones/baja`, cuerpoArt(busca(d.artBaja)))));
  } else if (d.artVolver) intentar(() => cambiarTerritorio((base) => api.put(`${base}/articulaciones`, cuerpoArt(busca(d.artVolver)))));
  else if (d.tallerNuevo !== undefined) nuevoTaller();
});

document.addEventListener('submit', (e) => {
  if (e.target.id === 'form-art') guardarArticulacion(e);
  else if (e.target.id === 'form-taller') guardarTaller(e);
});
