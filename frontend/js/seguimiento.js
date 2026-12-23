// Si llegan desde el link de un aviso sin haber ingresado, el login los trae de vuelta acá
if (!session.token()) sessionStorage.setItem('volver', location.pathname + location.hash);
session.requireRol(['admin', 'responsable', 'btu']);
session.pintarNavbar('Seguimiento');

const MESES = ['', 'enero', 'febrero', 'marzo', 'abril', 'mayo', 'junio', 'julio', 'agosto', 'septiembre', 'octubre', 'noviembre', 'diciembre'];
const TIPOS = {
  tarea:   ['Tarea', 'check2-square', 'primary', 'Hay que hacer algo. Se cierra cuando se marca hecha.'],
  alerta:  ['Alerta', 'exclamation-triangle', 'danger', 'Hay que prestar atención. Cada Emaús o persona resuelve su parte.'],
  novedad: ['Novedad', 'flag', 'secondary', 'Informar y dejar registrado.'],
};
const TABS_PROY = [['seg', 'Seguimiento'], ['msg', 'Tareas, alertas y novedades'], ['hit', 'Etapas y rendiciones'], ['met', 'Metas'],
  ['con', 'Contactos'], ['arc', 'Archivos'], ['dat', 'Datos del proyecto']];
const TABS = [['seg', 'Seguimiento'], ['msg', 'Tareas, alertas y novedades'], ['acc', 'Acciones del mes'], ['met', 'Metas'],
  ['con', 'Contactos'], ['ee', 'Espacios Educativos'], ['btu', 'BTU'], ['est', 'Establecimientos'], ['tal', 'Talleres'], ['pi', 'Pastoral PI']];

let OPC = null, PANEL = [], PROY = [], MSGS = [], FICHA = null, filtroKpi = null, banTab = null, tabFicha = 'seg', contactoId = null;
const abiertos = new Set();

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const fecha = (s) => (s ? `${s.slice(8, 10)}/${s.slice(5, 7)}/${s.slice(0, 4)}` : '—');
const hoyISO = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const hace = (s) => {
  if (!s) return '<span class="text-muted">Sin registros</span>';
  const d = Math.round((new Date(hoyISO()) - new Date(s)) / 86400000);
  const t = d <= 0 ? 'hoy' : d === 1 ? 'ayer' : `hace ${d} días`;
  return `<span class="${d > 45 ? 'text-danger fw-semibold' : ''}">${t}</span>`;
};
const admin = () => OPC.yo.rol === 'admin';
const modal = (id) => bootstrap.Modal.getOrCreateInstance($(id));
const opciones = (lista) => lista.map((x) => `<option>${esc(x)}</option>`).join('');
const vacio = (t) => `<div class="text-muted small p-2">${t}</div>`;
const tabla = (cab, filas, sinDatos) => (filas.length
  ? `<div class="table-responsive"><table class="table table-sm align-middle mb-0"><thead><tr class="small text-muted">${cab.map((c) => `<th>${c}</th>`).join('')}</tr></thead><tbody>${filas.join('')}</tbody></table></div>`
  : vacio(sinDatos));

function mostrarError(e) {
  $('error').textContent = e.message || e;
  $('error').classList.remove('hidden');
  window.scrollTo({ top: 0, behavior: 'smooth' });
}
async function intentar(f) {
  $('error').classList.add('hidden');
  try { await f(); } catch (e) { mostrarError(e); }
}

const VISTAS = ['panel', 'ficha', 'bandeja', 'agenda', 'acciones'];
function ver(vista) {
  VISTAS.forEach((v) => $('vista-' + v).classList.toggle('hidden', v !== vista));
  window.scrollTo(0, 0);
}
const vistaActual = () => VISTAS.find((v) => !$('vista-' + v).classList.contains('hidden'));

// Vuelve a pedir los datos de lo que se está viendo
async function refrescar() {
  const esBtu = OPC.yo.rol === 'btu';
  [PANEL, PROY, MSGS] = await Promise.all([esBtu ? [] : api.get('/seguimiento/panel'),
    esBtu ? [] : api.get('/seguimiento/proyectos'), api.get('/seguimiento/mensajes')]);
  pintarPanel();
  pintarBandeja();
  if (vistaActual() === 'agenda') await cargarAgenda();
  if (vistaActual() === 'ficha' && FICHA) {
    const { proyecto, mapa, avisoEE } = FICHA;
    FICHA = await api.get(`/seguimiento/${proyecto ? 'proyectos' : 'emaus'}/${FICHA.resumen.id}`);
    Object.assign(FICHA, { proyecto, mapa, avisoEE });  // terr se vuelve a pedir solo
    pintarFicha();
  }
}

// ================= Panel =================
const KPIS = [
  ['todos', 'Emaúses', () => true],
  ['act', 'Sin actividad +30 días', (f) => !f.ultima_actividad || (new Date(hoyISO()) - new Date(f.ultima_actividad)) / 86400000 > 30],
  ['venc', 'Con tareas o acciones vencidas', (f) => f.tareas_vencidas + f.acciones_vencidas > 0],
  ['ale', 'Con alertas abiertas', (f) => f.alertas > 0],
  ['alc', 'Por debajo del alcance', (f) => f.alcance !== null && f.alcance < 80],
];

function filasVisibles() {
  const t = $('p-filtro').value.toLowerCase();
  const k = KPIS.find((x) => x[0] === filtroKpi);
  return PANEL.filter((f) => (!k || k[2](f)) && `${f.nombre} ${f.diocesis} ${f.referente}`.toLowerCase().includes(t));
}

