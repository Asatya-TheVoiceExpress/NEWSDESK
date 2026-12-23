"""Desk shell: app links, tokens, chrome, top bar. Ports: VE_PORT_<KEY>."""
from __future__ import annotations

import os

APPS = [
    ('desk_editor',    'Desk Editor',    8787),
    ('columnroom',     'Columnroom',     8789),
    ('social_manager', 'Social Manager', 8788),
    ('newsroom',       'Newsroom',       8790),
    ('dtp',            'Layout',         8797),
    ('site',           'Reader site',    5000),
]


def app_links(host: str = 'localhost') -> list[dict]:
    out = []
    for key, name, port in APPS:
        port = int(os.environ.get(f'VE_PORT_{key.upper()}', port))
        out.append({'key': key, 'name': name, 'url': f'http://{host}:{port}'})
    return out


def port_for(key: str, default: int) -> int:
    return int(os.environ.get(f'VE_PORT_{key.upper()}', default))


KIT_CSS = r'''
:root{--ink:#0a0a0a;--paper:#fafaf8;--g100:#f2f2f0;--g200:#e5e5e3;--g300:#d0d0ce;--g400:#a8a8a6;
 --g500:#7a7a78;--g600:#555553;--g700:#3a3a38;--rule:1px solid var(--ink);--rt:1px solid var(--g300);
 --sh:3px 3px 0 var(--ink);--sh2:2px 2px 0 var(--ink);
 --ok:#2f6b4f;--warn:#8a6a12;--bad:#a3341f;--ok-bg:rgba(47,107,79,.1);--warn-bg:rgba(138,106,18,.1);--bad-bg:rgba(163,52,31,.1);
 --ui:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;--fm:'Courier Prime','Courier New',monospace;
 --fh:'Playfair Display',Georgia,serif;--fb:'EB Garamond',Garamond,Georgia,serif;
 /* legacy names */
 --line:var(--ink);--dim:var(--g600);--bg:var(--paper);--fg:var(--ink);--panel:var(--g100);--wait:var(--warn)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]):not([data-theme="sepia"]){
 --ink:#e8e8e6;--paper:#141414;--g100:#1e1e1c;--g200:#282826;--g300:#3c3c3a;--g400:#585856;--g500:#7a7a78;
 --g600:#9e9e9c;--g700:#c4c4c2;--sh:3px 3px 0 rgba(232,232,230,.14);--sh2:2px 2px 0 rgba(232,232,230,.14);
 --ok:#7fbf9f;--warn:#d9b45a;--bad:#e8826e;color-scheme:dark}}
:root[data-theme="dark"]{--ink:#e8e8e6;--paper:#141414;--g100:#1e1e1c;--g200:#282826;--g300:#3c3c3a;--g400:#585856;
 --g500:#7a7a78;--g600:#9e9e9c;--g700:#c4c4c2;--sh:3px 3px 0 rgba(232,232,230,.14);--sh2:2px 2px 0 rgba(232,232,230,.14);
 --ok:#7fbf9f;--warn:#d9b45a;--bad:#e8826e;color-scheme:dark}
:root[data-theme="sepia"]{--ink:#2c1e0f;--paper:#f4efe6;--g100:#ece7de;--g200:#e0d9d0;--g300:#cdc5bc;--g400:#a09484;
 --g500:#7a6e60;--g600:#5a5040;--g700:#3a3028;--sh:3px 3px 0 rgba(44,30,15,.18);--sh2:2px 2px 0 rgba(44,30,15,.18)}
*{box-sizing:border-box;border-radius:0}
body.desk{margin:0;background:var(--paper);color:var(--ink);font:13.5px/1.45 var(--ui);-webkit-font-smoothing:antialiased}
.desk h1,.desk h2,.desk h3{font-family:var(--fh);font-weight:700;margin:0}
.desk a{color:inherit}
.desk :focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.desk button,.desk .btn{font:inherit;color:var(--ink);background:var(--paper);border:1px solid var(--ink);
 padding:0 .8rem;min-height:32px;cursor:pointer;display:inline-flex;align-items:center;gap:.35rem;text-decoration:none}
.desk button:hover:not(:disabled),.desk .btn:hover{background:var(--g100)}
.desk button.primary,.desk .btn.primary,.desk button.is-on{background:var(--ink);color:var(--paper);box-shadow:var(--sh)}
.desk button.primary:active:not(:disabled),.desk button.is-on:active{transform:translate(1px,1px);box-shadow:var(--sh2)}
.desk button.ghost{border-color:transparent;background:none}
.desk button.ghost:hover{border-color:var(--g300)}
.desk button.danger{color:var(--bad);border-color:var(--bad)}
.desk button:disabled{opacity:.45;cursor:not-allowed}
.desk input,.desk select,.desk textarea{font:inherit;color:var(--ink);background:var(--paper);border:1px solid var(--g300);
 padding:.35rem .5rem;min-height:32px;width:100%}
.desk input:focus,.desk select:focus,.desk textarea:focus{border-color:var(--ink);outline:none}
.desk label{display:block;color:var(--g600);font-size:.92em;margin:.7rem 0 .2rem}
.desk .hint,.desk .muted{color:var(--g600);font-size:.92em}
.desk .data{font-family:var(--fm);font-size:.92em}

.kit-top{position:sticky;top:0;z-index:50;display:flex;align-items:center;gap:.6rem;height:48px;padding:0 .8rem;
 background:var(--paper);border-bottom:var(--rule)}
.kit-top .kit-spacer{flex:1}
.kit-app{position:relative}
.kit-app>button{border:none;background:none;font-family:var(--fm);text-transform:uppercase;letter-spacing:.08em;
 font-size:.78rem;font-weight:700;padding:0 .5rem}
.kit-menu{position:absolute;top:calc(100% + 4px);left:0;min-width:200px;background:var(--paper);border:var(--rule);
 box-shadow:var(--sh);padding:.25rem 0;z-index:60}
.kit-menu[hidden]{display:none}
.kit-menu a{display:flex;justify-content:space-between;gap:1rem;padding:.45rem .8rem;text-decoration:none}
.kit-menu a:hover{background:var(--g100)}
.kit-menu a.is-here{font-weight:700}
.kit-menu hr{border:none;border-top:var(--rt);margin:.25rem 0}
.kit-menu .kit-theme{display:flex;gap:.25rem;padding:.35rem .8rem}
.kit-menu .kit-theme button{min-height:26px;padding:0 .5rem;font-size:.85em}
.kit-tabs{display:flex;gap:.25rem}
.kit-tabs button{border-color:transparent;background:none}
.kit-tabs button:hover{border-color:var(--g300)}
.kit-tabs button.is-on{background:none;color:var(--ink);box-shadow:none;border-color:var(--ink)}

.desk table{border-collapse:collapse;width:100%}
.desk th,.desk td{border-bottom:var(--rt);padding:.35rem .5rem;text-align:left;vertical-align:top}
.desk th{color:var(--g600);font-weight:400;border-bottom:var(--rule)}
.desk td.num{text-align:right;font-family:var(--fm)}
.desk .log{background:var(--g100);color:var(--ink);font-family:var(--fm);font-size:.82rem;line-height:1.5;
 padding:.7rem .8rem;max-height:52vh;overflow:auto;white-space:pre-wrap;border:var(--rt)}
.desk .log .step{font-weight:700}
.desk .log .err{color:var(--bad)}
.desk .log .cmd{color:var(--g600)}
.desk .st{font-family:var(--fm);font-size:.8em;padding:.05rem .4rem;border:1px solid currentColor}
.desk .st.ok{color:var(--ok);background:var(--ok-bg)} .desk .st.bad{color:var(--bad);background:var(--bad-bg)}
.desk .st.wait{color:var(--warn);background:var(--warn-bg)}
.linkrow{display:flex;gap:.3rem;margin-bottom:.3rem}
.linkrow[hidden]{display:none}
.kit-toast{position:fixed;bottom:1rem;left:50%;transform:translateX(-50%);background:var(--ink);color:var(--paper);
 padding:.5rem .9rem;box-shadow:var(--sh);z-index:100;display:flex;gap:.8rem;align-items:center}
.kit-toast button{background:none;color:var(--paper);border-color:var(--paper);min-height:26px}
@media (prefers-reduced-motion:reduce){.desk *{transition:none!important;transform:none!important}}
'''

