// Proyectos: tabla del panel, datos y etapas de la ficha, alta y edición (admin), informe de diócesis
const ESTADOS_PROY = ['por empezar', 'en curso', 'en pausa', 'finalizado'];
let proyectoEditado = null;

function filaProyecto(f) {
  return `<tr class="fila" data-proy="${f.id}">
    <td title="${esc(f.motivos.join(' · '))}"><span class="dot ${f.semaforo}"></span><b>${esc(f.nombre)}</b>${f.alertas ? ` <span class="text-danger"><i class="bi bi-exclamation-triangle-fill"></i> ${f.alertas}</span>` : ''}<span class="d-block small text-muted ms-3">${esc(f.diocesis)}</span></td>
    <td class="small">${esc(f.referente)}${f.sigue ? `<span class="d-block text-muted">Sigue: ${esc(f.sigue)}</span>` : ''}</td>
    <td class="small">${f.priorizaciones.map((p) => `<span class="badge text-bg-light border me-1">${esc(p)}</span>`).join('') || '—'}</td>
    <td class="small text-nowrap">${esc(f.estado)}</td>
    <td>${hace(f.ultima_actividad)}</td>
    <td class="text-nowrap">${f.tareas_abiertas} abiertas${f.tareas_vencidas ? ` <span class="badge text-bg-danger">${f.tareas_vencidas} venc.</span>` : ''}</td>
    <td class="small">${f.proximo ? `${esc(f.proximo.texto)}${f.proximo.fecha ? ' · ' + fecha(f.proximo.fecha) : ''}` : '—'}</td></tr>`;
}

function pintarProyectos() {
  const t = $('p-filtro').value.toLowerCase();
  const filas = PROY.filter((f) => `${f.nombre} ${f.diocesis} ${f.referente} ${f.sigue || ''} ${f.priorizaciones.join(' ')}`.toLowerCase().includes(t));
  $('pr-filas').innerHTML = filas.map(filaProyecto).join('') || `<tr><td colspan="7">${vacio('Todavía no hay proyectos.')}</td></tr>`;
  const dios = [...new Set([...PANEL, ...PROY].map((f) => f.diocesis))].sort();
  $('p-diocesis').innerHTML = '<option value="">Informe de diócesis…</option>' + dios.map((d) => `<option>${esc(d)}</option>`).join('');
}

async function abrirProyecto(id) {
  await intentar(async () => {
    FICHA = await api.get(`/seguimiento/proyectos/${id}`);
    FICHA.proyecto = true;
    tabFicha = 'seg';
    pintarFicha();
    ver('ficha');
  });
}

const contenidoHitos = () => `<div class="card border-0 shadow-sm p-2">
  <form class="row g-1 mb-2" id="form-hito"><div class="col-md-2"><select class="form-select form-select-sm" id="h-tipo"><option value="etapa">Etapa</option><option value="rendicion">Rendición</option></select></div>
  <div class="col-md-6"><input class="form-control form-control-sm" id="h-texto" maxlength="200" placeholder="Descripción" required></div>
  <div class="col-md-2"><input type="date" class="form-control form-control-sm" id="h-fecha" aria-label="Fecha prevista"></div>
  <div class="col-md-2"><button class="btn btn-sm btn-primary w-100">Agregar</button></div></form>
  ${tabla(['Hecho', 'Tipo', 'Descripción', 'Fecha prevista', ''], FICHA.hitos.map((h) => `<tr><td><input type="checkbox" class="form-check-input" data-hito="${h.id}" ${h.hecho ? 'checked' : ''}></td><td>${h.tipo === 'etapa' ? 'Etapa' : 'Rendición'}</td><td>${esc(h.texto)}</td><td class="text-nowrap">${fecha(h.fecha)}${h.vencido ? ' <span class="badge text-bg-danger">Vencida</span>' : ''}</td><td>${admin() ? `<button class="btn btn-sm btn-link text-danger p-0" data-borrar="hitos/${h.id}" title="Borrar"><i class="bi bi-trash"></i></button>` : ''}</td></tr>`), 'Sin etapas ni rendiciones cargadas.')}</div>`;