function pintarPanel() {
  $('p-cuenta').textContent = `${PANEL.length} en total`;
  $('p-kpis').innerHTML = KPIS.map(([id, t, f]) => `<div class="col-6 col-md"><div class="card border-0 shadow-sm p-2 kpi h-100 ${filtroKpi === id ? 'active' : ''}" data-kpi="${id}"><b>${PANEL.filter(f).length}</b><div class="small text-muted">${t}</div></div></div>`).join('');
  $('filas').innerHTML = filasVisibles().map((f) => `
    <tr class="fila" data-emaus="${f.id}">
      <td class="text-nowrap" title="${esc(f.motivos.join(' · '))}"><span class="dot ${f.semaforo}"></span><b>${esc(f.nombre)}</b>${f.alertas ? ` <span class="text-danger"><i class="bi bi-exclamation-triangle-fill"></i> ${f.alertas}</span>` : ''}<span class="d-block small text-muted ms-3">${esc(f.diocesis)}</span></td>
      <td class="small">${esc(f.referente)}</td>
      <td>${hace(f.ultima_actividad)}</td>
      <td>${hace(f.ultima_novedad)}</td>
      <td class="text-nowrap">${f.tareas_abiertas} abiertas${f.tareas_vencidas ? ` <span class="badge text-bg-danger">${f.tareas_vencidas} venc.</span>` : ''}</td>
      <td class="text-nowrap">${f.acciones_total ? `${f.acciones_hechas} de ${f.acciones_total}` : '—'}${f.acciones_vencidas ? ` <span class="badge text-bg-danger">${f.acciones_vencidas} venc.</span>` : ''}</td>
      <td class="text-nowrap">${f.ee_total === null ? '<span class="text-muted">Sin datos</span>' : `${f.ee_completos} de ${f.ee_total}`}</td>
      <td class="text-nowrap">${f.becas}${f.certificados_pendientes ? ` <span class="badge text-bg-warning">${f.certificados_pendientes} cert.</span>` : ''}</td>
      <td class="text-nowrap">${f.metas_total ? `${f.metas_cumplidas} de ${f.metas_total}` : '<span class="text-muted">Sin metas</span>'}</td>
      <td class="small">${esc(f.proximo_paso || '—')}</td>
    </tr>`).join('') || `<tr><td colspan="10">${vacio('No hay Emaúses para mostrar.')}</td></tr>`;
  pintarProyectos();
}

function exportar() {
  const filas = filasVisibles().map((f) => ({
    'Diócesis': f.diocesis, 'Emaús': f.nombre, 'Referente': f.referente, 'Semáforo': f.semaforo, 'Motivos': f.motivos.join(' · '),
    'Última actividad': fecha(f.ultima_actividad), 'Última novedad': fecha(f.ultima_novedad), 'Tareas abiertas': f.tareas_abiertas,
    'Tareas vencidas': f.tareas_vencidas, 'Alertas abiertas': f.alertas, 'EE completos': f.ee_completos, 'EE total': f.ee_total,
    'Becas BTU': f.becas, 'Metas cumplidas': f.metas_cumplidas, 'Metas': f.metas_total, 'Próximo paso': f.proximo_paso || '',
  }));
  const libro = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(libro, XLSX.utils.json_to_sheet(filas), 'Seguimiento');
  XLSX.writeFile(libro, `seguimiento_${hoyISO()}.xlsx`);
}

// ================= Ficha =================
async function abrirFicha(id) {
  await intentar(async () => {
    FICHA = await api.get(`/seguimiento/emaus/${id}`);
    tabFicha = 'seg';
    pintarFicha();
    ver('ficha');
    if (FICHA.programado.length) revisarRespuestas();
  });
}

// Una ficha es de un Emaús o de un proyecto
const campoFicha = () => (FICHA.proyecto ? 'proyecto_id' : 'emaus_id');
const deFicha = () => ({ [campoFicha()]: FICHA.resumen.id });

