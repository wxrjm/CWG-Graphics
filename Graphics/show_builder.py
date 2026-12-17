#!/usr/bin/env python3
"""CWG Show Builder -- pick graphics, put them in order and play them in OBS like a slideshow.

    python show_builder.py        (or double-click "Show Builder.bat")  ->  http://localhost:8774

Builder page   pick graphics from the newest run (output/<latest_folder>), drag them into order, set how long each
               one stays up, save as a named show.  Shows are kept in shows.json next to this script.
Player page    http://localhost:8774/play?show=<name>  ->  add as an OBS Browser Source, 1920 x 1080.
               It always shows the newest copy of each graphic (re-checked every loop), skips graphics that weren't
               made this run (no snow map on a dry day), and picks up show edits without touching OBS.
               Options: &loop=0 plays once then holds the last slide, &transition=cut|fade|slide.

Standard library only.
"""
import http.server
import json
import socketserver
import sys
import threading
import time
import urllib.parse
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PORT = 8774
SHOWS = ROOT / "shows.json"
LOCK = threading.Lock()


def latest_dir():
    try:
        cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    except Exception:
        cfg = {}
    return ROOT / "output" / (cfg.get("latest_folder") or "latest_cwg")


def library():
    """Every wide graphic in the latest folder: [{path, folder, name, mtime}] grouped by folder."""
    base = latest_dir()
    out = []
    if not base.exists():
        return out
    for p in sorted(base.rglob("*.png")):
        rel = p.relative_to(base).as_posix()
        parts = rel.split("/")
        if any(x in ("Vertical", "Post", "Square") for x in parts[:-1]) or p.name.startswith("."):
            continue  # wide (16:9) only: that's what goes on the stream
        out.append({"path": rel, "folder": "/".join(parts[:-1]) or "Other", "name": p.stem,
                    "mtime": int(p.stat().st_mtime)})
    return out


def load_shows():
    try:
        return json.loads(SHOWS.read_text(encoding="utf-8"))
    except Exception:
        return {"shows": {"Main Show": {"default_seconds": 10, "transition": "fade", "slides": []}}}


def save_shows(data):
    with LOCK:
        tmp = SHOWS.with_suffix(".tmp")
        tmp.write_text(json.dumps(data, indent=2), encoding="utf-8")
        tmp.replace(SHOWS)


