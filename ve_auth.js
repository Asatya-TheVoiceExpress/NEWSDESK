// auth: reader accounts (neon auth via <api>/auth), shared by emag + newsstand
(function () {
  var base = '';
  var MSG = {
    USER_ALREADY_EXISTS: 'That email already has an account. Sign in instead.',
    USER_ALREADY_EXISTS_USE_ANOTHER_EMAIL: 'That email already has an account. Sign in instead.',
    INVALID_EMAIL_OR_PASSWORD: 'Wrong email or password.',
    INVALID_EMAIL: 'Enter a valid email.',
    PASSWORD_TOO_SHORT: 'Password needs at least 8 characters.',
    PASSWORD_TOO_LONG: 'Password is too long.',
    INVALID_OTP: 'That code is wrong. Check the email and try again.',
    OTP_EXPIRED: 'That code has expired. Send a new one.',
    TOO_MANY_ATTEMPTS: 'Too many tries. Wait a minute and try again.'
  };

  function call(path, body) {
    return fetch(base + 'auth' + path, {
      method: body ? 'POST' : 'GET', credentials: 'include',
      headers: body ? { 'content-type': 'application/json' } : {},
      body: body ? JSON.stringify(body) : undefined
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) {
        if (r.ok) return d || {};
        var e = new Error(MSG[d && d.code] || (d && d.message) || 'Something went wrong. Try again.');
        e.code = d && d.code; throw e;
      });
    });
  }

  function jsonp(params) {
    return new Promise(function (res, rej) {
      var cb = 've_auth_' + Math.random().toString(36).slice(2), s = document.createElement('script');
      var to = setTimeout(function () { done(); rej(new Error('timeout')); }, 12000);
      function done() { clearTimeout(to); try { delete window[cb]; } catch (e) {} s.remove(); }
      window[cb] = function (d) { done(); res(d); };
      params.callback = cb;
      s.src = base + '?' + new URLSearchParams(params).toString();
      s.onerror = function () { done(); rej(new Error('network')); };
      document.head.appendChild(s);
    });
  }

  var A = {
    init: function (api) { base = api ? (api.slice(-1) === '/' ? api : api + '/') : ''; return !!base; },
    ready: function () { return !!base; },
    me: function () { return jsonp({ action: 'me' }).then(function (d) { return d && d.ok ? d : null; }); },
    handleFree: function (h) { return jsonp({ action: 'handle_free', handle: h }); },
    signUp: function (handle, email, pw) { return call('/sign-up/email', { name: handle, email: email, password: pw, rememberMe: true }); },
    signIn: function (email, pw) { return call('/sign-in/email', { email: email, password: pw, rememberMe: true }); },
    signOut: function () { return call('/sign-out', {}); },
    sendCode: function (email) { return call('/email-otp/request-password-reset', { email: email }); },
    resetWithCode: function (email, otp, pw) { return call('/email-otp/reset-password', { email: email, otp: otp, password: pw }); }
  };

  // form: mode in|up|reset; cls = class names per site; onDone(me)
  A.form = function (box, opts) {
    var cls = opts.cls || {}, mode = opts.mode || 'in', sent = false;
    function el(tag, c, txt) { var e = document.createElement(tag); if (c) e.className = c; if (txt != null) e.textContent = txt; return e; }
    function input(ph, type, ac) { var i = el('input', cls.input); i.placeholder = ph; i.type = type || 'text'; if (ac) i.autocomplete = ac; i.setAttribute('aria-label', ph); return i; }
    function link(txt, fn) { var a = el('button', cls.link, txt); a.type = 'button'; a.onclick = fn; return a; }

    function render() {
      box.textContent = '';
      var note = el('p', cls.note), msg = el('p', cls.msg);
      var handle = input('handle (shown on your comments)', 'text', 'username');
      var email = input('email', 'email', 'email');
      var pw = input(mode === 'reset' ? 'new password (8+ characters)' : 'password', 'password', mode === 'in' ? 'current-password' : 'new-password');
      var code = input('6-digit code from the email', 'text', 'one-time-code');
      var go = el('button', cls.btn); go.type = 'button';
      function say(t, bad) { msg.textContent = t; msg.className = (cls.msg || '') + (bad ? ' ' + (cls.err || 'err') : ''); }
      function fail(e) { say(e && e.message ? e.message : 'Could not reach the service. Try again.', true); go.disabled = false; }
      function finish() { return A.me().then(function (m) { if (!m) throw new Error('Signed in, but could not load your account. Reload the page.'); say('Signed in.'); opts.onDone && opts.onDone(m); }); }
      if (mode === 'up') { note.textContent = 'Your handle shows on comments and your shelf. Your email stays private.'; box.appendChild(note); box.appendChild(handle); }
      if (mode === 'in') { note.textContent = 'Sign in with your email and password.'; box.appendChild(note); }
      if (mode === 'reset') { note.textContent = sent ? 'We emailed you a code. Enter it with a new password.' : 'Enter your email and we will send a reset code.'; box.appendChild(note); }
      box.appendChild(email);
      if (mode !== 'reset' || sent) { if (mode === 'reset') box.appendChild(code); box.appendChild(pw); }
      go.textContent = mode === 'up' ? 'Create account' : mode === 'in' ? 'Sign in' : sent ? 'Set new password' : 'Send code';
      box.appendChild(go); box.appendChild(msg);
      if (mode === 'in') { box.appendChild(link('Forgot password?', function () { mode = 'reset'; sent = false; render(); })); box.appendChild(link('New here? Create an account', function () { mode = 'up'; render(); })); }
      else box.appendChild(link('Have an account? Sign in', function () { mode = 'in'; render(); }));
      [handle, email, pw, code].forEach(function (i) { i.addEventListener('keydown', function (e) { if (e.key === 'Enter') go.click(); }); });
      if (opts.email) email.value = opts.email;

      go.onclick = function () {
        var em = email.value.trim(), p = pw.value, h = handle.value.trim();
        if (!A.ready()) return say('Accounts are not set up on this site yet.', true);
        if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(em)) return say('Enter a valid email.', true);
        if ((mode !== 'reset' || sent) && p.length < 8) return say('Password needs at least 8 characters.', true);
        go.disabled = true; say('…');
        if (mode === 'up') {
          if (!/^[A-Za-z0-9_.-]{2,40}$/.test(h)) { go.disabled = false; return say('Handle: 2–40 letters, numbers, _ . -', true); }
          A.handleFree(h).then(function (d) {
            if (d && d.ok && !d.free) throw new Error('That handle is taken. Pick another.');
            return A.signUp(h, em, p);
          }).then(finish).catch(fail);
        } else if (mode === 'in') {
          A.signIn(em, p).then(finish).catch(fail);
        } else if (!sent) {
          A.sendCode(em).then(function () { sent = true; opts.email = em; render(); }).catch(fail);
        } else {
          var c = code.value.trim();
          if (!/^\d{4,8}$/.test(c)) { go.disabled = false; return say('Enter the code from the email.', true); }
          A.resetWithCode(em, c, p).then(function () { return A.signIn(em, p); }).then(finish).catch(fail);
        }
      };
      setTimeout(function () { (mode === 'up' ? handle : email).focus(); }, 0);
    }
    render();
    return { setMode: function (m) { mode = m; sent = false; render(); } };
  };

  window.VEAuth = A;
})();