function pintarFicha() {
  const F = FICHA, r = F.resumen, campo = campoFicha();
  const tabs = F.proyecto ? TABS_PROY : TABS;
  const abiertas = F.mensajes.filter((m) => m.tipo === 'alerta' && m.destinos.some((d) => d[campo] === r.id && !d.cumplido));
  const kpi = (v, t) => `<div class="col-6 col-md"><div class="card border-0 shadow-sm p-2 text-center h-100"><b>${v}</b><div class="small text-muted">${t}</div></div></div>`;
  const contenido = {
    seg: () => programadoDe(F) + (F.actividades.map((a) => `<div class="card border-0 shadow-sm p-2 mb-2"><div class="d-flex gap-2"><div><b>${esc(a.tipo)}</b> <span class="small text-muted">· ${fecha(a.fecha)}${a.con_quien ? ' · con ' + esc(a.con_quien) : ''} · ${esc(a.de)}</span></div>${a.puede_borrar ? `<button class="btn btn-sm btn-link text-danger ms-auto p-0" data-borrar="actividades/${a.id}" title="Borrar"><i class="bi bi-trash"></i></button>` : ''}</div><div class="pre">${esc(a.temas)}</div><div>${listaAdjuntos(a.adjuntos)}</div></div>`).join('') || vacio('Todavía no hay actividades registradas.')),
    msg: () => (F.mensajes.map(tarjetaMsg).join('') || vacio('No hay tareas, alertas ni novedades.')),
    acc: () => `<div class="card border-0 shadow-sm p-2">${tabla(['Mes', 'Acción', 'Estado'], F.acciones.map((a) => `<tr><td class="text-capitalize">${MESES[a.mes]}</td><td>${esc(a.texto)}${a.vencida ? ' <span class="badge text-bg-danger">Vencida</span>' : ''}</td><td class="text-nowrap">${[['hecha', 'Hecha', 'success'], ['no_aplica', 'No aplica', 'secondary']].map(([v, t, c]) => `<button class="btn btn-sm btn-${a.estado === v ? '' : 'outline-'}${c} me-1" data-accion="${a.accion_id}" data-mes="${a.mes}" data-anio="${a.anio}" data-estado="${a.estado === v ? '' : v}">${t}</button>`).join('')}</td></tr>`), 'No hay acciones cargadas para este semestre.')}</div>`,
    met: () => `<div class="card border-0 shadow-sm p-2"><form class="input-group input-group-sm mb-2" id="form-meta"><input class="form-control" id="m-texto" maxlength="2000" placeholder="Nueva meta del semestre" required><button class="btn btn-primary">Agregar</button></form>${tabla(['Semestre', 'Meta', 'Cumplida', ''], F.metas.map((m) => `<tr><td class="text-nowrap">${m.semestre}º ${m.anio}</td><td class="pre">${esc(m.texto)}</td><td><select class="form-select form-select-sm w-auto" data-meta="${m.id}">${[['', 'Sin evaluar'], ['si', 'Sí'], ['no', 'No']].map(([v, t]) => `<option value="${v}" ${(m.cumplida === null ? '' : m.cumplida ? 'si' : 'no') === v ? 'selected' : ''}>${t}</option>`).join('')}</select></td><td>${admin() ? `<button class="btn btn-sm btn-link text-danger p-0" data-borrar="metas/${m.id}" title="Borrar"><i class="bi bi-trash"></i></button>` : ''}</td></tr>`), 'Sin metas cargadas.')}</div>`,
    hit: contenidoHitos, arc: contenidoArchivos, dat: contenidoDatos,
    con: () => `${historialReferentes()}${tarjetaAtl()}<div class="card border-0 shadow-sm p-2"><div><button class="btn btn-sm btn-outline-primary mb-2" onclick="editarContacto()"><i class="bi bi-person-plus"></i> Agregar persona</button></div>${tabla(['Nombre', 'Rol', 'Teléfono', 'Mail', ''], F.contactos.map((c) => `<tr><td>${esc(c.nombre)}</td><td>${esc(c.rol)}</td><td class="text-nowrap">${esc(c.telefono || '—')}</td><td>${esc(c.mail || '—')}</td><td class="text-nowrap"><button class="btn btn-sm btn-link p-0 me-2" onclick="editarContacto(${c.id})" title="Editar"><i class="bi bi-pencil"></i></button><button class="btn btn-sm btn-link text-danger p-0" data-borrar="contactos/${c.id}" title="Quitar"><i class="bi bi-trash"></i></button></td></tr>`), 'Todavía no hay personas cargadas.')}</div>`,
    ee: contenidoEE,
    btu: contenidoBTU,
    est: contenidoEstab,
    tal: contenidoTalleres,
    pi: () => `<div class="card border-0 shadow-sm p-2">${F.pastoral ? tabla(['Dato', 'Cantidad'], Object.entries(F.pastoral).map(([k, v]) => `<tr><td>${k}</td><td>${v ?? '—'}</td></tr>`), '') : vacio('Sin datos de Pastoral PI en el último relevamiento.')}</div>`,
  };
  const delRelevamiento = tabFicha === 'pi' && F.relevamiento
    ? `<div class="alert alert-light border small py-2 mb-2"><i class="bi bi-eye"></i> Solo consulta. Relevamiento del ${esc(F.relevamiento.periodo)}.</div>` : '';
  $('vista-ficha').innerHTML = `
    <div class="d-flex flex-wrap gap-2 align-items-center mb-2">
      <button class="btn btn-sm btn-outline-secondary" data-ver="panel"><i class="bi bi-arrow-left"></i> Panel</button>
      <h5 class="mb-0"><span class="dot ${r.semaforo}"></span>${esc(r.nombre)}</h5>
      <span class="small text-muted">${esc(r.diocesis)} · ${esc(r.referente)}${r.sigue ? ' · Sigue: ' + esc(r.sigue) : ''}</span>
      ${F.proyecto ? '<span class="badge text-bg-secondary align-self-center">Proyecto</span>' : ''}
      <div class="ms-auto d-flex flex-wrap gap-2">
        <button class="btn btn-sm btn-outline-secondary" onclick="informe()"><i class="bi bi-printer"></i> Informe de situación</button>
        <button class="btn btn-sm btn-primary" onclick="${F.proyecto ? `nuevaActividad(null, ${r.id})` : `nuevaActividad(${r.id})`}"><i class="bi bi-plus-lg"></i> Registrar actividad</button>
        <button class="btn btn-sm btn-primary" onclick="${F.proyecto ? `nuevoMensaje(null, ${r.id})` : `nuevoMensaje(${r.id})`}"><i class="bi bi-send"></i> Nuevo</button>
        <button class="btn btn-sm btn-outline-primary" onclick="${F.proyecto ? `programar(null, ${r.id})` : `programar(${r.id})`}"><i class="bi bi-calendar-plus"></i> Programar</button>
      </div>
    </div>
    ${r.motivos.length ? `<div class="small text-muted mb-2">${esc(r.motivos.join(' · '))}</div>` : ''}
    <div class="row g-2 mb-3">
      ${kpi(hace(r.ultima_actividad), 'Última actividad')}${kpi(r.tareas_abiertas, 'Tareas abiertas')}
      ${F.proyecto ? `${kpi(esc(r.estado), 'Estado')}${kpi(r.proximo ? fecha(r.proximo.fecha) : '—', r.proximo ? esc(r.proximo.texto) : 'Próxima etapa')}
        ${kpi(r.alcance === null ? '—' : r.alcance + '%', 'Alcance (metas)')}`
    : `${kpi(r.acciones_total ? `${r.acciones_hechas} de ${r.acciones_total}` : '—', 'Acciones del mes')}
        ${kpi(r.ee_total === null ? '—' : `${r.ee_completos} de ${r.ee_total}`, 'EE con datos completos')}
        ${kpi(r.alcance === null ? '—' : r.alcance + '%', 'Alcance (metas)')}${kpi(r.becas, 'Becas BTU activas')}`}
    </div>
    ${abiertas.map((m) => `<div class="alert alert-danger py-2 mb-2 d-flex flex-wrap gap-2 align-items-center"><i class="bi bi-exclamation-triangle-fill"></i><b>${esc(m.titulo)}</b><span class="small">· ${esc(m.de)}</span><span class="ms-auto d-flex gap-2">${m.destinos.filter((d) => d[campo] === r.id && d.puede_marcar && !d.cumplido).map((d) => `<button class="btn btn-sm btn-success" data-cumplido="${m.id}" data-destino="${d.id}" data-valor="1">Resuelta</button>`).join('')}<button class="btn btn-sm btn-outline-danger" data-ir="${m.id}">Ver y responder</button></span></div>`).join('')}
    <ul class="nav nav-tabs mb-2">${tabs.map(([id, t]) => `<li class="nav-item"><a class="nav-link ${tabFicha === id ? 'active' : ''}" href="#" data-tab="${id}">${t}</a></li>`).join('')}</ul>
    ${delRelevamiento}${contenido[tabFicha]()}`;
  if (tabFicha === 'ee') prepararEE();
  if (['est', 'tal'].includes(tabFicha)) prepararTerritorio();
}

function programadoDe(F) {
  if (!F.programado.length) return '';
  return `<div class="card border-0 shadow-sm p-2 mb-2"><h6><i class="bi bi-calendar-event"></i> Programado</h6>${F.programado.map((e) => `<div class="small text-muted">${diaLargo(e.fecha)}</div>${filaEvento({ ...e, espacio: null })}`).join('')}</div>`;
}

