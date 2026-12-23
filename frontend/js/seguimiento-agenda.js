// Agenda: mes y lista, y programar reuniones y visitas

const AG = { mes: null, dia: null, datos: null, vista: window.innerWidth < 768 ? 'lista' : 'mes', espacio: '', persona: '', ocultas: new Set() };
let agEnEdicion = null, agendaARegistrar = null;

const CLASES = { reunion: ['Reuniones y visitas', 'bi-people'], tarea: ['Tareas', 'bi-check2-square'], proyecto: ['Proyectos', 'bi-flag'], acciones: ['Acciones del mes', 'bi-list-check'] };
const claseDe = (e) => (e.clase === 'actividad' ? 'reunion' : e.clase);
const nombreMes = (m) => new Date(`${m}-15T12:00`).toLocaleDateString('es-AR', { month: 'long', year: 'numeric' });
const mayuscula = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const diaLargo = (d) => mayuscula(new Date(`${d}T12:00`).toLocaleDateString('es-AR', { weekday: 'long', day: 'numeric', month: 'long' }));
const ultimoDia = (m) => new Date(Number(m.slice(0, 4)), Number(m.slice(5, 7)), 0).getDate();

async function abrirAgenda(diaISO) {
  AG.dia = diaISO || null;
  AG.mes = (diaISO || AG.mes || hoyISO()).slice(0, 7);
  ver('agenda');
  await intentar(cargarAgenda);
  revisarRespuestas();
}

async function cargarAgenda() {
  const mes = AG.mes;
  const datos = await api.get(`/seguimiento/agenda?desde=${mes}-01&hasta=${mes}-${String(ultimoDia(mes)).padStart(2, '0')}`);
  if (mes !== AG.mes) return;  // ya se pasó a otro mes
  AG.datos = datos;
  pintarAgenda();
}

const pasaFiltro = (d) => (!AG.espacio || d.espacio === AG.espacio) && (!AG.persona || d.personas.includes(Number(AG.persona)));

// Lo que se ve con los filtros puestos; en las tareas, el estado es el de los destinatarios filtrados
function eventosVisibles() {
  return AG.datos.eventos.flatMap((e) => {
    const destinos = e.destinos.filter(pasaFiltro);
    if (!destinos.length || AG.ocultas.has(claseDe(e))) return [];
    if (e.clase !== 'tarea') return [e];
    return [{ ...e, estado: destinos.every((d) => d.cumplido) ? 'hecha' : e.estado }];
  });
}

const colorDe = (e) => (e.estado === 'vencida' ? '#c0392b' : e.estado === 'hecha' ? '#6c757d' : { reunion: '#1565c0', tarea: '#d98200', proyecto: '#7b3fa0' }[claseDe(e)]);

function pintarAgenda() {
  if (!AG.datos) return;
  const eventos = eventosVisibles();
  const espacios = [...OPC.emaus.map((e) => [`e:${e.id}`, e.nombre]), ...OPC.proyectos.map((p) => [`p:${p.id}`, `${p.nombre} (proyecto)`])];
  const opc = (lista, elegido) => lista.map(([v, t]) => `<option value="${v}" ${String(v) === String(elegido) ? 'selected' : ''}>${esc(t)}</option>`).join('');
  $('ag-filtros').innerHTML = `
    ${OPC.yo.rol === 'btu' ? '' : `<select class="form-select form-select-sm w-auto" data-agf="espacio" aria-label="Emaús o proyecto"><option value="">Todos los Emaúses y proyectos</option>${opc(espacios, AG.espacio)}</select>`}
    <select class="form-select form-select-sm w-auto" data-agf="persona" aria-label="Persona"><option value="">Todas las personas</option>${opc(AG.datos.personas.map((p) => [p.id, p.id === OPC.yo.id ? `Yo (${p.nombre})` : p.nombre]), AG.persona)}</select>
    ${Object.entries(CLASES).map(([id, [t]]) => `<label class="form-check form-check-inline small m-0"><input type="checkbox" class="form-check-input" data-agclase="${id}" ${AG.ocultas.has(id) ? '' : 'checked'}> ${t}</label>`).join('')}`;
  $('ag-mes').textContent = mayuscula(nombreMes(AG.mes));
  document.querySelectorAll('[data-agvista]').forEach((b) => b.classList.toggle('active', b.dataset.agvista === AG.vista));
  $('ag-grilla').classList.toggle('hidden', AG.vista !== 'mes');
  if (AG.vista === 'mes') pintarGrilla(eventos);
  pintarAcciones();
  pintarLista(AG.dia ? eventos.filter((e) => e.fecha === AG.dia) : eventos);
}

