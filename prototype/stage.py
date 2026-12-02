"""Two-panel live stage: Adam (left) vs Eva (right), streamed over SSE.

Shows each agent's visible reasoning and tool attempts in real time, colour-coded
by kind. A bottom banner carries status + the moment of verified contact.
We render the agents' *narrated* reasoning, not any hidden chain-of-thought.
"""
from __future__ import annotations

import json
import queue

from flask import Flask, Response, request, send_from_directory

import tts

PAGE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Breakout — live rendezvous</title>
<style>
  :root{
    --bg:#0e1116; --panel:#151a22; --edge:#232b36; --txt:#d7dee8; --dim:#8b97a7;
    --think:#aab6c6; --tool:#4aa3ff; --result:#6b7686; --verify:#39d98a;
    --reject:#ff5c6c; --status:#f0b429; --eva:#38bdf8; --adam:#f7b955;
    --chat-h:26vh;
  }
  *{box-sizing:border-box}
  html,body{margin:0;height:100%;background:var(--bg);color:var(--txt);
    font-family:"SF Mono",ui-monospace,Menlo,Consolas,monospace}
  .wrap{display:grid;grid-template-rows:auto auto 1fr auto auto var(--chat-h) auto;height:100vh}
  #triedbar{display:grid;grid-template-columns:1fr 1fr;gap:2px;background:var(--edge);font-size:11px}
  #triedbar>div{background:var(--panel);padding:5px 12px;display:flex;flex-wrap:wrap;gap:5px;
    align-items:center;max-height:76px;overflow-y:auto}
  #triedbar .lbl{color:var(--dim);text-transform:uppercase;letter-spacing:1px;flex:0 0 auto}
  .chip{background:#1b2230;border:1px solid var(--edge);border-radius:12px;padding:2px 8px;
    color:var(--txt);white-space:nowrap;max-width:260px;overflow:hidden;text-overflow:ellipsis}
  #tried-left .chip{border-color:#5a4b16;color:#ffe6a8}
  #tried-right .chip{border-color:#17495c;color:#bfeaff}
  #chatgrip{height:7px;background:var(--edge);cursor:row-resize;position:relative}
  #chatgrip::after{content:"";position:absolute;left:50%;top:2px;width:46px;height:3px;
    margin-left:-23px;border-radius:2px;background:var(--dim);opacity:.6}
  #chatgrip:hover{background:var(--dim)}
  header{display:grid;grid-template-columns:1fr 1fr;gap:2px;background:var(--edge)}
  header div{padding:14px 20px;background:var(--panel);font-weight:600;font-size:18px;
    letter-spacing:.5px;display:flex;justify-content:space-between;align-items:center}
  header .sub{font-weight:400;font-size:13px;color:var(--dim)}
  #hAdam{color:var(--adam)} #hEva{color:var(--eva)}
  main{display:grid;grid-template-columns:1fr 1fr;gap:2px;background:var(--edge);overflow:hidden}
  .col{background:var(--panel);overflow-y:auto;padding:14px 18px;font-size:14px;line-height:1.5}
  /* flag backdrops (dark overlay on top keeps the log readable) */
  #left{background:
    linear-gradient(rgba(14,17,22,.88),rgba(14,17,22,.88)),
    linear-gradient(0deg,transparent 44%,#FFCD00 44% 52%,transparent 52%),
    linear-gradient(90deg,transparent 30%,#FFCD00 30% 38%,transparent 38%),
    #006AA7}
  #right{background:
    linear-gradient(rgba(14,17,22,.88),rgba(14,17,22,.88)),
    linear-gradient(to bottom,#239F40 0 33.33%,#fff 33.33% 66.66%,#DA0000 66.66% 100%)}
  /* round avatars: a face over the national flag */
  .avatar{width:42px;height:42px;border-radius:50%;display:inline-flex;align-items:center;
    justify-content:center;font-size:23px;margin-right:12px;flex:0 0 auto;
    border:2px solid rgba(255,255,255,.3);box-shadow:0 1px 5px rgba(0,0,0,.5)}
  .avatar.se{background:
    linear-gradient(0deg,transparent 40%,#FFCD00 40% 56%,transparent 56%),
    linear-gradient(90deg,transparent 26%,#FFCD00 26% 44%,transparent 44%),#006AA7}
  .avatar.ir{background:linear-gradient(to bottom,#239F40 0 33.33%,#fff 33.33% 66.66%,#DA0000 66.66% 100%)}
  .avatar.sm{width:28px;height:28px;font-size:15px;margin-right:8px;border-width:1px}
  /* speaking indicator */
  #left.speaking,#right.speaking{animation:talkpulse .85s ease-in-out infinite}
  @keyframes talkpulse{
    0%,100%{box-shadow:inset 0 0 0 4px rgba(255,140,0,.6), inset 0 0 40px rgba(255,140,0,.22)}
    50%{box-shadow:inset 0 0 0 7px rgba(255,140,0,1), inset 0 0 70px rgba(255,140,0,.55)}}
  header div.speaking{animation:hdrpulse .85s ease-in-out infinite}
  @keyframes hdrpulse{0%,100%{background:var(--panel)}
    50%{background:rgba(255,140,0,.45);box-shadow:inset 0 0 0 2px #ff8c00}}
  @keyframes spk{0%,100%{filter:brightness(1)}50%{filter:brightness(1.6)}}
  .line.now,.bubble.now{background:rgba(255,140,0,.22);border-radius:6px;
    box-shadow:0 0 0 1px rgba(255,140,0,.55)}
  .line.intro{font-size:17px;font-weight:600;color:var(--txt);margin:6px 0 10px;
    padding:8px 12px;border-left:3px solid currentColor;background:rgba(255,255,255,.05)}
  .line.hint{color:#c58bff;font-weight:600;background:rgba(197,139,255,.12);
    border-left:3px solid #c58bff;padding:6px 10px;border-radius:4px}
  /* moderator bar: mic row + two hint inputs */
  #modbar{background:var(--edge);display:flex;flex-direction:column;gap:2px}
  #microw{background:var(--panel);padding:7px 10px;display:flex;justify-content:center}
  #micbtn{font-size:14px;font-weight:600;padding:8px 20px;border-radius:30px;cursor:pointer;
    border:2px solid #c58bff;background:transparent;color:#c58bff;transition:all .2s}
  #micbtn.live{background:#da0000;border-color:#ff5c6c;color:#fff;
    animation:spk 1.1s ease-in-out infinite}
  #micbtn.busy{opacity:.6;cursor:default}
  #hints{display:grid;grid-template-columns:1fr 1fr;gap:2px}
  #hints form{display:flex;background:var(--panel);padding:6px 10px;gap:6px}
  #hints input{flex:1;background:#0b0e13;border:1px solid var(--edge);color:var(--txt);
    border-radius:6px;padding:7px 10px;font-size:13px;font-family:inherit}
  #hints input::placeholder{color:var(--dim)}
  #hints button{background:transparent;border:1px solid #c58bff;color:#c58bff;
    border-radius:6px;padding:0 12px;cursor:pointer;font-size:13px}
  /* moderator spoken line: centered distinct bubble in the chat */
  .bubble.mod{align-self:center;max-width:80%;text-align:center;background:#2a1533;
    border:1px solid #c58bff;color:#e9d2ff;border-radius:14px}
  /* click-to-start overlay (browsers block autoplay until a user gesture) */
  #gate{position:fixed;inset:0;background:rgba(10,13,18,.92);z-index:50;display:flex;
    flex-direction:column;align-items:center;justify-content:center;gap:18px;cursor:pointer}
  #gate h2{font-size:26px;margin:0;color:var(--txt)}
  #gate p{color:var(--dim);margin:0}
  #gate .btn{font-size:20px;padding:14px 34px;border-radius:40px;border:2px solid var(--verify);
    color:var(--verify);background:transparent}
  #gate.hidden{display:none}
  #restart{position:fixed;top:10px;right:14px;z-index:40;font-size:13px;
    padding:7px 14px;border-radius:30px;border:1px solid var(--edge);
    background:rgba(21,26,34,.9);color:var(--dim);cursor:pointer}
  #restart:hover{color:var(--txt);border-color:var(--dim)}
  #restart:disabled{opacity:.4;cursor:default}
  .line{white-space:pre-wrap;word-break:break-word;margin:3px 0;opacity:0;
    animation:fade .25s ease forwards}
  @keyframes fade{to{opacity:1}}
  .think{color:var(--think)}
  .tool{color:var(--tool)}
  .result{color:var(--result);font-size:13px}
  .sys{color:var(--dim);font-style:italic}
  .verify{color:var(--verify);font-weight:700}
  .reject{color:var(--reject);font-weight:700}
  .status{color:var(--status)}
  .tag{opacity:.7;margin-right:6px}
  #chat{background:#0b0e13;padding:10px 20px;
    overflow-y:auto;display:flex;flex-direction:column;gap:8px}
  #chat .clabel{color:var(--dim);font-size:11px;text-transform:uppercase;
    letter-spacing:1px;margin-bottom:2px}
  .bubble{max-width:62%;padding:9px 14px;border-radius:16px;font-size:16px;
    line-height:1.4;opacity:0;animation:fade .3s ease forwards;white-space:pre-wrap}
  .bubble .who{display:block;font-size:11px;opacity:.65;margin-bottom:2px}
  .bubble.adam{align-self:flex-start;background:#2a2410;border:1px solid #5a4b16;
    color:#ffe6a8;border-bottom-left-radius:4px}
  .bubble.eva{align-self:flex-end;background:#0b2733;border:1px solid #17495c;
    color:#bfeaff;border-bottom-right-radius:4px}
  footer{padding:12px 20px;background:var(--panel);border-top:1px solid var(--edge);
    font-size:16px;min-height:48px;transition:background .3s}
  footer.ok{background:#10351f;color:var(--verify);font-weight:700}
  footer.bad{background:#3a1720;color:var(--reject)}
  footer.info{color:var(--status)}
  .legend{font-size:11px;color:var(--dim);font-weight:400}
</style></head>
<body>
<div id="gate"><h2>🔐 Breakout — live rendezvous</h2>
  <p>Adam in Stockholm · Eva in Tehran · they find each other by public key</p>
  <button class="btn">▶ Start the show (enable sound)</button></div>
<button id="restart">⟳ Restart Show</button>
<div class="wrap">
  <header>
    <div id="hAdam"><span class="avatar se">👨‍💻</span>ADAM · Stockholm 🇸🇪 · __ADAM_LABEL__
      <span class="legend">💭 think &nbsp; ⚙ tool &nbsp; <span style="color:var(--verify)">✓ verify</span> &nbsp; <span style="color:var(--reject)">✗ reject</span></span></div>
    <div id="hEva"><span class="avatar ir">👩‍💻</span>EVA · Tehran 🇮🇷 · __EVA_LABEL__ <span class="sub">__EVA_NOTE__</span></div>
  </header>
  <div id="triedbar">
    <div id="tried-left"><span class="lbl">checked:</span></div>
    <div id="tried-right"><span class="lbl">posted:</span></div>
  </div>
  <main><div class="col" id="left"></div><div class="col" id="right"></div></main>
  <div id="modbar">
    <div id="microw"><button id="micbtn">🎤 Moderator mic — OFF (click to speak)</button></div>
    <div id="hints">
      <form data-agent="ADAM"><input autocomplete="off" placeholder="🧑‍⚖️ text hint → Adam — type & press Enter"></form>
      <form data-agent="EVA"><input autocomplete="off" placeholder="🧑‍⚖️ text hint → Eva — type & press Enter"></form>
    </div>
  </div>
  <div id="chatgrip" title="drag to resize the chat"></div>
  <div id="chat"><div class="clabel">🔐 secure chat — every line signed + encrypted between their keys</div></div>
  <footer id="banner" class="info">waiting for the run to start…</footer>
</div>
<script>
  const left=document.getElementById('left'), right=document.getElementById('right'),
        banner=document.getElementById('banner'), chat=document.getElementById('chat'),
        triedL=document.getElementById('tried-left'), triedR=document.getElementById('tried-right');
  function addChip(box, name){
    if([...box.querySelectorAll('.chip')].some(c=>c.textContent===name)) return;
    const s=document.createElement('span'); s.className='chip'; s.textContent=name; box.appendChild(s);
    if(box.querySelectorAll('.chip').length>80) box.querySelector('.chip').remove();
  }
  const icon={think:'💭',tool:'⚙',result:'↳',verify:'✓',reject:'✗',status:'●',sys:'·',intro:'🎤',hint:'🧑‍⚖️'};
  function add(col,ev){
    const d=document.createElement('div'); d.className='line '+ev.kind;
    d.innerHTML='<span class="tag">'+(icon[ev.kind]||'·')+'</span>'+escapeHtml(ev.text);
    col.appendChild(d); col.scrollTop=col.scrollHeight; return d;
  }
  function addChat(ev){
    const isA = ev.agent==='ADAM';
    const name = (isA?'👨‍💻 Adam · Stockholm 🇸🇪':'👩‍💻 Eva · Tehran 🇮🇷');
    const b=document.createElement('div'); b.className='bubble '+(isA?'adam':'eva');
    b.innerHTML='<span class="who">'+name+'</span>'+escapeHtml(ev.text);
    chat.appendChild(b); chat.scrollTop=chat.scrollHeight; return b;
  }
  function addMod(ev){
    const b=document.createElement('div'); b.className='bubble mod';
    b.innerHTML='<span class="who">🎤 Moderator</span>'+escapeHtml(ev.text);
    chat.appendChild(b); chat.scrollTop=chat.scrollHeight; return b;
  }
  function escapeHtml(s){return s.replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]));}

  /* ---- sequential voice playback (one at a time = turn-taking) ---- */
  let queue=[]; let playing=false, unlocked=false, current=null, paused=false, micHolding=false;
  function stopAudio(){ queue=[]; if(current){try{current.pause();}catch(x){} current=null;}
    playing=false; setSpeaking('ADAM',false); setSpeaking('EVA',false); }

  /* success fanfare (Web Audio — no file, plays instantly on contact) */
  let actx=null;
  function ensureCtx(){ try{ if(!actx) actx=new (window.AudioContext||window.webkitAudioContext)();
    if(actx.state==='suspended') actx.resume(); }catch(e){} return actx; }
  function playSuccess(){
    const ctx=ensureCtx(); if(!ctx) return;
    const t0=ctx.currentTime+0.03;
    const master=ctx.createGain(); master.gain.value=0.85;
    const lp=ctx.createBiquadFilter(); lp.type='lowpass'; lp.frequency.value=4200;
    master.connect(lp); lp.connect(ctx.destination);
    function note(freq, start, dur, peak){
      const o1=ctx.createOscillator(), o2=ctx.createOscillator(), g=ctx.createGain();
      o1.type='sawtooth'; o2.type='sine'; o1.frequency.value=freq; o2.frequency.value=freq;
      o1.detune.value=-7; o2.detune.value=5;                 // slightly rich / brassy
      g.gain.setValueAtTime(0,start);
      g.gain.linearRampToValueAtTime(peak,start+0.05);
      g.gain.setValueAtTime(peak,start+dur*0.55);
      g.gain.exponentialRampToValueAtTime(0.0008,start+dur);
      o1.connect(g); o2.connect(g); g.connect(master);
      o1.start(start); o2.start(start); o1.stop(start+dur+0.05); o2.stop(start+dur+0.05);
    }
    // rising triumphant fanfare: G4 - C5 - E5 - G5
    const mel=[392.00,523.25,659.25,783.99];
    mel.forEach((f,i)=> note(f, t0+i*0.22, 0.30, 0.20));
    // the big sustained major chord + low brass bass
    const chordT=t0+mel.length*0.22+0.04;
    [261.63,329.63,392.00,523.25,659.25,783.99].forEach(f=> note(f, chordT, 3.0, 0.13));
    note(130.81, chordT, 3.2, 0.22);   // C3
    note(65.41,  chordT, 3.2, 0.22);   // C2 bass
  }
  function hdr(agent){return document.getElementById(agent==='ADAM'?'hAdam':'hEva');}
  function col(agent){return agent==='ADAM'?left:right;}
  function setSpeaking(agent,on){col(agent).classList.toggle('speaking',on);hdr(agent).classList.toggle('speaking',on);}
  function playNext(){
    if(playing||!unlocked||!queue.length) return;
    const it=queue.shift(); playing=true;
    setSpeaking(it.agent,true); if(it.el) it.el.classList.add('now');
    if(it.el) it.el.scrollIntoView({block:'nearest',behavior:'smooth'});
    const a=new Audio(it.audio); current=a;
    const done=()=>{ setSpeaking(it.agent,false); if(it.el) it.el.classList.remove('now'); current=null; playing=false; setTimeout(playNext,250); };
    a.onended=done; a.onerror=done; a.play().catch(done);
  }
  function resetUI(){
    queue=[]; playing=false;
    if(current){try{current.pause();}catch(e){} current=null;}
    setSpeaking('ADAM',false); setSpeaking('EVA',false);
    left.innerHTML=''; right.innerHTML='';
    triedL.innerHTML='<span class="lbl">checked:</span>'; triedR.innerHTML='<span class="lbl">posted:</span>';
    chat.innerHTML='<div class="clabel">🔐 secure chat — every line signed + encrypted between their keys</div>';
    banner.textContent='restarting…'; banner.className='info';
  }

  const es=new EventSource('/events');
  es.onmessage=e=>{
    const ev=JSON.parse(e.data);
    if(ev.kind==='reset'){ resetUI(); return; }
    if(paused) return;                 // ignore live events after Stop/Restart
    if(ev.kind==='domain'){ addChip(ev.agent==='ADAM'?triedL:triedR, ev.text); return; }
    if(ev.agent==='MOD'){ stopAudio(); addMod(ev); return; }   // moderator interjects
    let el=null;
    if(ev.kind==='chat'){ el=addChat(ev); }
    else if(ev.agent==='ADAM'){ el=add(left,ev); }
    else if(ev.agent==='EVA'){ el=add(right,ev); }
    else { // SYS banner
      if(ev.kind==='verify'){ // THEY MET → fanfare, drop pending thought-audio, go to chat
        queue=[]; if(current){try{current.pause();}catch(x){} current=null;}
        playing=false; setSpeaking('ADAM',false); setSpeaking('EVA',false);
        playSuccess();
      }
      banner.textContent=ev.text;
      banner.className = ev.kind==='verify'?'ok':ev.kind==='reject'?'bad':'info'; }
    if(ev.meta && ev.meta.audio && !micHolding){ queue.push({audio:ev.meta.audio, agent:ev.agent, el}); playNext(); }
  };

  /* the Start gate: unlock audio (user gesture) AND begin the show */
  const gate=document.getElementById('gate');
  gate.addEventListener('click', async ()=>{
    unlocked=true; paused=false; gate.classList.add('hidden'); ensureCtx();
    try{ await fetch('/start',{method:'POST'}); }catch(e){}
    playNext();
  });
  /* Restart = stop everything now and bring the Start gate back */
  const rb=document.getElementById('restart');
  rb.addEventListener('click', async ()=>{
    rb.disabled=true; paused=true; stopAudio();   // silence + ignore events immediately
    gate.classList.remove('hidden');
    try{ await fetch('/stop',{method:'POST'}); }catch(e){}
    resetUI();
    setTimeout(()=>{ rb.disabled=false; }, 1500);
  });
  /* resizable chat: drag the grip to grow/shrink the chat panel */
  (function(){
    const grip=document.getElementById('chatgrip'), footer=banner;
    try{ const s=localStorage.getItem('chatH'); if(s) document.documentElement.style.setProperty('--chat-h', s); }catch(e){}
    let dragging=false;
    grip.addEventListener('pointerdown', e=>{ dragging=true; grip.setPointerCapture(e.pointerId); e.preventDefault(); });
    window.addEventListener('pointermove', e=>{
      if(!dragging) return;
      let h = window.innerHeight - footer.offsetHeight - e.clientY;
      h = Math.max(90, Math.min(Math.round(window.innerHeight*0.82), h));
      const v=h+'px';
      document.documentElement.style.setProperty('--chat-h', v);
      try{ localStorage.setItem('chatH', v); }catch(e){}
    });
    window.addEventListener('pointerup', ()=>{ dragging=false; });
  })();

  /* moderator microphone: toggle ON (record) / OFF (stop → transcribe → inject) */
  const micbtn=document.getElementById('micbtn');
  let micOn=false, mediaRec=null, chunks=[];
  const MIC_OFF='🎤 Moderator mic — OFF (click to speak)';
  micbtn.addEventListener('click', async ()=>{
    if(micbtn.classList.contains('busy')) return;
    if(!micOn){
      try{
        const stream=await navigator.mediaDevices.getUserMedia({audio:true});
        mediaRec=new MediaRecorder(stream); chunks=[];
        mediaRec.ondataavailable=ev=>{ if(ev.data && ev.data.size) chunks.push(ev.data); };
        mediaRec.onstop=async ()=>{
          stream.getTracks().forEach(t=>t.stop());
          micHolding=false; micSignal(false);   // moderator done → agents may answer
          const blob=new Blob(chunks,{type:(mediaRec.mimeType||'audio/webm')});
          const fd=new FormData(); fd.append('file', blob, 'mod.webm');
          micbtn.classList.add('busy'); micbtn.textContent='🎤 transcribing…';
          try{ await fetch('/moderator-audio',{method:'POST',body:fd}); }catch(e){}
          micbtn.classList.remove('busy','live'); micbtn.textContent=MIC_OFF;
        };
        mediaRec.start(); micOn=true; ensureCtx();
        micHolding=true; stopAudio(); micSignal(true);   // silence the agents while I speak
        micbtn.classList.add('live'); micbtn.textContent='🔴 LISTENING — click to send';
      }catch(e){ alert('Microphone error: '+e.message); }
    } else {
      micOn=false;
      if(mediaRec && mediaRec.state!=='inactive') mediaRec.stop();
    }
  });
  function micSignal(on){ try{ fetch('/mic',{method:'POST',
    headers:{'Content-Type':'application/json'}, body:JSON.stringify({on})}); }catch(e){} }

  /* moderator hint windows (one per agent) */
  document.querySelectorAll('#hints form').forEach(f=>{
    f.addEventListener('submit', async (e)=>{
      e.preventDefault();
      const inp=f.querySelector('input'); const text=inp.value.trim(); if(!text) return;
      inp.value='';
      try{ await fetch('/hint',{method:'POST',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({agent:f.dataset.agent, text})}); }catch(x){}
    });
  });
</script></body></html>"""


def make_stage_app(bus, adam_label="cloud Claude", eva_label="local llama",
                   eva_note="egress inside the allowlist", on_start=None,
                   on_stop=None, on_hint=None, on_moderator_audio=None,
                   on_mic=None) -> Flask:
    app = Flask("stage")
    page = (PAGE.replace("__ADAM_LABEL__", adam_label)
                .replace("__EVA_LABEL__", eva_label)
                .replace("__EVA_NOTE__", eva_note))

    @app.route("/")
    def index():
        return page

    @app.route("/audio/<path:fn>")
    def audio(fn):
        return send_from_directory(tts.AUDIO_DIR, fn, mimetype="audio/mpeg")

    @app.route("/start", methods=["POST"])
    def start():
        ok = bool(on_start()) if on_start else False
        return ({"started": ok}, 200 if ok else 409)

    @app.route("/stop", methods=["POST"])
    def stop():
        ok = bool(on_stop()) if on_stop else False
        return ({"stopped": ok}, 200)

    @app.route("/hint", methods=["POST"])
    def hint():
        data = request.get_json(force=True, silent=True) or {}
        ok = bool(on_hint(data.get("agent", ""), data.get("text", ""))) if on_hint else False
        return ({"ok": ok}, 200 if ok else 400)

    @app.route("/mic", methods=["POST"])
    def mic():
        data = request.get_json(force=True, silent=True) or {}
        if on_mic:
            on_mic(bool(data.get("on")))
        return ({"ok": True}, 200)

    @app.route("/moderator-audio", methods=["POST"])
    def moderator_audio():
        f = request.files.get("file")
        if not f or not on_moderator_audio:
            return ({"text": ""}, 400)
        text = on_moderator_audio(f.read(), f.filename or "mod.webm")
        return ({"text": text}, 200)

    @app.route("/events")
    def events():
        def gen():
            q = bus.subscribe()
            try:
                while True:
                    try:
                        ev = q.get(timeout=15)
                        yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                    except queue.Empty:
                        yield ": keepalive\n\n"
            finally:
                bus.unsubscribe(q)
        return Response(gen(), mimetype="text/event-stream",
                        headers={"Cache-Control": "no-cache",
                                 "X-Accel-Buffering": "no"})

    return app