THEME_JS = r'''(function(){try{var t=localStorage.getItem('ve-desk-theme');if(t&&t!=='auto')document.documentElement.dataset.theme=t;}catch(e){}})();'''


def topbar(current: str, title: str, tabs_html: str = '', right_html: str = '', host: str = 'localhost') -> str:
    """Top bar + app switcher."""
    links = ''.join(
        f'<a href="{a["url"]}"{" class=\"is-here\"" if a["key"] == current else ""}'
        f'{"" if a["key"] == current else " target=\"_blank\""}>{a["name"]}</a>'
        for a in app_links(host))
    return f'''<header class="kit-top">
  <div class="kit-app"><button id="kitAppBtn" aria-haspopup="menu" aria-expanded="false">{title} ▾</button>
    <div class="kit-menu" id="kitAppMenu" role="menu" hidden>{links}<hr>
      <div class="kit-theme" id="kitTheme"><button data-t="auto">Auto</button><button data-t="light">Light</button><button data-t="dark">Dark</button><button data-t="sepia">Sepia</button></div>
    </div></div>
  {tabs_html}<div class="kit-spacer"></div>{right_html}
</header>
<script>(function(){{
  var b=document.getElementById('kitAppBtn'),m=document.getElementById('kitAppMenu');
  b.onclick=function(e){{e.stopPropagation();m.hidden=!m.hidden;b.setAttribute('aria-expanded',!m.hidden);}};
  document.addEventListener('click',function(e){{if(!m.contains(e.target))m.hidden=true;}});
  document.addEventListener('keydown',function(e){{if(e.key==='Escape')m.hidden=true;}});
  document.querySelectorAll('#kitTheme button').forEach(function(x){{x.onclick=function(){{
    var t=x.dataset.t;try{{localStorage.setItem('ve-desk-theme',t);}}catch(_){{}}
    if(t==='auto')delete document.documentElement.dataset.theme;else document.documentElement.dataset.theme=t;}};}});
}})();</script>'''