function historialReferentes() {
  const h = FICHA.historial;
  if (!h) return '';
  return `<div class="card border-0 shadow-sm p-2 mb-2"><h6>Referentes</h6>${tabla(['Referente', 'Desde', 'Hasta'], h.map((x) => `<tr><td>${esc(x.nombre)}</td><td>${x.desde ? fecha(x.desde) : 'Antes del registro'}</td><td>${x.hasta ? fecha(x.hasta) : 'Actual'}</td></tr>`), 'Sin referente asignado.')}</div>`;
}

function informe() {
  const F = FICHA, r = F.resumen;
  const desde = new Date(); desde.setMonth(desde.getMonth() - 6);
  const lista = (t, items, sin) => `<h6 class="mt-3">${t}</h6>${items.length ? `<ul>${items.map((x) => `<li>${x}</li>`).join('')}</ul>` : vacio(sin)}`;
  const de = (tipo, hecho) => F.mensajes.filter((m) => m.tipo === tipo && m.destinos.some((d) => d[campoFicha()] === r.id && (hecho === undefined || d.cumplido === hecho)));
  const sem = hoyISO().slice(5, 7) <= '06' ? '1' : '2';
  $('informe').innerHTML = `
    <h4>Informe de situación · ${esc(r.nombre)}</h4>
    <div>${esc(r.diocesis)} · Referente: ${esc(r.referente)} · ${fecha(hoyISO())}</div>
    <div class="mt-2"><span class="dot ${r.semaforo}"></span>${esc(r.motivos.join(' · ') || 'Sin observaciones')}</div>
    ${lista('Metas del semestre', F.metas.filter((m) => m.semestre === sem && String(m.anio) === hoyISO().slice(0, 4)).map((m) => `${esc(m.texto)} — ${m.cumplida === null ? 'sin evaluar' : m.cumplida ? 'cumplida' : 'no cumplida'}`), 'Sin metas.')}
    ${lista('Alertas abiertas', de('alerta', false).map((m) => `${esc(m.titulo)} (${esc(m.de)})`), 'Sin alertas abiertas.')}
    ${lista('Tareas pendientes', de('tarea', false).map((m) => `${esc(m.titulo)}${m.vence ? ' — vence ' + fecha(m.vence) : ''}`), 'Sin tareas pendientes.')}
    ${lista('Tareas cumplidas', de('tarea', true).map((m) => esc(m.titulo)), 'Ninguna.')}
    ${F.proyecto ? lista('Etapas y rendiciones', F.hitos.map((h) => `${esc(h.texto)} — ${h.hecho ? 'hecha' : h.vencido ? 'vencida' : 'pendiente'}${h.fecha ? ' (' + fecha(h.fecha) + ')' : ''}`), 'Sin etapas.') : lista('Acciones del semestre', F.acciones.map((a) => `${MESES[a.mes]}: ${esc(a.texto)} — ${a.estado === 'hecha' ? 'hecha' : a.estado === 'no_aplica' ? 'no aplica' : a.vencida ? 'vencida' : 'pendiente'}`), 'Sin acciones.')}
    ${lista('Novedades', de('novedad').map((m) => `${fecha(m.fecha)} · ${esc(m.titulo)}`), 'Sin novedades.')}
    ${lista('Actividades de los últimos 6 meses', F.actividades.filter((a) => new Date(a.fecha) >= desde).map((a) => `${fecha(a.fecha)} · <b>${esc(a.tipo)}</b>: <span class="pre">${esc(a.temas)}</span>`), 'Sin actividades.')}
    ${lista('Personas', F.contactos.map((c) => `${esc(c.nombre)} — ${esc(c.rol)}${c.telefono ? ' · ' + esc(c.telefono) : ''}`), 'Sin personas cargadas.')}`;
  window.print();
}

// ================= Bandeja =================
function tarjetaMsg(m) {
  const [nombre, icono, color] = TIPOS[m.tipo];
  const varias = m.destinos.length > 1;
  const hecho = m.tipo === 'tarea' ? ['hecha', 'pendiente'] : ['resuelta', 'abierta'];
  const avance = m.tipo === 'novedad' ? '' : `<span class="badge text-bg-${m.cerrada ? 'success' : m.tipo === 'alerta' ? 'danger' : 'light border'}">${varias ? `${m.cumplidos} de ${m.destinos.length} ${hecho[0]}s` : m.cerrada ? hecho[0] : hecho[1]}</span>`;
  let marcas = '';
  if (m.tipo !== 'novedad') {
    marcas = `<div class="mb-2">${m.destinos.map((d) => `<label class="form-check d-block m-0 small"><input type="checkbox" class="form-check-input" data-cumplido="${m.id}" data-destino="${d.id}" ${d.cumplido ? 'checked' : ''} ${d.puede_marcar ? '' : 'disabled'}> ${esc(d.nombre)}${d.asignado ? ' · ' + esc(d.asignado) : ''} <span class="${d.cumplido ? 'text-success' : 'text-muted'}">— ${d.cumplido ? hecho[0] : hecho[1]}</span></label>`).join('')}</div>`;
    if (varias && m.puede_borrar && !m.cerrada) marcas += `<button class="btn btn-sm btn-outline-success mb-2" data-cumplido="${m.id}" data-valor="1">Marcar todas como ${hecho[0]}s</button>`;
  }
  const enterados = m.personas && (m.es_mio || admin())
    ? `<div class="small mb-2"><i class="bi bi-eye"></i> Enterados: ${m.enterados} de ${m.personas}${m.faltan.length ? ' · faltan ' + esc(m.faltan.join(', ')) : ''}</div>` : '';
  const paraQuien = m.para === 'todos' ? `Todos los Emaúses (${m.destinos.length})` : m.para === 'referentes' ? `Todos los referentes (${m.destinos.length})`
    : m.destinos.slice(0, 3).map((d) => d.nombre).join(', ') + (m.destinos.length > 3 ? ` y ${m.destinos.length - 3} más` : '');
  const conAtl = !m.atl.length ? '' : `<div class="small mb-2"><i class="bi bi-envelope"></i> A los ATL: ${esc(m.atl.map((a) => `${a.nombre} (${a.emaus || '—'})`).join(', '))}</div>`;
  return `<details class="card border-0 shadow-sm mb-2 msg ${m.sin_leer ? 'nuevo' : ''}" data-msg="${m.id}" ${abiertos.has(m.id) ? 'open' : ''}>
    <summary class="p-3 d-flex flex-wrap gap-2 align-items-center">
      <span class="badge text-bg-${color}"><i class="bi bi-${icono}"></i> ${nombre}</span><b>${esc(m.titulo)}</b>
      ${m.urgente ? '<span class="badge text-bg-warning">Urgente</span>' : ''}${m.solo_nacional ? '<span class="badge text-bg-dark">Solo equipo nacional</span>' : ''}
      ${m.sin_leer ? '<span class="badge text-bg-primary">Sin leer</span>' : ''}<span class="ms-auto">${avance}</span>
      <span class="w-100 small text-muted">De ${esc(m.de)} · para ${esc(paraQuien)} · ${fecha(m.fecha)} · ${esc(m.tema)}${m.vence ? ' · vence ' + fecha(m.vence) : ''}${m.respuestas.length ? ` · <i class="bi bi-chat"></i> ${m.respuestas.length}` : ''}</span>
    </summary>
    <div class="px-3 pb-3 border-top pt-2">
      ${m.detalle ? `<p class="pre mb-2">${esc(m.detalle)}</p>` : ''}${marcas}${conAtl}${enterados}
      ${m.sin_leer && m.para_mi ? `<button class="btn btn-sm btn-primary mb-2" data-visto="${m.id}"><i class="bi bi-check-lg"></i> Enterado</button>` : ''}
      ${m.respuestas.map((r) => `<div class="resp"><span class="small text-muted">${esc(r.de)} · ${fecha(r.fecha)}</span><div class="pre">${esc(r.texto)}</div></div>`).join('')}
      <form class="input-group input-group-sm mt-2" data-responder="${m.id}"><input class="form-control" placeholder="Responder..." maxlength="4000" required><button class="btn btn-outline-primary">Responder</button></form>
      ${m.puede_borrar ? `<button class="btn btn-sm btn-link text-danger px-0 mt-1" data-borrar="mensajes/${m.id}"><i class="bi bi-trash"></i> Borrar</button>` : ''}
    </div>
  </details>`;
}

