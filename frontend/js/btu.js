session.requireRol(['admin', 'btu']);
session.pintarNavbar('BTU');

const MES_CORTO = { 2: 'F', 3: 'M', 4: 'A', 5: 'M', 6: 'J', 7: 'J', 8: 'A', 9: 'S', 10: 'O', 11: 'N', 12: 'D' };
const ESTADO_TXT = { activa: 'Activa', baja: 'Baja', egresada: 'Egresada' };
const CERT_TXT = { pendiente: 'Pendiente', presentado: 'Presentado', aprobado: 'Aprobado', rechazado: 'Rechazado' };
const CAMPO_TXT = {
  dni: 'DNI', sexo: 'sexo', fecha_nacimiento: 'fecha de nacimiento', institucion: 'institución',
  nivel: 'nivel', ambito: 'ámbito', carrera: 'carrera', anio_cursada: 'año que cursa',
};

const PEND_TXT = {
  continua: 'definir si continúa', motivo: 'motivo por el que no continúa',
  vinculo: 'vínculo con EE o componente', diciembre: 'pago de diciembre',
};

const st = {
  cat: null, anio: null, emausId: null, tab: 'resumen',
  resumen: null, becas: null, becaEdit: null, reemplazaA: null,
};

const $ = (id) => document.getElementById(id);
const esc = (v) => String(v ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pesos = (n) => (n == null ? '—' : '$' + Math.round(n).toLocaleString('es-AR'));
const mesNombre = (m) => (m ? st.cat.meses[m] : '—');
const modal = (id) => bootstrap.Modal.getOrCreateInstance($(id));

function msg(texto, tipo = 'success') {
  const el = $('msg-global');
  el.className = `small ms-2 text-${tipo}`;
  el.textContent = texto;
  clearTimeout(msg._t);
  msg._t = setTimeout(() => { el.textContent = ''; }, 6000);
}

function opciones(sel, items, valor, vacio) {
  sel.innerHTML = (vacio !== undefined ? `<option value="">${esc(vacio)}</option>` : '') +
    items.map(([v, t]) => `<option value="${esc(v)}" ${String(v) === String(valor) ? 'selected' : ''}>${esc(t)}</option>`).join('');
}

// ---------------------------------------------------------------- init

async function init() {
  st.cat = await api.get('/btu/catalogos');
  const guard = JSON.parse(sessionStorage.getItem('btu_sel') || '{}');
  // En enero se sigue trabajando sobre el cierre del año anterior
  const hoy = new Date();
  const anioHoy = hoy.getMonth() === 0 ? hoy.getFullYear() - 1 : hoy.getFullYear();
  st.anio = guard.anio || (st.cat.anios.includes(anioHoy) ? anioHoy : st.cat.anios[st.cat.anios.length - 1]);
  st.emausId = guard.emausId || (st.cat.emaus[0] && st.cat.emaus[0].id);

  opciones($('sel-anio'), st.cat.anios.map((a) => [a, a]), st.anio);
  opciones($('sel-emaus'), st.cat.emaus.map((e) => [e.id, e.nombre]), st.emausId);
  const regiones = [...new Set(st.cat.emaus.map((e) => e.region).filter(Boolean))].sort();
  opciones($('res-region'), regiones.map((r) => [r, r]), '', 'Todas las regiones');
  opciones($('mb-mes-inicio'), Object.entries(st.cat.meses), 2);
  opciones($('bj-motivo'), st.cat.motivos_baja.map((m) => [m, m]), '', 'Elegí un motivo');
  opciones($('mb-comp'), st.cat.componentes_plan.map((c) => [c, c]), '', 'Sin completar');
  $('dl-inst').innerHTML = st.cat.instituciones.map((i) => `<option value="${esc(i)}">`).join('');
  $('dl-carr').innerHTML = st.cat.carreras.map((c) => `<option value="${esc(c)}">`).join('');
  $('bec-meses-h').innerHTML = 'Pagos<br>' + Object.values(MES_CORTO).map((m) => `<span class="mes-h">${m}</span>`).join('');

  $('sel-anio').onchange = () => { st.anio = +$('sel-anio').value; guardarSel(); cargarTab(); };
  $('sel-emaus').onchange = () => { st.emausId = +$('sel-emaus').value; guardarSel(); cargarTab(); };
  document.querySelectorAll('[data-tab]').forEach((a) => a.onclick = (e) => { e.preventDefault(); irTab(a.dataset.tab); });
  $('res-filtro').oninput = pintarResumen;
  $('res-region').onchange = pintarResumen;
  $('res-vista').onchange = pintarResumen;
  $('mb-continua').onchange = mostrarMotivo;
  $('bec-filtro').oninput = pintarBecas;
  $('bec-estado').onchange = pintarBecas;
  $('btn-alta').onclick = () => abrirAlta();
  $('btn-cupo').onclick = abrirCupo;
  $('mb-buscar').onclick = buscarDni;
  $('form-beca').onsubmit = guardarBeca;
  $('form-baja').onsubmit = confirmarBaja;
  $('form-cupo').onsubmit = guardarCupo;
  $('ren-mes').onchange = pintarRendicion;
  $('ren-todos').onchange = () => document.querySelectorAll('.ren-chk').forEach((c) => { c.checked = $('ren-todos').checked; });
  $('btn-ren-guardar').onclick = guardarRendicion;
  $('pl-archivo').onchange = subirPlanillas;
  $('pl-lista').onclick = accionPlanilla;
  $('form-beca').querySelector('[name=dni]').addEventListener('change', buscarDni);

  irTab(guard.tab || 'resumen');
}

function guardarSel() {
  sessionStorage.setItem('btu_sel', JSON.stringify({ anio: st.anio, emausId: st.emausId, tab: st.tab }));
}

function irTab(tab) {
  st.tab = tab;
  guardarSel();
  document.querySelectorAll('[data-tab]').forEach((a) => a.classList.toggle('active', a.dataset.tab === tab));
  ['resumen', 'becados', 'rendiciones', 'cierre'].forEach((t) => $('tab-' + t).classList.toggle('d-none', t !== tab));
  $('sel-emaus').classList.toggle('d-none', tab === 'resumen');
  cargarTab();
}

async function cargarTab() {
  try {
    if (st.tab === 'resumen') await cargarResumen();
    else if (st.tab === 'becados') await cargarBecas();
    else if (st.tab === 'rendiciones') { await cargarBecas(); prepararRendicion(); }
    else if (st.tab === 'cierre') await cargarCierre();
  } catch (e) { msg(e.message, 'danger'); }
}

// ---------------------------------------------------------------- resumen

async function cargarResumen() {
  $('res-tbody').innerHTML = '<tr><td colspan="9" class="text-muted">Cargando…</td></tr>';
  st.resumen = await api.get(`/btu/resumen?anio=${st.anio}`);
  pintarResumen();
}

const TH = (cols) => '<tr>' + cols.map(([t, num]) => `<th${num ? ' class="text-end"' : ''}>${t}</th>`).join('') + '</tr>';

function pintarResumen() {
  if (!st.resumen) return;
  const t = st.resumen.totales;
  const cierre = $('res-vista').value === 'cierre';
  const met = cierre
    ? [['Listas para cerrar', `${t.listas_cierre} de ${t.activas}`], ['Sin definir si continúa', t.sin_continua],
      ['Sin vínculo con EE o componente', t.sin_vinculo], ['Sin pago de diciembre', t.sin_diciembre]]
    : [['Cupo total', t.cupo], ['Becas activas', t.activas],
      ['Certificados faltantes', t.certificados_faltantes], ['Becas con datos a completar', t.datos_incompletos]];
  $('res-metricas').innerHTML = met.map(([l, v]) =>
    `<div class="col-6 col-md-3"><div class="metric"><div class="lbl">${l}</div><div class="val">${v ?? 0}</div></div></div>`).join('');
  $('res-thead').innerHTML = cierre
    ? TH([['Emaús'], ['Región'], ['Activas', 1], ['Listas para cerrar', 1], ['Sin definir si continúa', 1], ['No continúa sin motivo', 1], ['Sin vínculo', 1], ['Sin pago de diciembre', 1]])
    : TH([['Emaús'], ['Región'], ['Cupo', 1], ['Activas', 1], ['Diferencia', 1], ['Bajas / egresos', 1], ['Certificados faltantes', 1], ['Datos a completar', 1], ['Rendido hasta']]);
  const f = $('res-filtro').value.trim().toLowerCase();
  const reg = $('res-region').value;
  const filas = st.resumen.filas.filter((r) => (!f || r.emaus.toLowerCase().includes(f)) && (!reg || r.region === reg));
  if (!filas.length) {
    $('res-tbody').innerHTML = `<tr><td colspan="9" class="text-muted py-3">No hay becas cargadas para ${st.anio}. Para empezar el año, usá la pestaña Cierre de año desde ${st.anio - 1}.</td></tr>`;
    return;
  }
  $('res-tbody').innerHTML = filas.map((r) => {
    const dif = r.diferencia == null ? '<span class="text-muted">sin cupo</span>'
      : r.diferencia === 0 ? '0'
      : r.diferencia > 0 ? `${r.diferencia} libres <i class="bi bi-arrow-down-circle ic-warn" title="Hay cupos sin usar"></i>`
      : `${-r.diferencia} de más <i class="bi bi-exclamation-triangle text-danger" title="Más becas activas que cupo"></i>`;
    const warn = (n) => (n ? `${n} <i class="bi bi-exclamation-triangle ic-warn"></i>` : '0');
    if (cierre) {
      return `<tr class="clic" data-emaus="${r.emaus_id}">
        <td>${esc(r.emaus)}</td><td class="text-muted">${esc(r.region || '')}</td><td class="text-end">${r.activas}</td>
        <td class="text-end">${r.listas_cierre}${r.activas && r.listas_cierre === r.activas ? ' <i class="bi bi-check-circle mes-ok" title="Completo"></i>' : ''}</td>
        <td class="text-end">${warn(r.sin_continua)}</td><td class="text-end">${warn(r.sin_motivo)}</td>
        <td class="text-end">${warn(r.sin_vinculo)}</td><td class="text-end">${warn(r.sin_diciembre)}</td></tr>`;
    }
    return `<tr class="clic" data-emaus="${r.emaus_id}">
      <td>${esc(r.emaus)}</td><td class="text-muted">${esc(r.region || '')}</td>
      <td class="text-end">${r.cupo ?? '—'}</td><td class="text-end">${r.activas}</td><td class="text-end">${dif}</td>
      <td class="text-end">${r.bajas + r.egresadas}</td><td class="text-end">${warn(r.certificados_faltantes)}</td>
      <td class="text-end">${warn(r.datos_incompletos)}</td><td>${mesNombre(r.rendido_hasta)}</td></tr>`;
  }).join('');
  document.querySelectorAll('#res-tbody tr[data-emaus]').forEach((tr) => tr.onclick = () => {
    st.emausId = +tr.dataset.emaus;
    $('sel-emaus').value = st.emausId;
    irTab('becados');
  });
}

// ---------------------------------------------------------------- becados

async function cargarBecas() {
  if (!st.emausId) return;
  $('bec-tbody').innerHTML = '<tr><td colspan="8" class="text-muted">Cargando…</td></tr>';
  st.becas = await api.get(`/btu/becas?emaus_id=${st.emausId}&anio=${st.anio}`);
  const b = st.becas;
  const cupo = b.cupo == null ? 'sin cupo cargado' : `cupo ${b.cupo}`;
  const dif = b.cupo != null && b.activas !== b.cupo
    ? (b.activas < b.cupo ? ` · <span class="ic-warn">${b.cupo - b.activas} cupos libres</span>` : ` · <span class="text-danger">${b.activas - b.cupo} por encima del cupo</span>`) : '';
  $('bec-info').innerHTML = `<b>${esc(b.emaus)} ${b.anio}</b> · ${b.activas} becas activas · ${cupo}${dif} · monto mensual ${pesos(b.monto_mensual)}`;
  pintarBecas();
}

function celdaMes(beca, m) {
  const fuera = m < beca.mes_inicio || (beca.mes_fin && m > beca.mes_fin);
  const p = beca.pagos[m];
  if (p && p.pagado) return `<span class="mes mes-ok" title="${st.cat.meses[m]}: pagado ${pesos(p.monto)}"><i class="bi bi-check-lg"></i></span>`;
  if (p && !p.pagado) return `<span class="mes mes-no" title="${st.cat.meses[m]}: no cobró${p.observacion ? ' — ' + esc(p.observacion) : ''}"><i class="bi bi-x-lg"></i></span>`;
  if (fuera) return '<span class="mes mes-na">–</span>';
  return `<span class="mes mes-pend" title="${st.cat.meses[m]}: sin rendir">·</span>`;
}

function filtrarBecas() {
  const f = $('bec-filtro').value.trim().toLowerCase();
  const e = $('bec-estado').value;
  return st.becas.becas.filter((b) => {
    if (f && !(b.apellido_nombres.toLowerCase().includes(f) || (b.dni || '').includes(f))) return false;
    if (e === 'activa') return b.estado === 'activa';
    if (e === 'baja') return b.estado !== 'activa';
    if (e === 'incompletas') return b.estado === 'activa' && (b.faltantes.length || b.revisar);
    if (e === 'sin-cert') return ['pendiente', 'rechazado'].includes(b.certificado_estado);
    if (e === 'con-obs') return !!b.observaciones;
    if (e.startsWith('p-')) return b.pendientes_cierre.includes(e.slice(2));
    return true;
  });
}

const iconoObs = (b) => (b.observaciones ? ` <i class="bi bi-chat-left-text text-muted" title="${esc(b.observaciones)}"></i>` : '');

function pintarBecas() {
  if (!st.becas) return;
  const lista = filtrarBecas();
  if (!st.becas.becas.length) {
    $('bec-tbody').innerHTML = `<tr><td colspan="8" class="text-muted py-3">No hay becados cargados en ${esc(st.becas.emaus)} para ${st.anio}.</td></tr>`;
    return;
  }
  $('bec-tbody').innerHTML = lista.map((b) => {
    const warn = (b.estado === 'activa' && (b.faltantes.length || b.revisar))
      ? ` <i class="bi bi-exclamation-triangle ic-warn" title="${b.revisar ? 'Datos a revisar. ' : ''}${b.faltantes.length ? 'Falta: ' + b.faltantes.map((x) => CAMPO_TXT[x]).join(', ') : ''}"></i>` : '';
    const cert = b.certificado_url && b.certificado_url.startsWith('http')
      ? `<a href="${esc(b.certificado_url)}" target="_blank" rel="noopener" onclick="event.stopPropagation()" title="${CERT_TXT[b.certificado_estado]}"><i class="bi bi-file-earmark-check${b.certificado_estado === 'rechazado' ? ' text-danger' : ''}"></i></a>`
      : ['presentado', 'aprobado'].includes(b.certificado_estado) ? `<i class="bi bi-file-earmark-check" title="${CERT_TXT[b.certificado_estado]}${b.certificado_url ? ': ' + esc(b.certificado_url) : ''}"></i>`
      : `<span class="badge text-bg-light border" title="${CERT_TXT[b.certificado_estado]}">Falta</span>`;
    const meses = Object.keys(MES_CORTO).map((m) => celdaMes(b, +m)).join('');
    return `<tr class="clic" data-id="${b.id}">
      <td class="text-muted">${b.nro ?? ''}</td><td>${esc(b.apellido_nombres)}${warn}${iconoObs(b)}</td>
      <td class="text-muted">${esc(b.dni || '')}</td><td class="text-truncate" style="max-width:220px" title="${esc(b.carrera || '')}">${esc(b.carrera || '')}</td>
      <td>${b.anio_cursada ? b.anio_cursada + 'º' : ''}</td>
      <td><span class="badge bd-estado est-${b.estado}" title="${esc(b.motivo_baja || '')}">${ESTADO_TXT[b.estado]}${b.mes_fin && b.estado !== 'activa' ? ' (' + MES_CORTO[b.mes_fin] + ')' : ''}</span></td>
      <td>${cert}</td><td style="white-space:nowrap">${meses}</td></tr>`;
  }).join('') || '<tr><td colspan="8" class="text-muted">Ningún becado coincide con el filtro.</td></tr>';
  document.querySelectorAll('#bec-tbody tr[data-id]').forEach((tr) => tr.onclick = () => abrirFicha(+tr.dataset.id));
}

// ---------------------------------------------------------------- ficha

async function abrirFicha(id) {
  const b = await api.get(`/btu/becas/${id}`);
  $('fi-nombre').textContent = b.apellido_nombres;
  $('fi-sub').innerHTML = `${esc(b.emaus)} ${b.anio} · <span class="badge bd-estado est-${b.estado}">${ESTADO_TXT[b.estado]}</span>`;
  const sn = (v) => (v === true ? 'Sí' : v === false ? 'No' : '—');
  const dd = (v) => esc(v ?? '—') || '—';
  const falta = b.faltantes.length ? `<div class="alert alert-warning py-1 px-2 small mb-2"><i class="bi bi-exclamation-triangle"></i> Falta completar: ${b.faltantes.map((x) => CAMPO_TXT[x]).join(', ')}</div>` : '';
  const rev = b.revisar ? '<div class="alert alert-warning py-1 px-2 small mb-2"><i class="bi bi-exclamation-triangle"></i> Datos a revisar (PROGRESAR, año que cursa y EE).</div>' : '';
  const pend = b.pendientes_cierre.length ? `<div class="small text-muted mb-2"><i class="bi bi-calendar-check"></i> Para el cierre falta: ${b.pendientes_cierre.map((x) => PEND_TXT[x]).join(', ')}</div>` : '';
  const acciones = [
    `<button class="btn btn-outline-primary btn-sm" id="fi-editar"><i class="bi bi-pencil"></i> Editar</button>`,
    b.estado === 'activa'
      ? `<button class="btn btn-outline-danger btn-sm" id="fi-baja"><i class="bi bi-person-dash"></i> Dar de baja</button>`
      : `<button class="btn btn-outline-secondary btn-sm" id="fi-reactivar"><i class="bi bi-arrow-counterclockwise"></i> Deshacer baja</button>`,
    `<button class="btn btn-link btn-sm text-danger ms-auto" id="fi-eliminar" title="Solo para corregir una carga por error">Eliminar</button>`,
  ].join('');
  const accLabel = { alta: 'Alta', edicion: 'Edición', baja: 'Baja', reactivacion: 'Baja deshecha', apertura_anio: 'Apertura de año', cierre_anio: 'Cierre de año' };
  $('fi-body').innerHTML = `${falta}${rev}${pend}<div class="d-flex gap-2 mb-3">${acciones}</div>
    <dl class="row mb-2">
      <dt class="col-4">DNI</dt><dd class="col-8">${dd(b.dni)}</dd>
      <dt class="col-4">Sexo / edad</dt><dd class="col-8">${dd(b.sexo)} · ${b.edad != null ? b.edad + ' años' : '—'}${b.fecha_nacimiento ? ' (' + b.fecha_nacimiento.split('-').reverse().join('/') + ')' : ''}</dd>
      <dt class="col-4">Institución</dt><dd class="col-8">${dd(b.institucion)}</dd>
      <dt class="col-4">Nivel / ámbito</dt><dd class="col-8">${dd(b.nivel)} · ${b.ambito === 'Publico' ? 'Público' : dd(b.ambito)}</dd>
      <dt class="col-4">Carrera</dt><dd class="col-8">${dd(b.carrera)}${b.rama ? ' <span class="text-muted">(' + esc(b.rama) + ')</span>' : ''}</dd>
      <dt class="col-4">Cursada</dt><dd class="col-8">${b.anio_cursada ? b.anio_cursada + 'º año' : '—'} de ${b.duracion_carrera || '—'} · empezó en ${b.anio_inicio_carrera || '—'}</dd>
      <dt class="col-4">Beca</dt><dd class="col-8">cobra desde ${b.anio_inicio_beca || '—'} · este año desde ${mesNombre(b.mes_inicio).toLowerCase()}${b.mes_fin ? ' hasta ' + mesNombre(b.mes_fin).toLowerCase() : ''}</dd>
      ${b.motivo_baja ? `<dt class="col-4">${b.estado === 'activa' ? 'Motivo (no continúa)' : 'Motivo de baja'}</dt><dd class="col-8">${esc(b.motivo_baja)}</dd>` : ''}
      <dt class="col-4">PROGRESAR</dt><dd class="col-8">${sn(b.percibe_progresar)}</dd>
      <dt class="col-4">EE / componente</dt><dd class="col-8">${dd(b.espacio_educativo)} · ${dd(b.componente_plan)}</dd>
      <dt class="col-4">Sigue el año próximo</dt><dd class="col-8">${sn(b.continua_anio_siguiente)}</dd>
      <dt class="col-4">Certificado</dt><dd class="col-8">${CERT_TXT[b.certificado_estado]}${b.certificado_url ? (b.certificado_url.startsWith('http') ? ` · <a href="${esc(b.certificado_url)}" target="_blank" rel="noopener">abrir en Drive</a>` : ' · ' + esc(b.certificado_url)) : ''}</dd>
      ${b.observaciones ? `<dt class="col-4">Observaciones</dt><dd class="col-8" style="white-space:pre-line">${esc(b.observaciones)}</dd>` : ''}
    </dl>
    <h6 class="small fw-semibold mt-3">Pagos ${b.anio}</h6>
    <div class="mb-3">${Object.keys(MES_CORTO).map((m) => `<span class="d-inline-block text-center me-1"><span class="d-block small text-muted">${MES_CORTO[m]}</span>${celdaMes(b, +m)}</span>`).join('')}</div>
    <h6 class="small fw-semibold">Historia de la beca</h6>
    <table class="table table-sm small mb-3"><tbody>${b.historia.map((h) => `<tr${h.beca_id === b.id ? ' class="table-active"' : ''}><td>${h.anio}</td><td>${esc(h.emaus)}</td><td>${esc(h.carrera || '')}</td><td>${h.anio_cursada ? h.anio_cursada + 'º' : ''}</td><td><span class="badge bd-estado est-${h.estado}">${ESTADO_TXT[h.estado]}</span></td></tr>`).join('')}</tbody></table>
    <h6 class="small fw-semibold">Cambios</h6>
    ${b.historial.length ? `<ul class="list-unstyled small text-muted">${b.historial.map((h) => `<li>${h.fecha ? new Date(h.fecha + 'Z').toLocaleString('es-AR', { dateStyle: 'short', timeStyle: 'short' }) : ''} · ${esc(h.usuario || '')} · ${accLabel[h.accion] || esc(h.accion)}</li>`).join('')}</ul>` : '<p class="small text-muted">Sin cambios registrados en la plataforma.</p>'}`;

  $('fi-editar').onclick = () => { bootstrap.Offcanvas.getInstance($('ficha')).hide(); abrirEdicion(b); };
  if ($('fi-baja')) $('fi-baja').onclick = () => { bootstrap.Offcanvas.getInstance($('ficha')).hide(); abrirBaja(b); };
  if ($('fi-reactivar')) $('fi-reactivar').onclick = async () => {
    if (!confirm(`¿Deshacer la baja de ${b.apellido_nombres}? La beca vuelve a quedar activa.`)) return;
    try { await api.post(`/btu/becas/${b.id}/reactivar`); msg('Baja deshecha'); abrirFicha(b.id); cargarTab(); } catch (e) { msg(e.message, 'danger'); }
  };
  $('fi-eliminar').onclick = async () => {
    if (!confirm(`¿Eliminar la beca ${b.anio} de ${b.apellido_nombres}?\n\nUsalo solo si se cargó por error. Para registrar que dejó la beca usá "Dar de baja".`)) return;
    try {
      await api.delete(`/btu/becas/${b.id}`);
      bootstrap.Offcanvas.getInstance($('ficha')).hide();
      msg('Beca eliminada'); cargarTab();
    } catch (e) { msg(e.message, 'danger'); }
  };
  bootstrap.Offcanvas.getOrCreateInstance($('ficha')).show();
}

// ---------------------------------------------------------------- alta / edición

async function cargarEE(valor) {
  const lista = await api.get(`/btu/espacios-educativos?emaus_id=${st.emausId}`);
  lista.unshift(st.cat.sin_ee);
  if (valor && !lista.includes(valor)) lista.push(valor);
  opciones($('mb-ee'), lista.map((e) => [e, e]), valor || '', 'Sin completar');
}

// El motivo se pide solo si la beca está activa y no continúa el año próximo
function mostrarMotivo() {
  const activa = !st.becaEdit || st.becaEdit.estado === 'activa';
  $('mb-motivo-wrap').classList.toggle('d-none', !(st.becaEdit && activa && $('mb-continua').value === 'false'));
}

function cargarMotivos(valor) {
  const l = [...st.cat.motivos_baja];
  if (valor && !l.includes(valor)) l.push(valor);
  opciones($('mb-motivo'), l.map((m) => [m, m]), valor || '', 'Sin completar');
}

function llenarForm(datos) {
  const f = $('form-beca');
  [...f.elements].forEach((el) => {
    if (!el.name) return;
    const v = datos[el.name];
    if (el.type === 'checkbox') el.checked = !!v;
    else el.value = v === true ? 'true' : v === false ? 'false' : (v ?? '');
  });
}

async function abrirAlta(pre = {}) {
  st.becaEdit = null;
  st.reemplazaA = pre.reemplaza_a_beca_id || null;
  $('mb-titulo').textContent = `Alta de becado — ${st.becas ? st.becas.emaus : ''} ${st.anio}`;
  llenarForm({ mes_inicio: pre.mes_inicio || 2, anio_inicio_beca: st.anio, certificado_estado: 'pendiente', revisar: false });
  $('mb-revisar-wrap').classList.add('d-none');
  $('mb-error').textContent = '';
  const libres = st.becas && st.becas.cupo != null ? st.becas.cupo - st.becas.activas : null;
  const aviso = pre.aviso || (libres != null && libres <= 0 && !st.reemplazaA
    ? `El cupo de ${st.becas.emaus} está completo (${st.becas.cupo}). Si es un reemplazo, primero dá de baja a quien deja la beca.` : '');
  $('mb-aviso').classList.toggle('d-none', !aviso);
  $('mb-aviso').textContent = aviso;
  await cargarEE('');
  cargarMotivos('');
  mostrarMotivo();
  $('mb-cert-ayuda').textContent = '';
  modal('modal-beca').show();
  setTimeout(() => $('form-beca').querySelector('[name=dni]').focus(), 300);
}

async function abrirEdicion(b) {
  st.becaEdit = b;
  st.reemplazaA = null;
  $('mb-titulo').textContent = `Editar — ${b.apellido_nombres} (${b.anio})`;
  $('mb-revisar-wrap').classList.remove('d-none');
  $('mb-aviso').classList.add('d-none');
  $('mb-error').textContent = '';
  await cargarEE(b.espacio_educativo);
  cargarMotivos(b.motivo_baja);
  llenarForm(b);
  mostrarMotivo();
  $('mb-cert-ayuda').textContent = b.certificado_url && !b.certificado_url.startsWith('http')
    ? 'Hoy está solo el nombre del archivo. Para poder abrirlo, reemplazalo por el link de Drive.' : '';
  modal('modal-beca').show();
}

async function buscarDni() {
  if (st.becaEdit) return;
  const f = $('form-beca');
  const dni = f.dni.value.replace(/\D/g, '');
  if (dni.length < 6) return;
  try {
    const p = await api.get(`/btu/personas/buscar?dni=${dni}`);
    const av = $('mb-aviso');
    if (!p) { av.classList.add('d-none'); return; }
    const enEsteAnio = p.becas.find((x) => x.anio === st.anio);
    if (enEsteAnio) {
      const em = st.cat.emaus.find((e) => e.id === enEsteAnio.emaus_id);
      av.className = 'alert alert-danger py-2 small'; av.textContent = `${p.apellido_nombres} ya tiene una beca ${st.anio} en ${em ? em.nombre : 'otro Emaús'}.`;
      return;
    }
    const u = p.ultima_beca || {};
    llenarForm({
      ...Object.fromEntries([...f.elements].filter((e) => e.name).map((e) => [e.name, e.type === 'checkbox' ? e.checked : e.value])),
      dni: p.dni, apellido_nombres: p.apellido_nombres, sexo: p.sexo, fecha_nacimiento: p.fecha_nacimiento,
      institucion: u.institucion, nivel: u.nivel, ambito: u.ambito, carrera: u.carrera, duracion_carrera: u.duracion_carrera,
      anio_inicio_carrera: u.anio_inicio_carrera, anio_inicio_beca: u.anio_inicio_beca,
      anio_cursada: u.anio_cursada ? u.anio_cursada + (st.anio - u.anio) : '', percibe_progresar: u.percibe_progresar,
      componente_plan: u.componente_plan,
    });
    av.className = 'alert alert-info py-2 small';
    av.textContent = `Ya fue becado/a (${p.becas.map((x) => x.anio).join(', ')}). Se completaron sus datos: revisalos antes de guardar.`;
  } catch (e) { /* búsqueda opcional */ }
}

function leerForm() {
  const f = $('form-beca');
  const d = {};
  [...f.elements].forEach((el) => {
    if (!el.name) return;
    if (el.type === 'checkbox') { d[el.name] = el.checked; return; }
    let v = el.value.trim();
    if (v === '') v = null;
    else if (v === 'true') v = true;
    else if (v === 'false') v = false;
    else if (el.type === 'number' || el.name === 'mes_inicio') v = Number(v);
    d[el.name] = v;
  });
  return d;
}

async function guardarBeca(e) {
  e.preventDefault();
  const d = leerForm();
  const err = $('mb-error');
  if (!d.apellido_nombres) { err.textContent = 'Ingresá apellido y nombres.'; return; }
  // Solo se valida lo que cambió: un dato viejo de la planilla no tiene que impedir guardar otra cosa
  const o = st.becaEdit || {};
  const cambioCursada = d.anio_cursada !== (o.anio_cursada ?? null) || d.duracion_carrera !== (o.duracion_carrera ?? null);
  if (cambioCursada && d.anio_cursada && d.duracion_carrera && d.anio_cursada > d.duracion_carrera) {
    err.textContent = 'El año que cursa no puede ser mayor que la duración de la carrera.'; return;
  }
  if (d.certificado_url && d.certificado_url !== (o.certificado_url || '').trim() && !/^https?:\/\//.test(d.certificado_url)) { err.textContent = 'El certificado tiene que ser un link (https://…).'; return; }
  err.textContent = '';
  $('mb-guardar').disabled = true;
  try {
    let r;
    if (st.becaEdit) {
      r = await api.put(`/btu/becas/${st.becaEdit.id}`, d);
      msg(`Cambios guardados: ${r.apellido_nombres}`);
    } else {
      delete d.revisar;
      delete d.motivo_baja;
      r = await api.post('/btu/becas', { ...d, emaus_id: st.emausId, anio: st.anio, reemplaza_a_beca_id: st.reemplazaA });
      msg(r.aviso ? `Alta registrada. ${r.aviso}` : `Alta registrada: ${r.apellido_nombres}`, r.aviso ? 'warning' : 'success');
    }
    modal('modal-beca').hide();
    cargarTab();
  } catch (ex) { err.textContent = ex.message; }
  finally { $('mb-guardar').disabled = false; }
}

// ---------------------------------------------------------------- baja

function abrirBaja(b) {
  st.becaEdit = b;
  $('bj-nombre').textContent = b.apellido_nombres;
  const pagados = Object.entries(b.pagos).filter(([, p]) => p.pagado).map(([m]) => +m);
  const ultimo = pagados.length ? Math.max(...pagados) : b.mes_inicio;
  const meses = Object.entries(st.cat.meses).filter(([m]) => +m >= b.mes_inicio);
  opciones($('bj-mes'), meses, ultimo);
  $('bj-motivo').value = b.motivo_baja && st.cat.motivos_baja.includes(b.motivo_baja) ? b.motivo_baja : '';
  $('bj-obs').value = '';
  $('bj-error').textContent = '';
  const actRemp = () => {
    const m = +$('bj-mes').value;
    $('bj-reemplazo-lbl').textContent = m < 12 ? `Cargar un reemplazo que cobre desde ${st.cat.meses[m + 1].toLowerCase()} (para no perder el cupo)` : 'Cargar un reemplazo';
    $('bj-reemplazo').disabled = m >= 12;
    if (m >= 12) $('bj-reemplazo').checked = false;
  };
  $('bj-mes').onchange = actRemp;
  actRemp();
  modal('modal-baja').show();
}

async function confirmarBaja(e) {
  e.preventDefault();
  const b = st.becaEdit;
  const motivo = $('bj-motivo').value;
  if (!motivo) { $('bj-error').textContent = 'Elegí un motivo.'; return; }
  try {
    const r = await api.post(`/btu/becas/${b.id}/baja`, {
      motivo_baja: motivo, mes_fin: +$('bj-mes').value, observaciones: $('bj-obs').value.trim() || null,
    });
    modal('modal-baja').hide();
    msg(`Baja registrada: ${b.apellido_nombres}`);
    await cargarBecas();
    if ($('bj-reemplazo').checked && r.mes_reemplazo) {
      abrirAlta({ mes_inicio: r.mes_reemplazo, reemplaza_a_beca_id: b.id,
        aviso: `Reemplazo de ${b.apellido_nombres}: cobra desde ${st.cat.meses[r.mes_reemplazo].toLowerCase()}.` });
    }
  } catch (ex) { $('bj-error').textContent = ex.message; }
}

// ---------------------------------------------------------------- cupo

function abrirCupo() {
  const b = st.becas;
  $('cu-titulo').textContent = `${b.emaus} ${b.anio}`;
  $('cu-cupo').value = b.cupo ?? b.activas;
  $('cu-monto').value = b.monto_mensual ?? '';
  $('cu-error').textContent = '';
  modal('modal-cupo').show();
}

async function guardarCupo(e) {
  e.preventDefault();
  const cupo = $('cu-cupo').value;
  if (cupo === '' || +cupo < 0) { $('cu-error').textContent = 'Ingresá el cupo.'; return; }
  try {
    await api.put('/btu/cupos', { emaus_id: st.emausId, anio: st.anio, cupo: +cupo,
      monto_mensual: $('cu-monto').value === '' ? null : +$('cu-monto').value });
    modal('modal-cupo').hide();
    msg('Cupo guardado');
    cargarBecas();
  } catch (ex) { $('cu-error').textContent = ex.message; }
}

// ---------------------------------------------------------------- rendiciones

function prepararRendicion() {
  const b = st.becas;
  const rendidos = b.becas.flatMap((x) => Object.keys(x.pagos).map(Number));
  const ult = rendidos.length ? Math.max(...rendidos) : 1;
  const sugerido = Math.min(Math.max(ult + 1, 2), 12);
  const actual = +$('ren-mes').value;
  opciones($('ren-mes'), Object.entries(st.cat.meses).map(([m, n]) => [m, `${n} ${st.anio}`]), actual && prepararRendicion._emaus === st.emausId ? actual : sugerido);
  prepararRendicion._emaus = st.emausId;
  pintarRendicion();
}

function pintarRendicion() {
  const m = +$('ren-mes').value;
  const b = st.becas;
  cargarPlanillas();
  const lista = b.becas.filter((x) => x.mes_inicio <= m && (!x.mes_fin || x.mes_fin >= m) && (x.estado === 'activa' || x.mes_fin));
  if (!lista.length) {
    $('ren-tbody').innerHTML = `<tr><td colspan="4" class="text-muted py-3">No hay becas vigentes en ${st.cat.meses[m].toLowerCase()} para ${esc(b.emaus)}.</td></tr>`;
    $('ren-total').textContent = '';
    return;
  }
  const yaRendido = lista.some((x) => x.pagos[m]);
  $('ren-tbody').innerHTML = lista.map((x) => {
    const p = x.pagos[m];
    const chk = p ? p.pagado : true;
    const monto = p && p.monto != null ? p.monto : (b.monto_mensual ?? '');
    return `<tr><td><input type="checkbox" class="form-check-input ren-chk" data-id="${x.id}" ${chk ? 'checked' : ''} aria-label="Pagó"></td>
      <td>${esc(x.apellido_nombres)} <span class="text-muted small">${esc(x.dni || '')}</span></td>
      <td><input type="number" min="0" step="1000" class="form-control form-control-sm ren-monto" data-id="${x.id}" value="${monto}"></td>
      <td><input class="form-control form-control-sm ren-obs" data-id="${x.id}" value="${esc(p && p.observacion ? p.observacion : '')}" placeholder="Sin firma, ausente…"></td></tr>`;
  }).join('');
  const total = () => {
    const chks = [...document.querySelectorAll('.ren-chk')];
    const sel = chks.filter((c) => c.checked);
    const suma = sel.reduce((s, c) => s + (+document.querySelector(`.ren-monto[data-id="${c.dataset.id}"]`).value || 0), 0);
    $('ren-total').textContent = `${sel.length} de ${chks.length} marcados · total ${pesos(suma)}${yaRendido ? ' · este mes ya tenía rendición: al guardar se actualiza' : ''}`;
    $('ren-todos').checked = sel.length === chks.length;
  };
  document.querySelectorAll('.ren-chk, .ren-monto').forEach((el) => el.addEventListener('input', total));
  total();
}

async function guardarRendicion() {
  const m = +$('ren-mes').value;
  const pagos = [...document.querySelectorAll('.ren-chk')].map((c) => {
    const id = +c.dataset.id;
    const monto = document.querySelector(`.ren-monto[data-id="${id}"]`).value;
    return { beca_id: id, pagado: c.checked, monto: monto === '' ? null : +monto,
      observacion: document.querySelector(`.ren-obs[data-id="${id}"]`).value.trim() || null };
  });
  if (!pagos.length) return;
  try {
    await api.post('/btu/rendiciones', { emaus_id: st.emausId, anio: st.anio, mes: m, pagos });
    msg(`Rendición de ${st.cat.meses[m].toLowerCase()} guardada (${pagos.filter((p) => p.pagado).length} pagos)`);
    await cargarBecas();
    pintarRendicion();
  } catch (e) { msg(e.message, 'danger'); }
}

// ---------------------------------------------------------------- planillas firmadas

async function cargarPlanillas() {
  const emaus = st.emausId, anio = st.anio;
  try {
    const lista = await api.get(`/btu/planillas?emaus_id=${emaus}&anio=${anio}`);
    if (emaus !== st.emausId || anio !== st.anio) return;  // ya se eligió otro
    const m = +$('ren-mes').value;
    const del = lista.filter((p) => p.mes === m);
    $('pl-titulo').textContent = `Planilla firmada de ${st.cat.meses[m].toLowerCase()} ${anio}`;
    $('pl-lista').innerHTML = del.map((p) => `<span class="btn-group btn-group-sm me-1 mb-1"><button class="btn btn-outline-secondary" data-ver="${p.id}"><i class="bi bi-paperclip"></i> ${esc(p.nombre)}</button><button class="btn btn-outline-danger" data-borrar="${p.id}" title="Borrar"><i class="bi bi-x"></i></button></span>`).join('')
      || '<span class="small text-muted">Todavía no se subió.</span>';
    const rendidos = [...new Set(st.becas.becas.flatMap((x) => Object.keys(x.pagos).map(Number)))].sort((a, b) => a - b);
    const faltan = rendidos.filter((mes) => !lista.some((p) => p.mes === mes));
    $('pl-faltan').textContent = faltan.length ? `Meses rendidos sin planilla: ${faltan.map((mes) => st.cat.meses[mes].toLowerCase()).join(', ')}.` : '';
  } catch (e) { msg(e.message, 'danger'); }
}

// El archivo va directo a S3 con un permiso temporal que da el backend
async function subirPlanillas() {
  const archivos = [...$('pl-archivo').files];
  const de = { emaus_id: st.emausId, anio: st.anio, mes: +$('ren-mes').value };
  $('pl-archivo').disabled = true;
  try {
    for (const a of archivos) {
      const r = await api.post('/btu/planillas', { ...de, nombre: a.name, tipo: a.type, tamano: a.size });
      const datos = new FormData();
      Object.entries(r.campos).forEach(([k, v]) => datos.append(k, v));
      datos.append('file', a);
      const res = await fetch(r.url, { method: 'POST', body: datos });
      if (!res.ok) throw new Error(`No se pudo subir "${a.name}"`);
      await api.post(`/btu/planillas/${r.id}/listo`);
      msg('Planilla subida');
    }
  } catch (e) { msg(e.message, 'danger'); }
  $('pl-archivo').value = '';
  $('pl-archivo').disabled = false;
  cargarPlanillas();
}

async function accionPlanilla(e) {
  const boton = e.target.closest('button');
  if (!boton) return;
  try {
    if (boton.dataset.ver) {
      const ventana = window.open('', '_blank');  // se abre ya, para que el celular no la bloquee
      const { url } = await api.get(`/btu/planillas/${boton.dataset.ver}`);
      if (ventana) { ventana.opener = null; ventana.location = url; } else window.location = url;
    } else if (boton.dataset.borrar && confirm('¿Borrar la planilla? No se puede deshacer.')) {
      await api.delete(`/btu/planillas/${boton.dataset.borrar}`);
      cargarPlanillas();
    }
  } catch (err) { msg(err.message, 'danger'); }
}

// ---------------------------------------------------------------- cierre de año

async function cargarCierre() {
  const c = $('cie-cont');
  c.innerHTML = '<p class="text-muted">Cargando…</p>';
  const pv = await api.get(`/btu/cierre/preview?anio_origen=${st.anio}&emaus_id=${st.emausId}`);
  const emaus = st.cat.emaus.find((e) => e.id === st.emausId);
  const dest = pv.anio_destino;
  const opMot = (sel) => st.cat.motivos_baja.filter((m) => !m.startsWith('Egreso'))
    .map((m) => `<option ${m === sel ? 'selected' : ''}>${esc(m)}</option>`).join('');
  const incompletas = pv.candidatos.filter((x) => x.pendientes_cierre.length).length;
  const continuaTxt = (x) => (x.continua_anio_siguiente === true ? 'Sí' : x.continua_anio_siguiente === false ? 'No' : '<span class="text-muted">sin definir</span>');
  if (!pv.candidatos.length) {
    c.innerHTML = `<div class="card-sec p-3"><p class="mb-0">${esc(emaus.nombre)} no tiene becas activas en ${st.anio} para pasar a ${dest}.${pv.becas_destino ? ` Ya hay ${pv.becas_destino} becas cargadas en ${dest}.` : ''}</p></div>`;
    return;
  }
  c.innerHTML = `
    <div class="card-sec p-3 mb-2">
      <div class="d-flex flex-wrap gap-3 align-items-end">
        <div><div class="small text-muted">Abrir el año</div><div class="fs-5 fw-semibold">${esc(emaus.nombre)}: ${st.anio} → ${dest}</div></div>
        <div><label class="form-label small mb-0">Cupo ${dest}</label><input type="number" min="0" id="cie-cupo" class="form-control form-control-sm" style="width:90px" value="${pv.cupo_destino ?? pv.cupo_origen ?? ''}"></div>
        <div><label class="form-label small mb-0">Monto mensual ${dest}</label><input type="number" min="0" step="1000" id="cie-monto" class="form-control form-control-sm" style="width:120px" value="${pv.monto_destino ?? pv.monto_origen ?? ''}"></div>
        <div class="ms-auto d-flex gap-3" id="cie-cuentas"></div>
      </div>
      ${pv.becas_destino ? `<div class="small text-muted mt-2"><i class="bi bi-info-circle"></i> Ya hay ${pv.becas_destino} becas en ${dest}. Las personas que ya estén en ${dest} no se duplican.</div>` : ''}
      ${incompletas ? `<div class="small mt-2"><i class="bi bi-exclamation-triangle ic-warn"></i> ${incompletas} de ${pv.candidatos.length} becas tienen datos sin completar para el cierre (ícono junto al nombre). Conviene completarlos antes de abrir ${dest}.</div>` : ''}
    </div>
    <div class="card-sec p-2">
      <table class="table table-sm tabla-btu mb-0">
        <thead><tr><th>Becado</th><th>Carrera</th><th>Año ${st.anio}</th><th>Cobró dic.</th><th>¿Continúa? (informado)</th><th style="width:170px">En ${dest}</th><th style="width:260px">Motivo</th></tr></thead>
        <tbody>${pv.candidatos.map((x) => `<tr data-id="${x.beca_id}">
          <td>${esc(x.apellido_nombres)}${x.pendientes_cierre.length ? ` <i class="bi bi-exclamation-triangle ic-warn" title="Falta: ${x.pendientes_cierre.map((p) => PEND_TXT[p]).join(', ')}"></i>` : ''}${iconoObs(x)}${x.ya_abierta ? ` <span class="badge text-bg-light border">ya en ${dest}</span>` : ''}</td>
          <td class="text-truncate" style="max-width:240px">${esc(x.carrera || '')}</td>
          <td>${x.anio_cursada ? x.anio_cursada + 'º' : '—'} de ${x.duracion_carrera || '—'}${x.ultimo_anio ? ' <i class="bi bi-mortarboard" title="Último año de la carrera"></i>' : ''}</td>
          <td>${x.cobro_diciembre ? 'Sí' : '<span class="text-muted">sin rendir</span>'}</td>
          <td>${continuaTxt(x)}</td>
          <td><select class="form-select form-select-sm cie-acc">
            <option value="continua" ${x.accion_sugerida === 'continua' ? 'selected' : ''}>Continúa (${x.anio_cursada ? x.anio_cursada + 1 + 'º año' : 'año ?'})</option>
            <option value="egresa" ${x.accion_sugerida === 'egresa' ? 'selected' : ''}>Egresa</option>
            <option value="baja" ${x.accion_sugerida === 'baja' ? 'selected' : ''}>Se da de baja</option></select></td>
          <td><select class="form-select form-select-sm cie-mot ${x.accion_sugerida === 'baja' ? '' : 'd-none'}"><option value="">Elegí un motivo</option>${opMot(x.motivo_baja)}</select>
            <span class="small text-muted cie-egr ${x.accion_sugerida === 'egresa' ? '' : 'd-none'}">Egreso / Finalización de cursada</span></td>
        </tr>`).join('')}</tbody>
      </table>
      <p class="small text-muted px-1 pt-2 mb-2">Quienes continúan pasan a ${dest} con un año más de cursada, sin pagos ni certificado, y con PROGRESAR, año que cursa y EE marcados para revisar. Egresos y bajas quedan cerrados en ${st.anio} con diciembre como último mes, salvo que ya tengan otro.</p>
      <div class="d-flex px-1 pb-1"><span id="cie-error" class="text-danger small"></span>
        <button class="btn btn-primary btn-sm ms-auto" id="cie-btn"><i class="bi bi-calendar-plus"></i> Abrir ${dest}</button></div>
    </div>`;
  const cuentas = () => {
    const accs = [...document.querySelectorAll('.cie-acc')].map((s) => s.value);
    const cont = accs.filter((a) => a === 'continua').length;
    const cupo = $('cie-cupo').value === '' ? null : +$('cie-cupo').value;
    const libres = cupo == null ? '—' : cupo - cont;
    $('cie-cuentas').innerHTML = [['Continúan', cont], ['Egresan o se dan de baja', accs.length - cont], [`Cupos libres para nuevos`, libres]]
      .map(([l, v]) => `<div class="metric"><div class="lbl">${l}</div><div class="val">${v}</div></div>`).join('');
  };
  document.querySelectorAll('.cie-acc').forEach((s) => s.onchange = () => {
    s.closest('tr').querySelector('.cie-mot').classList.toggle('d-none', s.value !== 'baja');
    s.closest('tr').querySelector('.cie-egr').classList.toggle('d-none', s.value !== 'egresa');
    cuentas();
  });
  $('cie-cupo').oninput = cuentas;
  cuentas();
  $('cie-btn').onclick = async () => {
    const decisiones = [...document.querySelectorAll('#cie-cont tr[data-id]')].map((tr) => ({
      beca_id: +tr.dataset.id, accion: tr.querySelector('.cie-acc').value,
      motivo_baja: tr.querySelector('.cie-mot').value || null,
    }));
    const sinMotivo = decisiones.find((d) => d.accion === 'baja' && !d.motivo_baja);
    if (sinMotivo) { $('cie-error').textContent = 'Elegí el motivo de cada baja.'; return; }
    const cupo = $('cie-cupo').value === '' ? null : +$('cie-cupo').value;
    if (cupo == null) { $('cie-error').textContent = `Ingresá el cupo ${dest}.`; return; }
    const cont = decisiones.filter((d) => d.accion === 'continua').length;
    if (!confirm(`Abrir ${dest} en ${emaus.nombre}:\n\n• ${cont} becas continúan\n• ${decisiones.length - cont} egresan o se dan de baja\n• cupo ${dest}: ${cupo}\n\n¿Confirmás?`)) return;
    $('cie-error').textContent = '';
    try {
      const r = await api.post('/btu/cierre', { anio_origen: st.anio, emaus_id: st.emausId, decisiones, cupo,
        monto_mensual: $('cie-monto').value === '' ? null : +$('cie-monto').value });
      msg(`${dest} abierto en ${emaus.nombre}: ${r.continuan} continúan, ${r.egresan} egresan, ${r.bajas} bajas${r.cupos_libres != null ? `, ${r.cupos_libres} cupos libres` : ''}.`);
      if (!st.cat.anios.includes(dest)) { st.cat.anios.push(dest); opciones($('sel-anio'), st.cat.anios.map((a) => [a, a]), st.anio); }
      cargarCierre();
    } catch (e) { $('cie-error').textContent = e.message; }
  };
}

init().catch((e) => msg(e.message, 'danger'));