BUILDER = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>CWG Show Builder</title>
<style>
:root{--blue:#0e40a0;--blue2:#1656ba;--sky:#5599fa;--gray:#e6eaf0;--ink:#102a5c;--muted:#5a6a86}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 "Segoe UI",system-ui,sans-serif;background:var(--gray);color:var(--ink)}
header{background:var(--blue);color:#fff;padding:12px 20px;display:flex;align-items:center;gap:14px;border-bottom:6px solid var(--sky)}
header h1{font-size:20px;margin:0;letter-spacing:.5px}header .sp{flex:1}
select,input,button{font:inherit}button{background:var(--blue2);color:#fff;border:0;border-radius:6px;padding:7px 12px;cursor:pointer}
button.ghost{background:#fff;color:var(--blue)}button.warn{background:#b8323c}button:hover{filter:brightness(1.1)}
main{display:grid;grid-template-columns:1fr 470px;height:calc(100vh - 62px)}
#lib{overflow:auto;padding:14px 18px}#lib .bar{display:flex;gap:8px;margin-bottom:10px;position:sticky;top:-14px;background:var(--gray);padding:8px 0}
#lib input{flex:1;padding:7px 10px;border:1px solid #b8c3d6;border-radius:6px}
h3{margin:16px 0 6px;font-size:13px;letter-spacing:.6px;text-transform:uppercase;color:var(--muted)}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}
.card{background:#fff;border-radius:8px;overflow:hidden;cursor:pointer;border:2px solid transparent;position:relative}
.card:hover{border-color:var(--sky)}.card img{width:100%;aspect-ratio:16/9;object-fit:cover;display:block;background:#cfd6e2}
.card div{padding:5px 8px;font-size:12px;font-weight:600}.card.in::after{content:"IN SHOW";position:absolute;top:6px;right:6px;background:var(--blue);color:#fff;font-size:10px;padding:2px 6px;border-radius:4px}
aside{background:#fff;border-left:1px solid #c8d0de;display:flex;flex-direction:column;min-height:0}
aside .top{padding:12px 14px;border-bottom:1px solid #e0e5ee;display:flex;flex-wrap:wrap;gap:8px;align-items:center}
aside .top label{font-size:12px;color:var(--muted)}aside .top input[type=number]{width:62px;padding:5px}
#slides{list-style:none;margin:0;padding:8px;overflow:auto;flex:1}
#slides li{display:grid;grid-template-columns:22px 112px 1fr auto;gap:8px;align-items:center;padding:6px;border-radius:8px;margin-bottom:6px;background:var(--gray);cursor:grab}
#slides li.drag{opacity:.4}#slides li.missing{outline:2px dashed #b8323c}
#slides li img{width:112px;aspect-ratio:16/9;object-fit:cover;border-radius:4px}
#slides .n{font-weight:700;color:var(--muted);text-align:center}#slides .t{font-size:12px;font-weight:600}
#slides .t small{display:block;font-weight:400;color:var(--muted)}#slides .c{display:flex;flex-direction:column;gap:4px;align-items:flex-end}
#slides .c input{width:54px;padding:3px}#slides .c button{padding:2px 8px;font-size:12px}
.foot{padding:10px 14px;border-top:1px solid #e0e5ee;display:flex;gap:8px;flex-wrap:wrap;align-items:center}
#url{flex:1;font-size:12px;padding:6px;border:1px solid #c8d0de;border-radius:6px;background:#f5f7fa}
#status{font-size:12px;color:var(--muted)}#empty{color:var(--muted);text-align:center;padding:30px 10px}
#prev{position:fixed;inset:0;background:rgba(5,20,50,.85);display:none;align-items:center;justify-content:center;z-index:9}
#prev iframe{width:80vw;aspect-ratio:16/9;border:0;box-shadow:0 10px 40px #000}#prev button{position:absolute;top:20px;right:24px}
</style></head><body>
<header><h1>CWG SHOW BUILDER</h1><select id="show"></select><button class="ghost" id="new">New show</button>
<button class="ghost" id="ren">Rename</button><button class="warn" id="del">Delete</button><span class="sp"></span>
<span id="status"></span></header>
<main><section id="lib"><div class="bar"><input id="q" placeholder="Search graphics (e.g. Charlotte, 7-Day, SPC)…">
<button class="ghost" id="reload">Refresh list</button></div><div id="groups"></div></section>
<aside><div class="top"><label>Default seconds <input type="number" id="secs" min="2" max="300"></label>
<label>Transition <select id="trans"><option value="fade">Fade</option><option value="slide">Slide</option><option value="cut">Cut</option></select></label>
<button class="ghost" id="clear">Clear</button></div>
<ul id="slides"></ul><div class="foot"><button id="save">Save show</button><button class="ghost" id="play">Preview</button>
<input id="url" readonly title="Add this as an OBS Browser Source (1920x1080)"><button class="ghost" id="copy">Copy OBS URL</button></div></aside></main>
<div id="prev"><button id="close">Close preview</button><iframe id="pf"></iframe></div>
<script>
let data={shows:{}},lib=[],cur=null,dirty=false;const $=s=>document.querySelector(s);
const img=p=>'/img/'+p.split('/').map(encodeURIComponent).join('/');
const show=()=>data.shows[cur];
function status(t){$('#status').textContent=t}
function mark(){dirty=true;status('Unsaved changes')}
async function load(){data=await (await fetch('/api/shows')).json();lib=await (await fetch('/api/library')).json();
 const names=Object.keys(data.shows);if(!names.length){data.shows['Main Show']={default_seconds:10,transition:'fade',slides:[]};names.push('Main Show')}
 if(!cur||!data.shows[cur])cur=names[0];fillShows();drawLib();drawShow()}
function fillShows(){$('#show').innerHTML=Object.keys(data.shows).map(n=>`<option${n==cur?' selected':''}>${n}</option>`).join('')}
function drawLib(){const q=$('#q').value.toLowerCase(),inShow=new Set(show().slides.map(s=>s.path)),g={};
 lib.filter(x=>!q||(x.folder+' '+x.name).toLowerCase().includes(q)).forEach(x=>(g[x.folder]=g[x.folder]||[]).push(x));
 $('#groups').innerHTML=Object.keys(g).length?Object.entries(g).map(([f,xs])=>`<h3>${f}</h3><div class="grid">${xs.map(x=>
 `<div class="card${inShow.has(x.path)?' in':''}" data-p="${x.path}" title="Click to add to the show"><img loading="lazy" src="${img(x.path)}?v=${x.mtime}"><div>${x.name}</div></div>`).join('')}</div>`).join('')
 :'<p id="empty">No graphics yet. Run the graphics once (run_graphics.bat) and click Refresh list.</p>';
 document.querySelectorAll('.card').forEach(c=>c.onclick=()=>{show().slides.push({path:c.dataset.p});mark();drawShow();drawLib()})}
function drawShow(){const s=show(),have=new Set(lib.map(x=>x.path));$('#secs').value=s.default_seconds||10;$('#trans').value=s.transition||'fade';
 $('#url').value=location.origin+'/play?show='+encodeURIComponent(cur);
 $('#slides').innerHTML=s.slides.length?s.slides.map((x,i)=>{const nm=x.path.split('/').pop().replace(/\.png$/,'');
 return `<li draggable="true" data-i="${i}" class="${have.has(x.path)?'':'missing'}"><span class="n">${i+1}</span><img src="${img(x.path)}">
 <span class="t">${nm}<small>${have.has(x.path)?x.path.split('/').slice(0,-1).join(' / '):'Not in the latest run: skipped when playing'}</small></span>
 <span class="c"><input type="number" min="2" max="300" placeholder="${s.default_seconds||10}" value="${x.seconds||''}" title="Seconds (blank = default)">
 <button class="warn" data-x="${i}">Remove</button></span></li>`}).join(''):'<p id="empty">Click graphics on the left to add them. Drag to reorder.</p>';
 document.querySelectorAll('#slides li').forEach(li=>{const i=+li.dataset.i;
  li.querySelector('input').onchange=e=>{const v=+e.target.value;if(v)s.slides[i].seconds=v;else delete s.slides[i].seconds;mark()};
  li.querySelector('button').onclick=()=>{s.slides.splice(i,1);mark();drawShow();drawLib()};
  li.ondragstart=e=>{li.classList.add('drag');e.dataTransfer.setData('text',i)};li.ondragend=()=>li.classList.remove('drag');
  li.ondragover=e=>e.preventDefault();li.ondrop=e=>{e.preventDefault();const from=+e.dataTransfer.getData('text');
   const [m]=s.slides.splice(from,1);s.slides.splice(i,0,m);mark();drawShow()}})}
async function save(){const r=await fetch('/api/shows',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 if(r.ok){dirty=false;status('Saved '+new Date().toLocaleTimeString()+' · OBS picks it up on the next loop')}else status('Save failed')}
$('#show').onchange=e=>{cur=e.target.value;drawLib();drawShow()};
$('#new').onclick=()=>{const n=prompt('Name for the new show:');if(!n||data.shows[n])return;data.shows[n]={default_seconds:10,transition:'fade',slides:[]};cur=n;fillShows();mark();drawLib();drawShow()};
$('#ren').onclick=()=>{const n=prompt('Rename show to:',cur);if(!n||n==cur||data.shows[n])return;data.shows[n]=data.shows[cur];delete data.shows[cur];cur=n;fillShows();mark();drawShow()};
$('#del').onclick=()=>{if(!confirm('Delete the show "'+cur+'"?'))return;delete data.shows[cur];cur=null;mark();
 if(!Object.keys(data.shows).length)data.shows['Main Show']={default_seconds:10,transition:'fade',slides:[]};cur=Object.keys(data.shows)[0];fillShows();drawLib();drawShow()};
$('#secs').onchange=e=>{show().default_seconds=+e.target.value||10;mark();drawShow()};$('#trans').onchange=e=>{show().transition=e.target.value;mark()};
$('#clear').onclick=()=>{if(confirm('Remove every slide from this show?')){show().slides=[];mark();drawShow();drawLib()}};
$('#q').oninput=drawLib;$('#reload').onclick=load;$('#save').onclick=save;
$('#copy').onclick=()=>{navigator.clipboard.writeText($('#url').value);status('OBS URL copied')};
$('#play').onclick=async()=>{if(dirty)await save();$('#pf').src='/play?show='+encodeURIComponent(cur)+'&t='+Date.now();$('#prev').style.display='flex'};
$('#close').onclick=()=>{$('#prev').style.display='none';$('#pf').src='about:blank'};
window.onbeforeunload=()=>dirty?'Unsaved changes':undefined;load();
</script></body></html>"""

PLAYER = r"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>CWG Show</title>
<style>html,body{margin:0;width:100%;height:100%;overflow:hidden;background:transparent}
.s{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;opacity:0}
.fade{transition:opacity .8s ease}.slide{transition:transform .7s ease,opacity .7s ease}
#msg{position:absolute;inset:0;display:none;align-items:center;justify-content:center;font:600 3vw "Segoe UI",sans-serif;color:#0e40a0;background:#e6eaf0}
</style></head><body><img class="s" id="a"><img class="s" id="b"><div id="msg"></div>
<script>
const P=new URLSearchParams(location.search),NAME=P.get('show')||'Main Show',LOOP=P.get('loop')!=='0';
let slides=[],idx=-1,front=document.getElementById('a'),back=document.getElementById('b'),trans='fade',def=10,timer;
const img=p=>'/img/'+p.split('/').map(encodeURIComponent).join('/');
async function refresh(){ // newest show + which graphics exist right now (graphics not made this run are skipped)
 try{const [sh,lib]=await Promise.all([fetch('/api/shows?t='+Date.now()).then(r=>r.json()),fetch('/api/library?t='+Date.now()).then(r=>r.json())]);
  const s=sh.shows[NAME],m=new Map(lib.map(x=>[x.path,x.mtime]));if(!s){slides=[];return msg('No show named "'+NAME+'"')}
  trans=P.get('transition')||s.transition||'fade';def=s.default_seconds||10;
  slides=s.slides.filter(x=>m.has(x.path)).map(x=>({src:img(x.path)+'?v='+m.get(x.path),secs:x.seconds||def}));
  if(!slides.length)msg('No graphics in "'+NAME+'" are in the latest run');else document.getElementById('msg').style.display='none'}catch(e){}}
function msg(t){const m=document.getElementById('msg');m.textContent=t;m.style.display='flex'}
function show(el,on){el.className='s '+(trans==='cut'?'':trans);
 if(trans==='slide'){el.style.transform=on?'translateX(0)':'translateX(-6%)'}el.style.opacity=on?1:0}
async function next(){clearTimeout(timer);
 if(idx+1>=slides.length||idx<0){if(idx>=0&&!LOOP)return;await refresh();idx=-1}
 if(!slides.length){timer=setTimeout(next,15000);return}
 idx++;const s=slides[idx];
 const pre=new Image();pre.onload=()=>{back.src=s.src;if(trans==='slide'){back.className='s';back.style.transform='translateX(6%)';back.style.opacity=0;back.offsetWidth}
  show(back,true);show(front,false);[front,back]=[back,front];timer=setTimeout(next,s.secs*1000)};
 pre.onerror=()=>{timer=setTimeout(next,50)};pre.src=s.src}
refresh().then(next);
</script></body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _send(self, body, ctype="text/html; charset=utf-8", code=200):
        data = body if isinstance(body, bytes) else body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        if u.path in ("/", "/builder"):
            return self._send(BUILDER)
        if u.path == "/play":
            return self._send(PLAYER)
        if u.path == "/api/library":
            return self._send(json.dumps(library()), "application/json")
        if u.path == "/api/shows":
            return self._send(json.dumps(load_shows()), "application/json")
        if u.path.startswith("/img/"):
            base = latest_dir().resolve()
            p = (base / urllib.parse.unquote(u.path[5:])).resolve()
            if base not in p.parents or p.suffix.lower() != ".png" or not p.is_file():
                return self._send("not found", "text/plain", 404)
            for _ in range(3):  # the run may be swapping the file in right now
                try:
                    return self._send(p.read_bytes(), "image/png")
                except OSError:
                    time.sleep(0.2)
            return self._send("busy", "text/plain", 503)
        return self._send("not found", "text/plain", 404)

    def do_POST(self):
        if urllib.parse.urlparse(self.path).path != "/api/shows":
            return self._send("not found", "text/plain", 404)
        try:
            data = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
            assert isinstance(data.get("shows"), dict)
        except Exception:
            return self._send("bad show data", "text/plain", 400)
        save_shows(data)
        return self._send('{"ok":true}', "application/json")


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    port = next((int(a) for a in sys.argv[1:] if a.isdigit()), PORT)
    srv = Server(("127.0.0.1", port), Handler)
    url = f"http://localhost:{port}/"
    print(f"CWG Show Builder: {url}")
    print(f"OBS Browser Source: {url}play?show=Main%20Show   (1920 x 1080)")
    print(f"Graphics from: {latest_dir()}")
    print("Leave this window open while OBS is playing a show. Ctrl+C to stop.")
    if "--no-browser" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