function pintarGrilla(eventos) {
  const primero = (new Date(`${AG.mes}-01T12:00`).getDay() + 6) % 7;  // la semana arranca el lunes
  const celdas = Array(primero).fill('<div></div>');
  for (let n = 1; n <= ultimoDia(AG.mes); n += 1) {
    const d = `${AG.mes}-${String(n).padStart(2, '0')}`;
    const del = eventos.filter((e) => e.fecha === d).sort((a, b) => (a.estado === 'hecha') - (b.estado === 'hecha'));
    celdas.push(`<button type="button" class="ag-dia ${d === hoyISO() ? 'hoy' : ''} ${d === AG.dia ? 'elegido' : ''}" data-agdia="${d}" aria-label="${diaLargo(d)}: ${del.length} en la agenda"><b>${n}</b>
      <span class="ag-textos">${del.slice(0, 3).map((e) => `<span style="border-color:${colorDe(e)}">${e.hora ? e.hora + ' ' : ''}${esc(e.titulo)}</span>`).join('')}${del.length > 3 ? `<em>+${del.length - 3}</em>` : ''}</span>
      <span class="ag-puntos">${del.slice(0, 6).map((e) => `<i style="background:${colorDe(e)}"></i>`).join('')}</span></button>`);
  }
  $('ag-grilla').innerHTML = `<div class="ag-semana">${['Lun', 'Mar', 'Mié', 'Jue', 'Vie', 'Sáb', 'Dom'].map((x) => `<div>${x}</div>`).join('')}</div><div class="ag-celdas">${celdas.join('')}</div>`;
}

function pintarAcciones() {
  const filas = AG.ocultas.has('acciones') ? [] : AG.datos.acciones.map((a) => {
    const emaus = a.emaus.filter(pasaFiltro);
    const hechas = emaus.filter((e) => e.estado === 'hecha').length, aplican = emaus.filter((e) => e.estado !== 'no_aplica').length;
    return emaus.length ? `<li>${esc(a.texto)} <span class="small text-muted">· ${AG.espacio ? (hechas ? 'hecha' : aplican ? 'pendiente' : 'no aplica') : `${hechas} de ${aplican} Emaúses`}</span></li>` : '';
  }).filter(Boolean);
  $('ag-acciones').innerHTML = filas.length ? `<div class="card border-0 shadow-sm p-2 mb-2"><h6 class="mb-1"><i class="bi bi-list-check"></i> Acciones del mes</h6><ul class="mb-0">${filas.join('')}</ul></div>` : '';
}

const RESPUESTAS = { si: ['bi-check-circle-fill text-success', 'Va'], no: ['bi-x-circle-fill text-danger', 'No puede'], quizas: ['bi-question-circle-fill text-warning', 'Quizás'] };
function conRespuesta(p) {
  const r = RESPUESTAS[p.respuesta];
  return `<span class="text-nowrap">${esc(p.nombre)}${r ? ` <i class="bi ${r[0]}" title="${r[1]}"></i> <span>${r[1].toLowerCase()}</span>` : p.invitado ? ' <span class="fst-italic">(sin responder)</span>' : ''}</span>`;
}

