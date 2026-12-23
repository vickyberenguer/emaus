// Envía los avisos de CORApp desde la cuenta de Google donde está publicado este script.
// La clave no va en el código: Configuración del proyecto → Propiedades de la secuencia de comandos → TOKEN
function doPost(e) {
  const datos = JSON.parse(e.postData.contents);
  const token = PropertiesService.getScriptProperties().getProperty('TOKEN');
  if (!token || datos.token !== token) return responder({ ok: false });
  const enviados = [];
  datos.para.forEach(function (para) {
    try {
      MailApp.sendEmail({ to: para, subject: datos.asunto, body: datos.texto, name: 'CORApp' });
      enviados.push(para);
    } catch (err) {
      console.error(err);
    }
  });
  return responder({ ok: true, enviados: enviados });
}

function responder(objeto) {
  return ContentService.createTextOutput(JSON.stringify(objeto)).setMimeType(ContentService.MimeType.JSON);
}