function pintarBandeja() {
  const tabs = [['mi', 'Para mí', (m) => m.para_mi], ['env', 'Enviados', (m) => m.es_mio],
    ...(admin() ? [['todo', 'Todo el equipo', () => true]] : [])];
  if (!banTab) banTab = admin() ? 'todo' : 'mi';
  $('ban-n').textContent = MSGS.filter((m) => m.sin_leer).length || '';
  $('ban-tabs').innerHTML = tabs.map(([id, t]) => `<li class="nav-item"><a class="nav-link ${banTab === id ? 'active' : ''}" href="#" data-bantab="${id}">${t}</a></li>`).join('');
  const tipo = $('ban-tipo').value;
  const lista = MSGS.filter(tabs.find((t) => t[0] === banTab)[2]).filter((m) => !tipo || m.tipo === tipo)
    .sort((a, b) => a.cerrada - b.cerrada || b.id - a.id);
  $('ban-lista').innerHTML = lista.map(tarjetaMsg).join('') || vacio('No hay mensajes.');
}

function irMensaje(id) {
  const m = MSGS.find((x) => x.id === id);
  if (!m) return;
  banTab = m.para_mi ? 'mi' : m.es_mio ? 'env' : 'todo';
  $('ban-tipo').value = '';
  abiertos.add(id);
  pintarBandeja();
  ver('bandeja');
}

// ================= Nuevo mensaje =================
const tipoNuevo = () => document.querySelector('#n-tipos input:checked').value;
// "Para" admite varios grupos a la vez; cada lista se ve solo si su grupo está tildado
const parasNuevo = () => [...document.querySelectorAll('#n-para input:checked')].map((c) => c.value);
const marcados = () => [...document.querySelectorAll('#n-lista .seccion:not(.hidden) input.dest:checked')].map((c) => c.value);
const idsDe = (letra) => marcados().filter((v) => v.startsWith(letra)).map((v) => Number(v.slice(2)));

function nuevoMensaje(emausId, proyectoId) {
  const previo = proyectoId ? `p:${proyectoId}` : emausId ? `e:${emausId}` : null;
  const rol = OPC.yo.rol;
  $('form-msg').reset();
  $('n-error').classList.add('hidden');
  $('n-tarea').checked = true;
  const equipo = [['todos', 'Todos los Emaúses'], ['algunos', 'Algunos Emaúses o diócesis'], ['referentes', 'Todos los referentes'], ['personas', 'Algunas personas']];
  const atl = [['atl_emaus', 'ATL del Emaús'], ['atl_todos', 'Todos los ATL'], ['atl_algunos', 'Elegir ATL']];
  const paras = rol === 'admin' ? [...equipo, ...atl]
    : [['algunos', rol === 'responsable' ? 'Mis Emaúses' : 'Emaúses o diócesis'], ['personas', rol === 'responsable' ? 'Equipo nacional' : 'Personas'], atl[0], atl[2]];
  // un admin elige siempre: con varias opciones a la vez, "todos" marcado de antemano se mandaría sin querer
  const elegida = previo || rol !== 'admin' ? 'algunos' : null;
  $('n-para').innerHTML = paras.filter(([v]) => OPC.atl.length || !v.startsWith('atl_'))
    .map(([v, t]) => `${v === 'atl_emaus' ? '<div class="w-100"></div>' : ''}<label class="form-check m-0"><input type="checkbox" class="form-check-input" name="n-para" value="${v}" ${v === elegida ? 'checked' : ''}> ${t}</label>`).join('');
  $('n-tema').innerHTML = opciones(OPC.temas);
  $('n-tema').value = 'Otro';
  armarListas(previo);
  modal('modal-msg').show();
}