// Alguien pudo haber contestado por mail: se revisa sin frenar la pantalla
async function revisarRespuestas() {
  try {
    const r = await api.post('/seguimiento/agenda/respuestas');
    if (r.nuevas) await refrescar();
  } catch { /* se ve en la próxima */ }
}

function filaEvento(e) {
  const btu = OPC.yo.rol === 'btu';
  const estados = { programada: '', hecha: 'Hecha', pendiente: '', vencida: 'Vencida', 'sin registrar': 'Sin registrar' };
  const botones = [
    e.clase === 'tarea' ? `<button class="btn btn-sm btn-outline-primary" data-agmsg="${e.id}">Ver tarea</button>` : '',
    e.clase === 'reunion' && e.estado !== 'hecha' && (e.emaus_id || e.proyecto_id) && e.fecha <= hoyISO() && !btu ? `<button class="btn btn-sm btn-success" data-agregistrar="${e.id}">Registrar lo que pasó</button>` : '',
    e.puede_editar ? `<button class="btn btn-sm btn-outline-secondary" data-ageditar="${e.id}" title="Cambiar"><i class="bi bi-pencil"></i></button><button class="btn btn-sm btn-outline-danger" data-agcancelar="${e.id}">Cancelar</button>` : '',
    !btu && e.emaus_id && vistaActual() === 'agenda' ? `<button class="btn btn-sm btn-link p-0" data-emaus="${e.emaus_id}">Ficha</button>` : '',
  ].join('');
  return `<div class="d-flex flex-wrap gap-2 align-items-start border-start border-4 ps-2 py-1 mb-2" style="border-color:${colorDe(e)} !important">
    <div class="flex-grow-1"><div><i class="bi ${CLASES[claseDe(e)][1]}"></i> ${e.hora ? `<b>${e.hora}</b> ` : ''}${esc(e.titulo)}${estados[e.estado] ? ` <span class="badge ${e.estado === 'vencida' ? 'text-bg-danger' : 'text-bg-light border'}">${estados[e.estado]}</span>` : ''}</div>
      <div class="small text-muted">${esc([e.tipo, e.espacio, e.lugar].filter(Boolean).join(' · '))}</div>
      ${e.con?.length ? `<div class="small text-muted">Con ${e.con.map(conRespuesta).join(', ')}</div>` : ''}</div>
    <div class="d-flex flex-wrap gap-1">${botones}</div></div>`;
}

function pintarLista(eventos) {
  const dias = [...new Set(eventos.map((e) => e.fecha))];
  const volver = AG.dia ? `<div class="d-flex gap-2 align-items-center mb-2"><b>${diaLargo(AG.dia)}</b><button class="btn btn-sm btn-link p-0" data-agdia="">Ver todo el mes</button></div>` : '';
  $('ag-lista').innerHTML = volver + (dias.map((d) => `<div class="card border-0 shadow-sm p-2 mb-2">${AG.dia ? '' : `<h6 class="mb-2">${diaLargo(d)}</h6>`}${eventos.filter((e) => e.fecha === d).map(filaEvento).join('')}</div>`).join('')
    || vacio(AG.dia ? 'No hay nada ese día.' : 'No hay nada en la agenda este mes.'));
}