function contenidoDatos() {
  const d = FICHA.datos;
  const filas = [['Diócesis', FICHA.resumen.diocesis], ['Referente', FICHA.resumen.referente], ['Sigue desde coordinación', FICHA.resumen.sigue], ['Priorizaciones', FICHA.resumen.priorizaciones.join(', ')],
    ['Estado', d.estado], ['Responsable local', d.responsable_local], ['Inicio', d.inicio && fecha(d.inicio)], ['Fin', d.fin && fecha(d.fin)],
    ['Presupuesto', d.presupuesto], ['Participantes', d.participantes]];
  return `<div class="card border-0 shadow-sm p-2">${tabla(['Dato', ''], filas.map(([k, v]) => `<tr><td class="text-muted">${k}</td><td>${esc(v || '—')}</td></tr>`), '')}
    ${d.descripcion ? `<p class="pre mt-2 mb-0">${esc(d.descripcion)}</p>` : ''}
    ${admin() ? `<div class="mt-2"><button class="btn btn-sm btn-outline-primary" onclick="editarProyecto(true)"><i class="bi bi-pencil"></i> Editar</button> <button class="btn btn-sm btn-link text-danger" data-baja-proyecto="${FICHA.resumen.id}">Dar de baja</button></div>` : ''}</div>`;
}

function editarProyecto(actual) {
  proyectoEditado = actual ? FICHA.resumen.id : null;
  const d = actual ? FICHA.datos : {};
  $('form-proy').reset();
  $('pj-error').classList.add('hidden');
  $('pj-diocesis').innerHTML = OPC.diocesis.map((x) => `<option value="${x.id}">${esc(x.nombre)}</option>`).join('');
  $('pj-referente').innerHTML = '<option value="">Sin referente</option>' + OPC.referentes_todos.map((x) => `<option value="${x.id}">${esc(x.nombre)}</option>`).join('');
  $('pj-admin').innerHTML = '<option value="">Nadie en particular</option>' + OPC.admins.map((x) => `<option value="${x.id}">${esc(x.nombre)}</option>`).join('');
  $('pj-estado').innerHTML = opciones(ESTADOS_PROY);
  pintarPriorizaciones(d.priorizaciones || []);
  const campos = { nombre: 'nombre', diocesis: 'diocesis_id', referente: 'referente_id', admin: 'admin_id', local: 'responsable_local', inicio: 'inicio', fin: 'fin', presupuesto: 'presupuesto', participantes: 'participantes', descripcion: 'descripcion' };
  Object.entries(campos).forEach(([id, k]) => { if (d[k] !== undefined && d[k] !== null) $('pj-' + id).value = d[k]; });
  $('pj-estado').value = d.estado || 'en curso';
  modal('modal-proy').show();
}

function pintarPriorizaciones(marcadas) {
  $('pj-prio').innerHTML = OPC.priorizaciones.map((p) => `<label class="form-check form-check-inline small"><input type="checkbox" class="form-check-input" value="${p.id}" ${marcadas.includes(p.id) ? 'checked' : ''}> ${esc(p.nombre)} <a href="#" class="text-danger text-decoration-none" data-prio-x="${p.id}" title="Quitar de la lista">×</a></label>`).join('');
}
const prioMarcadas = () => [...document.querySelectorAll('#pj-prio input:checked')].map((c) => Number(c.value));

async function guardarProyecto(e) {
  e.preventDefault();
  const v = (id) => $('pj-' + id).value || null;
  try {
    const datos = {
      nombre: $('pj-nombre').value, diocesis_id: Number($('pj-diocesis').value), referente_id: Number($('pj-referente').value) || null,
      admin_id: Number($('pj-admin').value) || null,
      priorizaciones: prioMarcadas(), responsable_local: v('local'), inicio: v('inicio'), fin: v('fin'), estado: $('pj-estado').value,
      presupuesto: v('presupuesto'), participantes: v('participantes') === null ? null : Number(v('participantes')), descripcion: v('descripcion'),
    };
    if (proyectoEditado) await api.put(`/seguimiento/proyectos/${proyectoEditado}`, datos);
    else await api.post('/seguimiento/proyectos', datos);
    modal('modal-proy').hide();
    await intentar(async () => { await cargarOpciones(); await refrescar(); });
  } catch (err) {
    $('pj-error').textContent = err.message;
    $('pj-error').classList.remove('hidden');
  }
}

