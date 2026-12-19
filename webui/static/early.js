// Runs before the page's own script: tells MMacro how far the page got and any error, so a page that never
// loads leaves the reason in logs.txt. Pictures carry it, so it works even where fetch does not.
window.say = text => { new Image().src = '/hello?' + encodeURIComponent(String(text).slice(0, 180)); };
addEventListener('error', e => say('error ' + (e.message || (e.target && (e.target.src || e.target.href)) || '?') +
  (e.filename ? ' at ' + e.filename.split('/').pop() + ':' + e.lineno : '')), true);
addEventListener('unhandledrejection', e => say('rejected ' + (e.reason && e.reason.message || e.reason)));
say('html ' + navigator.userAgent.replace(/^.*?\) /, ''));