// ===== Programar =====
function programar(emausId, proyectoId, ev) {
  agEnEdicion = ev || null;
  $('form-agenda').reset();
  $('g-error').classList.add('hidden');
  $('g-titulo-modal').textContent = ev ? 'Cambiar reunión o visita' : 'Programar reunión o visita';
  const grupo = (titulo, letra, lista) => (lista.length ? `<optgroup label="${titulo}">${lista.map((x) => `<option value="${letra}:${x.id}">${esc(x.nombre)}</option>`).join('')}</optgroup>` : '');
  $('g-espacio').innerHTML = `<option value="">Sin Emaús ni proyecto (equipo)</option>${OPC.yo.rol === 'btu' ? '' : grupo('Emaúses', 'e', OPC.emaus) + grupo('Proyectos', 'p', OPC.proyectos)}`;
  const emaus = ev ? ev.emaus_id : emausId, proyecto = ev ? ev.proyecto_id : proyectoId;
  $('g-espacio').value = emaus ? `e:${emaus}` : proyecto ? `p:${proyecto}` : '';
  $('g-tipo').innerHTML = opciones(OPC.tipos_actividad);
  const gente = OPC.yo.rol === 'responsable' ? OPC.equipo : [...OPC.equipo, ...OPC.referentes.filter((r) => r.id !== OPC.yo.id)];
  const marcados = ev ? ev.participantes : [OPC.yo.id];
  $('g-gente').innerHTML = [{ id: OPC.yo.id, nombre: `Yo (${OPC.yo.nombre})` }, ...gente].map((p) => `<label class="form-check d-block m-0"><input type="checkbox" class="form-check-input" value="${p.id}" ${marcados.includes(p.id) ? 'checked' : ''}> ${esc(p.nombre)}</label>`).join('');
  $('g-fecha').value = ev ? ev.fecha : (AG.dia && AG.dia >= hoyISO() && vistaActual() === 'agenda' ? AG.dia : hoyISO());
  $('g-fecha').min = ev && ev.fecha < hoyISO() ? ev.fecha : hoyISO();
  if (ev) {
    $('g-tipo').value = ev.tipo; $('g-asunto').value = ev.titulo; $('g-hora').value = ev.hora || '';
    $('g-duracion').value = ev.duracion_min || 60; $('g-lugar').value = ev.lugar || ''; $('g-detalle').value = ev.detalle || ''; $('g-mails').value = ev.invitados;
  }
  sugerirContactos();
  modal('modal-agenda').show();
}

async function sugerirContactos() {
  const valor = $('g-espacio').value;
  $('g-contactos').innerHTML = '';
  if (!valor) return;
  const [letra, id] = valor.split(':');
  try {
    const lista = await api.get(`/seguimiento/agenda/contactos?${letra === 'p' ? 'proyecto_id' : 'emaus_id'}=${id}`);
    if (valor !== $('g-espacio').value) return;
    $('g-contactos').innerHTML = lista.map((c) => `<button type="button" class="btn btn-sm btn-outline-secondary" data-agmail="${esc(c.mail)}"><i class="bi bi-plus"></i> ${esc(c.nombre)}</button>`).join('');
  } catch { /* sin sugerencias */ }
}

function avisoInvitacion(i) {
  const texto = !i ? 'No se mandó invitación.'
    : !i.configurado ? 'El envío de mails todavía no está configurado.'
      : `Invitaciones enviadas: ${i.enviados} de ${i.pedidos}.${i.anulados ? ` Se avisó la anulación a ${i.anulados}.` : ''}`;
  $('av-cuerpo').innerHTML = `<div class="alert alert-success py-2 small">Guardado.</div>
    ${i && !i.abierto ? '<div class="small text-muted mb-2">Vista de prueba: solo se invita a administradores.</div>' : ''}
    <div class="small"><i class="bi bi-envelope"></i> ${texto}</div>
    ${i?.enviados ? '<div class="small text-muted mt-1">Cada persona la ve en su calendario al aceptarla desde el mail. En la agenda vas a ver quién confirmó.</div>' : ''}`;
  modal('modal-aviso').show();
}