function armarListas(previo) {
  const chk = (v, t, marcado) => `<label class="form-check d-block m-0"><input type="checkbox" class="form-check-input dest" value="${v}" ${marcado ? 'checked' : ''}> ${esc(t)}</label>`;
  const porDiocesis = (espacios, item) => [...new Set(espacios.map((e) => e.diocesis))].sort().map((dio) => `<div class="grupo mb-1"><label class="form-check d-block m-0 fw-semibold"><input type="checkbox" class="form-check-input todo-dio"> ${esc(dio)}</label><div class="ms-3">${espacios.filter((e) => e.diocesis === dio).map(item).join('')}</div></div>`).join('');
  const espacios = [...OPC.emaus.map((e) => ({ ...e, v: `e:${e.id}`, t: e.nombre })), ...OPC.proyectos.map((p) => ({ ...p, v: `p:${p.id}`, t: `${p.nombre} (proyecto)` }))];
  const gente = OPC.yo.rol === 'responsable' ? OPC.equipo : [...OPC.equipo, ...OPC.referentes.filter((r) => r.id !== OPC.yo.id)];
  const conAtl = OPC.emaus.map((e) => ({ ...e, atl: OPC.atl.filter((a) => a.emaus_id === e.id) })).filter((e) => e.atl.length);
  const seccion = (id, titulo, cuerpo) => `<div class="seccion hidden" data-seccion="${id}"><div class="small fw-semibold text-muted">${titulo}</div>${cuerpo}</div>`;
  $('n-lista').innerHTML = seccion('algunos', 'Emaúses', porDiocesis(espacios, (e) => chk(e.v, e.t, e.v === previo)))
    + seccion('personas', 'Personas', `<div id="n-yo">${chk(`u:${OPC.yo.id}`, `Yo (${OPC.yo.nombre})`)}</div>${gente.map((p) => chk(`u:${p.id}`, p.nombre)).join('')}`)
    + seccion('atl_algunos', 'ATL', porDiocesis(conAtl, (e) => e.atl.map((a) => chk(`a:${a.id}`, `${a.nombre} · ${e.nombre}`)).join('')));
  ajustarNuevo();
}

// A qué ATL les va a llegar con lo tildado ahora
function atlElegidos() {
  const paras = parasNuevo();
  if (paras.includes('atl_todos')) return { atl: OPC.atl, sin: [] };
  const emaus = paras.includes('todos') ? OPC.emaus.map((e) => e.id) : idsDe('e:');
  const del = paras.includes('atl_emaus') ? emaus : [], sueltos = paras.includes('atl_algunos') ? idsDe('a:') : [];
  return {
    atl: OPC.atl.filter((a) => del.includes(a.emaus_id) || sueltos.includes(a.id)),
    sin: OPC.emaus.filter((e) => del.includes(e.id) && !OPC.atl.some((a) => a.emaus_id === e.id)).map((e) => e.nombre),
  };
}

// Opciones que se pisan: al tildar una se destilda la otra
const SE_PISAN = {
  todos: ['algunos'], algunos: ['todos'],
  atl_todos: ['atl_emaus', 'atl_algunos'], atl_emaus: ['atl_todos'], atl_algunos: ['atl_todos'],
};

function ajustarNuevo(cambiada) {
  const tipo = tipoNuevo(), yo = $('n-yo'), casilla = (v) => document.querySelector(`#n-para input[value=${v}]`);
  if (casilla(cambiada)?.checked) (SE_PISAN[cambiada] || []).forEach((v) => { const c = casilla(v); if (c) c.checked = false; });
  const paras = parasNuevo();
  // la lista de Emaúses sirve tanto para mandarles a ellos como a sus ATL
  const conLista = (s) => paras.includes(s) || (s === 'algunos' && paras.includes('atl_emaus') && !paras.includes('todos'));
  document.querySelectorAll('#n-lista .seccion').forEach((s) => s.classList.toggle('hidden', !conLista(s.dataset.seccion)));
  $('n-lista').classList.toggle('hidden', !document.querySelector('#n-lista .seccion:not(.hidden)'));
  if (yo) {
    yo.classList.toggle('hidden', tipo === 'novedad');
    if (tipo === 'novedad') yo.querySelector('input').checked = false;
  }
  const unSolo = tipo === 'tarea' && paras.includes('algunos') && !paras.includes('todos') && idsDe('e:').length + idsDe('p:').length === 1;
  const { atl, sin } = atlElegidos();
  $('n-ayuda').textContent = TIPOS[tipo][3];
  $('n-atl').textContent = [
    atl.length > 6 ? `${atl.length} ATL` : atl.length ? `ATL: ${atl.map((a) => a.nombre).join(', ')}` : '',
    atl.length && tipo === 'tarea' ? 'quedan a cargo' : '',
    sin.length ? `Sin ATL cargado: ${sin.join(', ')}` : '',
  ].filter(Boolean).join(' · ');
  $('n-vence-caja').classList.toggle('hidden', tipo !== 'tarea');
  $('n-asig-caja').classList.toggle('hidden', !unSolo);
  const sinSolo = tipo === 'tarea' || OPC.yo.rol === 'responsable' || paras.some((v) => v.startsWith('atl_'));
  $('n-solo-caja').classList.toggle('hidden', sinSolo);
  if (sinSolo) $('n-solo').checked = false;
  $('n-contactos').innerHTML = unSolo && FICHA && marcados().includes(`${FICHA.proyecto ? 'p' : 'e'}:${FICHA.resumen.id}`)
    ? FICHA.contactos.map((c) => `<option value="${esc(c.nombre + ' · ' + c.rol)}">`).join('') : '';
}

async function enviarMensaje(e) {
  e.preventDefault();
  const paras = parasNuevo(), boton = e.submitter, con = (v) => paras.includes(v);
  if (!paras.length) {
    $('n-error').textContent = 'Elegí para quién es';
    $('n-error').classList.remove('hidden');
    return;
  }
  boton.disabled = true;
  try {
    const res = await api.post('/seguimiento/mensajes', {
      tipo: tipoNuevo(), paras, atl_ids: con('atl_algunos') ? idsDe('a:') : [], titulo: $('n-titulo').value, detalle: $('n-detalle').value, tema: $('n-tema').value,
      vence: $('n-vence').value || null, urgente: $('n-urgente').checked, solo_nacional: $('n-solo').checked,
      emaus_ids: con('algunos') || con('atl_emaus') ? idsDe('e:') : [], proyecto_ids: con('algunos') ? idsDe('p:') : [],
      usuario_ids: con('personas') ? idsDe('u:') : [],
      asignado: $('n-asig').value, por_mail: $('n-mail').checked,
    });
    modal('modal-msg').hide();
    mostrarAviso(res.aviso);
    await intentar(refrescar);
  } catch (err) {
    $('n-error').textContent = err.message;
    $('n-error').classList.remove('hidden');
  } finally {
    boton.disabled = false;
  }
}