def toast_js() -> str:
    return r'''function toast(msg,undo){var o=document.querySelector('.kit-toast');if(o)o.remove();
  var t=document.createElement('div');t.className='kit-toast';t.textContent=msg;
  if(undo){var u=document.createElement('button');u.textContent='Undo';u.onclick=function(){t.remove();undo();};t.appendChild(u);}
  document.body.appendChild(t);setTimeout(function(){t.remove();},undo?8000:4000);}
function twoStep(btn,fn){var label=btn.textContent,armed=false,timer;btn.addEventListener('click',function(e){
  e.stopImmediatePropagation();if(!armed){armed=true;btn.textContent='Confirm';btn.classList.add('danger');
  timer=setTimeout(function(){armed=false;btn.textContent=label;btn.classList.remove('danger');},4000);return;}
  clearTimeout(timer);armed=false;btn.textContent=label;btn.classList.remove('danger');fn();},true);return btn;}
function linkField(canvas){var row=document.createElement('div');row.className='linkrow';row.hidden=true;
  var url=document.createElement('input');url.placeholder='https://';var add=document.createElement('button');add.textContent='Add link';
  var saved=null;function apply(){if(saved){var s=getSelection();s.removeAllRanges();s.addRange(saved);}
    if(url.value)document.execCommand('createLink',false,url.value);url.value='';row.hidden=true;canvas.focus();}
  url.onkeydown=function(e){if(e.key==='Enter'){e.preventDefault();apply();}if(e.key==='Escape'){row.hidden=true;canvas.focus();}};
  add.onclick=apply;row.append(url,add);
  return {row:row,open:function(){var s=getSelection();saved=s.rangeCount?s.getRangeAt(0).cloneRange():null;row.hidden=false;url.focus();}};}'''
