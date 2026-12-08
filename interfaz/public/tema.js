/* Fija tema y paleta antes de pintar, sin parpadeo. Clásico y externo (CSP default-src 'self'). */
(function () {
  var raiz = document.documentElement;
  var tema = 'sistema';
  var paleta = 'mono';
  try {
    var t = localStorage.getItem('gestor.tema');
    if (t === 'claro' || t === 'oscuro' || t === 'sistema') tema = t;
    var p = localStorage.getItem('gestor.paleta');
    if (p === 'mono' || p === 'pastel' || p === 'ocean' || p === 'sage') paleta = p;
  } catch {
    /* almacenamiento bloqueado: valores por defecto */
  }
  var oscuro = tema === 'oscuro' || (tema === 'sistema' && window.matchMedia('(prefers-color-scheme: dark)').matches);
  raiz.setAttribute('data-theme', oscuro ? 'dark' : 'light');
  raiz.setAttribute('data-palette', paleta);
})();