function mostrarAviso(a) {
  const conTel = a.personas.filter((p) => p.telefono), sinTel = a.personas.filter((p) => !p.telefono);
  const equipo = a.personas.filter((p) => !p.texto).length; // los ATL se cuentan aparte
  const mail = !a.mail_pedido ? 'No se pidió aviso por mail.'
    : !a.mail_configurado ? 'El envío de mails todavía no está configurado.'
      : `Mails enviados: ${a.mails_enviados} de ${equipo}.`;
  $('av-cuerpo').innerHTML = `
    <div class="alert alert-success py-2 small">Guardado.</div>
    ${a.abierto ? '' : '<div class="small text-muted mb-2">Vista de prueba: solo se avisa a administradores.</div>'}
    ${equipo || !a.mail_pedido || !a.mail_configurado ? `<div class="small mb-2"><i class="bi bi-envelope"></i> ${mail}</div>` : ''}
    ${a.atl && a.mail_pedido ? `<div class="small mb-2">A los ATL: ${a.atl_enviados} de ${a.atl}.${a.abierto ? '' : ' En la vista de prueba solo sale si su mail es el de un administrador.'}</div>` : ''}
    ${a.push_enviados ? `<div class="small mb-2"><i class="bi bi-phone"></i> Avisos al celular: ${a.push_enviados}.</div>` : ''}
    ${conTel.length ? `<div class="small mb-1">Avisar por WhatsApp:</div><div class="d-flex flex-wrap gap-2 mb-2">${conTel.map((p) => `<a class="btn btn-sm btn-success" target="_blank" rel="noopener" href="https://wa.me/${p.telefono}?text=${encodeURIComponent(p.texto || a.texto)}"><i class="bi bi-whatsapp"></i> ${esc(p.nombre)}</a>`).join('')}</div>` : ''}
    ${sinTel.length ? `<div class="small text-muted">Sin teléfono cargado: ${esc(sinTel.map((p) => p.nombre).join(', '))}.</div>` : ''}
    ${a.personas.length ? '' : '<div class="small text-muted">No hay a quién avisar.</div>'}`;
  modal('modal-aviso').show();
}

// ================= Actividades y contactos =================
function nuevaActividad(emausId, proyectoId) {
  $('form-act').reset();
  agendaARegistrar = null;
  $('a-lista').innerHTML = '';
  $('a-error').classList.add('hidden');
  const grupo = (titulo, letra, lista) => (lista.length ? `<optgroup label="${titulo}">${lista.map((e) => `<option value="${letra}:${e.id}">${esc(e.nombre)}</option>`).join('')}</optgroup>` : '');
  $('a-emaus').innerHTML = grupo('Emaúses', 'e', OPC.emaus) + grupo('Proyectos', 'p', OPC.proyectos);
  if (emausId) $('a-emaus').value = `e:${emausId}`;
  if (proyectoId) $('a-emaus').value = `p:${proyectoId}`;
  $('a-archivos-caja').classList.toggle('hidden', !OPC.adjuntos);
  $('a-tipo').innerHTML = opciones(OPC.tipos_actividad);
  $('a-fecha').value = hoyISO();
  $('a-fecha').max = hoyISO();
  modal('modal-act').show();
}

async function guardarActividad(e) {
  e.preventDefault();
  const boton = e.submitter;
  boton.disabled = true;
  try {
    const [letra, id] = $('a-emaus').value.split(':');
    const archivos = [...$('a-archivos').files];
    const nueva = await api.post('/seguimiento/actividades', {
      [letra === 'p' ? 'proyecto_id' : 'emaus_id']: Number(id), tipo: $('a-tipo').value, fecha: $('a-fecha').value, temas: $('a-temas').value,
      con_quien: $('a-quien').value, proximo_paso: $('a-paso').value, vence: $('a-vence').value || null, agenda_id: agendaARegistrar,
    });
    modal('modal-act').hide();
    await intentar(async () => {
      try { await subirVarios(archivos, { actividad_id: nueva.id }); } finally { await refrescar(); }
    });
  } catch (err) {
    $('a-error').textContent = err.message;
    $('a-error').classList.remove('hidden');
  } finally {
    boton.disabled = false;
  }
}

function editarContacto(id) {
  const c = FICHA.contactos.find((x) => x.id === id);
  contactoId = id || null;
  $('form-con').reset();
  $('c-roles').innerHTML = opciones(OPC.roles_contacto);
  if (c) { $('c-nombre').value = c.nombre; $('c-rol').value = c.rol; $('c-tel').value = c.telefono || ''; $('c-mail').value = c.mail || ''; }
  $('c-atl').innerHTML = '';
  elegirAtl();
  modal('modal-con').show();
}

// Con rol ATL, el mail del contacto pasa a ser el ingreso del usuario ATL de ese Emaús
function elegirAtl() {
  const es = !FICHA.proyecto && $('c-rol').value.trim().toUpperCase() === 'ATL';
  const cuentas = es ? FICHA.atl || [] : [];
  $('c-atl-caja').classList.toggle('hidden', !cuentas.length);
  $('c-atl-sin').classList.toggle('hidden', !es || cuentas.length > 0);
  if (!cuentas.length) return;
  const select = $('c-atl'), limpio = (v) => v.trim().toLowerCase();
  if (!select.options.length) {
    delete select.dataset.elegido;
    select.innerHTML = `${cuentas.map((a) => `<option value="${a.id}">${esc(a.nombre)} · ${esc(a.mail)}</option>`).join('')}<option value="0">Ninguno: es solo un contacto</option>`;
  }
  if (select.dataset.elegido) return;
  const suyo = cuentas.find((a) => limpio(a.mail) === limpio($('c-mail').value) || limpio(a.nombre) === limpio($('c-nombre').value))
    || (cuentas.length === 1 ? cuentas[0] : null);
  select.value = suyo ? suyo.id : 0;
}

async function guardarContacto(e) {
  e.preventDefault();
  const datos = { ...deFicha(), nombre: $('c-nombre').value, rol: $('c-rol').value, telefono: $('c-tel').value, mail: $('c-mail').value };
  if (!$('c-atl-caja').classList.contains('hidden')) datos.atl_id = Number($('c-atl').value);
  await intentar(async () => {
    if (contactoId) await api.put(`/seguimiento/contactos/${contactoId}`, datos);
    else await api.post('/seguimiento/contactos', datos);
    await refrescar();
  });
  modal('modal-con').hide();
}

