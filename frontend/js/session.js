const session = {
  token:   () => sessionStorage.getItem('token'),
  rol:     () => sessionStorage.getItem('rol'),
  nombre:  () => sessionStorage.getItem('nombre'),
  emausId: () => sessionStorage.getItem('emaus_id') || null,

  requireRol(rolesPermitidos) {
    if (!this.token() || !rolesPermitidos.includes(this.rol())) {
      window.location.href = '/index.html';
    }
  },

  logout() {
    sessionStorage.clear();
    window.location.href = '/index.html';
  },

  cambiarPassword() {
    let modal = document.getElementById('modal-password');
    if (!modal) {
      const campo = (id, texto, tipo) => `
        <label class="form-label small fw-semibold" for="${id}">${texto}</label>
        <input type="password" class="form-control mb-3" id="${id}" required autocomplete="${tipo}">`;
      document.body.insertAdjacentHTML('beforeend', `
        <div class="modal fade" id="modal-password" tabindex="-1" aria-hidden="true">
          <div class="modal-dialog modal-sm">
            <form class="modal-content">
              <div class="modal-header">
                <h6 class="modal-title">Cambiar contraseña</h6>
                <button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="Cerrar"></button>
              </div>
              <div class="modal-body">
                ${campo('pw-actual', 'Contraseña actual', 'current-password')}
                ${campo('pw-nueva', 'Contraseña nueva (mínimo 8)', 'new-password')}
                ${campo('pw-repetir', 'Repetir la nueva', 'new-password')}
                <div id="pw-aviso" class="small" role="alert"></div>
              </div>
              <div class="modal-footer">
                <button type="submit" class="btn btn-primary btn-sm">Guardar</button>
              </div>
            </form>
          </div>
        </div>`);
      modal = document.getElementById('modal-password');
      const form = modal.querySelector('form');
      const aviso = modal.querySelector('#pw-aviso');
      const boton = form.querySelector('[type=submit]');
      const avisar = (texto, clase) => {
        aviso.textContent = texto;
        aviso.className = `small ${clase}`;
      };
      form.addEventListener('submit', async (e) => {
        e.preventDefault();
        const nueva = form.querySelector('#pw-nueva').value;
        if (nueva !== form.querySelector('#pw-repetir').value) {
          avisar('Las dos contraseñas nuevas no coinciden', 'text-danger');
          return;
        }
        boton.disabled = true;
        try {
          await api.post('/auth/cambiar-password', { actual: form.querySelector('#pw-actual').value, nueva });
          form.reset();
          avisar('Contraseña cambiada. Usala la próxima vez que ingreses.', 'text-success');
        } catch (err) {
          avisar(err.message, 'text-danger');
        } finally {
          boton.disabled = false;
        }
      });
      modal.addEventListener('hidden.bs.modal', () => { form.reset(); avisar('', ''); });
    }
    bootstrap.Modal.getOrCreateInstance(modal).show();
  },

  pintarNavbar(tituloSeccion) {
    const el = document.getElementById('navbar-info');
    if (el) {
      el.innerHTML = `
        <span class="text-white-50 small me-3 d-none d-md-inline">${tituloSeccion}</span>
        <span class="text-white small me-3 d-none d-sm-inline"><i class="bi bi-person-circle"></i> ${this.nombre() || ''}</span>
        <button class="btn btn-sm btn-outline-light me-2" onclick="session.cambiarPassword()" title="Cambiar contraseña">
          <i class="bi bi-key"></i> <span class="d-none d-md-inline">Contraseña</span>
        </button>
        <button class="btn btn-sm btn-outline-light" onclick="session.logout()">
          <i class="bi bi-box-arrow-right"></i> Salir
        </button>`;
    }
    // Ocultar el botón Admin si el usuario no es admin
    const linkAdmin = document.getElementById('link-admin');
    if (linkAdmin && this.rol() !== 'admin') {
      linkAdmin.style.display = 'none';
    }
    // Seguimiento: admin siempre; referentes y BTU cuando se habilite
    const linkSeg = document.getElementById('link-seguimiento');
    if (linkSeg) {
      if (this.rol() === 'admin') linkSeg.style.display = '';
      else if (['responsable', 'btu'].includes(this.rol())) {
        api.get('/seguimiento/acceso').then((r) => { if (r.habilitado) linkSeg.style.display = ''; }).catch(() => {});
      }
    }
    // BTU: solo admin y rol btu. El rol btu solo ve BTU.
    const linkBtu = document.getElementById('link-btu');
    if (linkBtu && !['admin', 'btu'].includes(this.rol())) {
      linkBtu.style.display = 'none';
    }
    if (this.rol() === 'btu') {
      ['link-control', 'link-tablero', 'link-admin'].forEach(id => {
        const el = document.getElementById(id);
        if (el) el.style.display = 'none';
      });
    }
  },
};
