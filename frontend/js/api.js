// URL del backend — en producción se sobreescribe con la variable de entorno de Netlify
const API_BASE = window.ENV_API_URL || 'http://localhost:8000';

// Que un doble clic no guarde dos veces lo mismo.
const postEnCurso = new Map();    // altas iguales que todavía no respondieron
const formsEnviados = new Map();  // formulario -> botón, hasta que termine de guardar y refrescar
let pedidos = 0;

function liberarForms() {
  if (pedidos) return;
  formsEnviados.forEach((boton) => boton?.classList.remove('disabled'));
  formsEnviados.clear();
}

document.addEventListener('submit', (e) => {
  if (formsEnviados.has(e.target)) {
    e.preventDefault();
    e.stopImmediatePropagation();
    return;
  }
  e.submitter?.classList.add('disabled');
  formsEnviados.set(e.target, e.submitter);
  setTimeout(liberarForms);  // si el formulario no pidió nada al backend, se libera enseguida
}, true);

const api = {
  request(method, path, body = null, requiresAuth = true) {
    const clave = method === 'POST' ? `${path} ${JSON.stringify(body)}` : null;
    if (postEnCurso.has(clave)) return postEnCurso.get(clave);

    pedidos++;
    const pedido = api.enviar(method, path, body, requiresAuth).finally(() => {
      postEnCurso.delete(clave);
      if (--pedidos === 0) setTimeout(liberarForms);
    });
    if (clave) postEnCurso.set(clave, pedido);
    return pedido;
  },

  async enviar(method, path, body, requiresAuth) {
    const headers = { 'Content-Type': 'application/json' };

    if (requiresAuth) {
      const token = sessionStorage.getItem('token');
      if (!token) {
        window.location.href = '/index.html';
        return;
      }
      headers['Authorization'] = `Bearer ${token}`;
    }

    const options = { method, headers };
    if (body) options.body = JSON.stringify(body);

    const res = await fetch(`${API_BASE}${path}`, options);

    if (res.status === 401) {
      sessionStorage.clear();
      window.location.href = '/index.html';
      return;
    }

    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Error desconocido' }));
      throw new Error(err.detail || 'Error en la solicitud');
    }

    if (res.status === 204) return null;
    const text = await res.text();
    return text ? JSON.parse(text) : null;
  },

  get:    (path)        => api.request('GET',    path),
  post:   (path, body)  => api.request('POST',   path, body),
  put:    (path, body)  => api.request('PUT',    path, body),
  patch:  (path, body)  => api.request('PATCH',  path, body),
  delete: (path)        => api.request('DELETE', path),

  async upload(path, file) {
    const token = sessionStorage.getItem('token');
    const formData = new FormData();
    formData.append('file', file);

    const res = await fetch(`${API_BASE}${path}`, {
      method: 'POST',
      headers: { 'Authorization': `Bearer ${token}` },
      body: formData,
    });

    if (res.status === 401) {
      sessionStorage.clear();
      window.location.href = '/index.html';
      return;
    }
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Error al subir el archivo' }));
      throw new Error(err.detail || 'Error al subir el archivo');
    }
    return res.json();
  },

  async login(email, password) {
    // Login usa form-urlencoded (OAuth2PasswordRequestForm)
    const res = await fetch(`${API_BASE}/auth/login`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
      body: new URLSearchParams({ username: email, password }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => ({ detail: 'Error al iniciar sesión' }));
      throw new Error(err.detail || 'Error al iniciar sesión');
    }
    return res.json();
  },
};