// ================= Acciones mensuales (admin) =================
async function cargarAcciones() {
  const lista = await api.get('/seguimiento/acciones');
  $('ac-lista').innerHTML = tabla(['Acción', 'Meses', ''], lista.map((a) => `<tr><td>${esc(a.texto)}</td><td class="small">${a.meses.length === 12 ? 'Todos los meses' : a.meses.map((m) => MESES[m]).join(', ')}</td><td><button class="btn btn-sm btn-link text-danger p-0" data-borrar="acciones/${a.id}" title="Quitar"><i class="bi bi-trash"></i></button></td></tr>`), 'Todavía no hay acciones cargadas.');
}

// ================= Eventos =================
document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-ver],[data-kpi],[data-emaus],[data-tab],[data-bantab],[data-borrar],[data-visto],[data-ir],[data-accion],button[data-cumplido],summary');
  if (!t) return;
  const d = t.dataset;
  if (t.tagName === 'SUMMARY') {
    const id = Number(t.parentElement.dataset.msg);
    if (t.parentElement.open) abiertos.delete(id); else abiertos.add(id);
    return;
  }
  e.preventDefault();
  if (d.ver) { ver(d.ver); if (d.ver === 'acciones') intentar(cargarAcciones); }
  else if (d.kpi) { filtroKpi = d.kpi === 'todos' || filtroKpi === d.kpi ? null : d.kpi; pintarPanel(); }
  else if (d.emaus) abrirFicha(Number(d.emaus));
  else if (d.tab) { tabFicha = d.tab; FICHA.avisoEE = null; pintarFicha(); }
  else if (d.bantab) { banTab = d.bantab; pintarBandeja(); }
  else if (d.ir) irMensaje(Number(d.ir));
  else if (d.visto) intentar(async () => { await api.post(`/seguimiento/mensajes/${d.visto}/visto`); await refrescar(); });
  else if (d.cumplido) intentar(async () => { await api.post(`/seguimiento/mensajes/${d.cumplido}/cumplido`, { valor: true, destino_id: d.destino ? Number(d.destino) : null }); await refrescar(); });
  else if (d.accion) intentar(async () => {
    await api.put(`/seguimiento/acciones/${d.accion}/estado`, { emaus_id: FICHA.resumen.id, anio: Number(d.anio), mes: Number(d.mes), estado: d.estado || null });
    await refrescar();
  });
  else if (d.borrar && confirm('¿Borrar? No se puede deshacer.')) intentar(async () => {
    await api.delete(`/seguimiento/${d.borrar}`);
    if (d.borrar.startsWith('acciones/')) await cargarAcciones();
    await refrescar();
  });
});

document.addEventListener('change', (e) => {
  const t = e.target;
  if (t.matches('input[data-cumplido]')) intentar(async () => {
    await api.post(`/seguimiento/mensajes/${t.dataset.cumplido}/cumplido`, { valor: t.checked, destino_id: Number(t.dataset.destino) });
    await refrescar();
  });
  else if (t.dataset.meta) intentar(async () => {
    await api.patch(`/seguimiento/metas/${t.dataset.meta}`, { cumplida: t.value ? t.value === 'si' : null });
    await refrescar();
  });
  else if (t.name === 'n-para') ajustarNuevo(t.value);
  else if (t.name === 'n-tipo') ajustarNuevo();
  else if (t.closest('#n-lista')) {
    if (t.classList.contains('todo-dio')) t.closest('.grupo').querySelectorAll('.dest').forEach((c) => { c.checked = t.checked; });
    ajustarNuevo();
  }
});

document.addEventListener('submit', (e) => {
  const f = e.target;
  if (f.id === 'form-msg') enviarMensaje(e);
  else if (f.id === 'form-act') guardarActividad(e);
  else if (f.id === 'form-con') guardarContacto(e);
  else if (f.id === 'form-meta') {
    e.preventDefault();
    intentar(async () => { await api.post('/seguimiento/metas', { ...deFicha(), texto: $('m-texto').value }); await refrescar(); });
  } else if (f.id === 'form-accion') {
    e.preventDefault();
    intentar(async () => {
      const meses = [...document.querySelectorAll('#ac-meses input:checked')].map((c) => Number(c.value));
      await api.post('/seguimiento/acciones', { texto: $('ac-texto').value, meses });
      f.reset();
      await cargarAcciones();
      await refrescar();
    });
  } else if (f.dataset.responder) {
    e.preventDefault();
    intentar(async () => { await api.post(`/seguimiento/mensajes/${f.dataset.responder}/respuestas`, { texto: f.querySelector('input').value }); await refrescar(); });
  }
});

$('p-filtro').addEventListener('input', pintarPanel);
$('ban-tipo').addEventListener('change', pintarBandeja);

async function cargarOpciones() { OPC = await api.get('/seguimiento/opciones'); }

intentar(async () => {
  const acceso = await api.get('/seguimiento/acceso');
  if (!acceso.habilitado) { window.location.href = session.rol() === 'btu' ? '/pages/btu.html' : '/pages/control.html'; return; }
  await cargarOpciones();
  $('aviso-prueba').classList.toggle('hidden', OPC.abierto);
  document.querySelectorAll('.solo-admin').forEach((x) => x.classList.toggle('hidden', !admin()));
  $('ac-meses').innerHTML = MESES.slice(1).map((m, i) => `<label class="form-check form-check-inline small text-capitalize"><input type="checkbox" class="form-check-input" value="${i + 1}"> ${m}</label>`).join('');
  if (OPC.yo.rol === 'btu') {
    document.querySelectorAll('.solo-panel').forEach((x) => x.classList.add('hidden'));
    ver('bandeja');
    $('ag-volver').dataset.ver = 'bandeja';
  }
  await refrescar();
  revisarAvisos();
  const enlace = location.hash.match(/^#mensaje-(\d+)$/);
  if (enlace) irMensaje(Number(enlace[1]));
  const dia = location.hash.match(/^#agenda-(\d{4}-\d{2}-\d{2})$/);
  if (dia) abrirAgenda(dia[1]);
});

document.addEventListener('input', (e) => { if (['c-rol', 'c-nombre', 'c-mail'].includes(e.target.id)) elegirAtl(); });
document.addEventListener('change', (e) => { if (e.target.id === 'c-atl') e.target.dataset.elegido = '1'; });