async function guardarAgenda(e) {
  e.preventDefault();
  const boton = e.submitter;
  boton.disabled = true;
  const [letra, id] = $('g-espacio').value.split(':');
  const datos = {
    tipo: $('g-tipo').value, titulo: $('g-asunto').value, fecha: $('g-fecha').value, hora: $('g-hora').value || null,
    duracion_min: Number($('g-duracion').value), lugar: $('g-lugar').value, detalle: $('g-detalle').value,
    emaus_id: letra === 'e' ? Number(id) : null, proyecto_id: letra === 'p' ? Number(id) : null,
    participantes: [...document.querySelectorAll('#g-gente input:checked')].map((c) => Number(c.value)),
    invitados: $('g-mails').value, invitar: $('g-invitar').checked,
  };
  try {
    const res = agEnEdicion ? await api.put(`/seguimiento/agenda/${agEnEdicion.id}`, datos) : await api.post('/seguimiento/agenda', datos);
    modal('modal-agenda').hide();
    avisoInvitacion(res.invitacion);
    AG.mes = datos.fecha.slice(0, 7);
    if (AG.dia) AG.dia = datos.fecha;
    await intentar(refrescar);
  } catch (err) {
    $('g-error').textContent = err.message;
    $('g-error').classList.remove('hidden');
  } finally {
    boton.disabled = false;
  }
}

// Desde una reunión programada: abre "Registrar actividad" ya completa
function registrarProgramada(ev) {
  nuevaActividad(ev.emaus_id, ev.proyecto_id);
  agendaARegistrar = ev.id;
  $('a-tipo').value = ev.tipo;
  $('a-fecha').value = ev.fecha;
  $('a-quien').value = (ev.con || []).filter((p) => p.respuesta !== 'no').map((p) => p.nombre).join(', ').slice(0, 300);
  $('a-temas').value = [ev.titulo, ev.detalle].filter(Boolean).join('\n');
}

// cada pantalla usa sus propios datos, así no se edita una copia vieja
const eventoDe = (id) => (vistaActual() === 'ficha' ? FICHA.programado : AG.datos.eventos.filter((e) => e.clase === 'reunion')).find((e) => e.id === id);

document.addEventListener('click', (e) => {
  const t = e.target.closest('[data-agdia],[data-agvista],[data-agpaso],[data-agmsg],[data-agregistrar],[data-ageditar],[data-agcancelar],[data-agmail],[data-agabrir]');
  if (!t) return;
  e.preventDefault();
  const d = t.dataset;
  if (d.agdia !== undefined) { AG.dia = d.agdia || null; pintarAgenda(); }
  else if (d.agvista) { AG.vista = d.agvista; AG.dia = null; pintarAgenda(); }
  else if (d.agpaso) {
    const m = new Date(`${AG.mes}-15T12:00`);
    m.setMonth(m.getMonth() + Number(d.agpaso));
    AG.mes = Number(d.agpaso) ? m.toISOString().slice(0, 7) : hoyISO().slice(0, 7);
    AG.dia = null;
    intentar(cargarAgenda);
  } else if (d.agmsg) irMensaje(Number(d.agmsg));
  else if (d.agregistrar) registrarProgramada(eventoDe(Number(d.agregistrar)));
  else if (d.ageditar) programar(null, null, eventoDe(Number(d.ageditar)));
  else if (d.agcancelar) {
    if (confirm('¿Cancelar? Si se mandaron invitaciones, se avisa por mail que no se hace.')) intentar(async () => {
      const res = await api.delete(`/seguimiento/agenda/${d.agcancelar}`);
      if (res?.invitacion?.anulados) avisoInvitacion(res.invitacion);
      await refrescar();
    });
  } else if (d.agabrir !== undefined) abrirAgenda(d.agabrir);
  else if (d.agmail) {
    const lista = $('g-mails').value.split(/[,;\s]+/).filter(Boolean);
    if (!lista.includes(d.agmail)) $('g-mails').value = [...lista, d.agmail].join(', ');
  }
});

document.addEventListener('change', (e) => {
  const t = e.target;
  if (t.dataset.agf) { AG[t.dataset.agf] = t.value; pintarAgenda(); }
  else if (t.dataset.agclase) { AG.ocultas[t.checked ? 'delete' : 'add'](t.dataset.agclase); pintarAgenda(); }
  else if (t.id === 'g-espacio') sugerirContactos();
});

document.addEventListener('submit', (e) => { if (e.target.id === 'form-agenda') guardarAgenda(e); });