async function agregarDiocesis() {
  const nombre = prompt('Nombre de la diócesis (sin Emaús):');
  if (!nombre) return;
  const provincia = prompt('Provincia:');
  if (!provincia) return;
  try {
    const res = await api.post('/seguimiento/diocesis', { nombre, provincia });
    await cargarOpciones();
    $('pj-diocesis').innerHTML = OPC.diocesis.map((x) => `<option value="${x.id}">${esc(x.nombre)}</option>`).join('');
    $('pj-diocesis').value = res.id;
  } catch (err) { alert(err.message); }
}

async function agregarPriorizacion() {
  const nombre = prompt('Nombre de la priorización:');
  if (!nombre) return;
  const marcadas = prioMarcadas();
  try {
    await api.post('/seguimiento/priorizaciones', { nombre });
    await cargarOpciones();
    pintarPriorizaciones(marcadas);
  } catch (err) { alert(err.message); }
}

function informeDiocesis(dio) {
  const bloque = (titulo, filas, campo) => (filas.length ? `<h6 class="mt-3">${titulo}</h6>${filas.map((f) => {
    const abiertos = MSGS.filter((m) => m.tipo !== 'novedad' && m.destinos.some((d) => d[campo] === f.id && !d.cumplido));
    return `<div class="mb-2"><span class="dot ${f.semaforo}"></span><b>${esc(f.nombre)}</b> · ${esc(f.referente)}${f.sigue ? ' · Sigue: ' + esc(f.sigue) : ''}
      <div class="ms-3 small">${esc(f.motivos.join(' · ') || 'Sin observaciones')}<br>Última actividad: ${fecha(f.ultima_actividad)} · Última novedad: ${fecha(f.ultima_novedad)}
      ${abiertos.length ? `<ul class="mb-0">${abiertos.map((m) => `<li>${TIPOS[m.tipo][0]}: ${esc(m.titulo)}${m.vence ? ' — vence ' + fecha(m.vence) : ''}</li>`).join('')}</ul>` : ''}</div></div>`;
  }).join('')}` : '');
  $('informe').innerHTML = `<h4>Informe de diócesis · ${esc(dio)}</h4><div>${fecha(hoyISO())}</div>
    ${bloque('Emaúses', PANEL.filter((f) => f.diocesis === dio), 'emaus_id')}
    ${bloque('Proyectos', PROY.filter((f) => f.diocesis === dio), 'proyecto_id')}`;
  window.print();
}

document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-proy],[data-prio-x],[data-baja-proyecto],#pj-mas-diocesis,#pj-mas-prio');
  if (!t) return;
  e.preventDefault();
  const d = t.dataset;
  if (d.proy) abrirProyecto(Number(d.proy));
  else if (d.prioX) {
    if (confirm('¿Quitar esta priorización de la lista?')) {
      const marcadas = prioMarcadas();
      intentar(async () => { await api.delete(`/seguimiento/priorizaciones/${d.prioX}`); await cargarOpciones(); pintarPriorizaciones(marcadas); });
    }
  } else if (d.bajaProyecto) {
    if (confirm('¿Dar de baja el proyecto? Deja de mostrarse y conserva sus registros.')) {
      intentar(async () => { await api.delete(`/seguimiento/proyectos/${d.bajaProyecto}`); FICHA = null; ver('panel'); await cargarOpciones(); await refrescar(); });
    }
  } else if (t.id === 'pj-mas-diocesis') agregarDiocesis();
  else agregarPriorizacion();
});

document.addEventListener('change', (e) => {
  const t = e.target;
  if (t.dataset.hito) intentar(async () => { await api.patch(`/seguimiento/hitos/${t.dataset.hito}`, { hecho: t.checked }); await refrescar(); });
  else if (t.id === 'p-diocesis' && t.value) { informeDiocesis(t.value); t.value = ''; }
});

document.addEventListener('submit', (e) => {
  if (e.target.id === 'form-proy') guardarProyecto(e);
  else if (e.target.id === 'form-hito') {
    e.preventDefault();
    intentar(async () => {
      await api.post(`/seguimiento/proyectos/${FICHA.resumen.id}/hitos`, { tipo: $('h-tipo').value, texto: $('h-texto').value, fecha: $('h-fecha').value || null });
      await refrescar();
    });
  }
});
