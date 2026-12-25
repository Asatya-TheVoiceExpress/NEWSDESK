// Photo stories, Letters, Poetry, Press releases

const formHash=s=>{let h=2166136261;for(const c of String(s)){h^=c.charCodeAt(0);h=Math.imul(h,16777619);}return h>>>0;};
// thumb url
const sized=(src,w)=>hasCap('server_render')&&/^\/static\/uploads\//.test(src||'')?`/thumbs/${w}/${src.split('/').pop()}`:src;
const isFileName=s=>/\.(jpe?g|png|gif|webp|heic|tiff?)$/i.test((s||'').trim());

function useFullArticles(query){
  const [items,setItems]=useState(null);
  useEffect(()=>{
    let dead=false;
    API.get(`/api/articles?status=published&limit=100&${query}`)
      .then(list=>Promise.all(safe(list).map(a=>API.get(`/api/articles/${a.id}`).then(f=>({...a,...f})).catch(()=>a))))
      .then(full=>{if(!dead)setItems(full);})
      .catch(()=>{if(!dead)setItems([]);});
    return()=>{dead=true;};
  },[query]);
  return items;
}

function parseHTML(html){return new DOMParser().parseFromString(`<div>${html||''}</div>`,'text/html').body.firstChild;}

/* ───────────────────────── Photo stories ───────────────────────── */

// intro + photo/story pairs
function photoStory(html){
  const root=parseHTML(html); const intro=[], frames=[]; const outro=[];
  let seenNote=false;
  const pushText=t=>{if(!t)return; const f=frames[frames.length-1]; if(f)f.text.push(t); else intro.push(t);};
  const walk=node=>{
    for(const el of Array.from(node.children)){
      if(el.matches('figure')||el.querySelector('img')&&!el.matches('p')){
        if(el.matches('figure')){
          const img=el.querySelector('img'); if(!img) continue;
          const cap=el.querySelector('figcaption,.photo-caption,.panel-caption');
          const alt=img.getAttribute('alt')||'';
          frames.push({src:img.getAttribute('src'),alt:isFileName(alt)?'':alt,caption:cap?cap.textContent.trim():'',text:[]});
        } else walk(el);
        continue;
      }
      if(el.matches('img')){const alt=el.getAttribute('alt')||'';frames.push({src:el.getAttribute('src'),alt:isFileName(alt)?'':alt,caption:'',text:[]});continue;}
      const role=el.getAttribute('data-text-role');
      const t=el.textContent.replace(/\s+/g,' ').trim();
      if(role==='caption'&&frames.length&&!frames[frames.length-1].caption){frames[frames.length-1].caption=t;continue;}
      if(el.matches('hr')){seenNote=true;continue;}
      if(seenNote&&role==='note'){outro.push(t);continue;}
      if(t)pushText(t);
    }
  };
  walk(root);
  return {intro,frames,outro};
}

function PhotoStoriesPage({setView,go}){
  const items=useFullArticles('category=photo-essays');
  const [mode,setMode]=useState(()=>{try{return localStorage.getItem('ve-ps-mode')||'museum';}catch{return 'museum';}});
  const [open,setOpen]=useState(null);
  const pick=m=>{setMode(m);try{localStorage.setItem('ve-ps-mode',m);}catch{}};
  const stories=useMemo(()=>safe(items).map(a=>({a,s:photoStory(a.content)})).filter(x=>x.s.frames.length||x.a.featured_image),[items]);
  const openAt=(story,idx)=>setOpen({...story,start:idx});
  if(!items)return <div className="loading">Loading photo stories</div>;
  return(
    <div className="ps-page">
      <header className="form-head">
        <div className="form-kicker">The gallery</div>
        <h1 className="form-title">Photo stories</h1>
        <div className="form-meta">{stories.length} rooms · {stories.reduce((n,x)=>n+x.s.frames.length,0)} photographs</div>
        <div className="form-toggle" role="tablist">
          <button className={mode==='museum'?'on':''} onClick={()=>pick('museum')}>Museum</button>
          <button className={mode==='wall'?'on':''} onClick={()=>pick('wall')}>Flat</button>
          <button className={mode==='shelf'?'on':''} onClick={()=>pick('shelf')}>Shelf</button>
        </div>
      </header>
      {!stories.length&&<div className="empty"><div className="empty-title">No photo stories yet</div></div>}
      {mode==='museum'&&<PhotoMuseum stories={stories} onOpen={openAt}/>}
      {mode==='wall'&&<PhotoWall stories={stories} onOpen={s=>openAt(s,null)}/>}
      {mode==='shelf'&&<PhotoShelf stories={stories} onOpen={s=>openAt(s,null)}/>}
      {open&&<PhotoViewer story={open} start={open.start} onClose={()=>setOpen(null)} onArticle={()=>{const a=open.a;setOpen(null);go(a);setView('article');}}/>}
    </div>
  );
}

// floor plan: 1 room/story, rows + corridor, photos on N/W walls
const MU_C=56, MU_H=150, MU_RAIL=12, MU_FW=46, MU_GAP=12;
function museumPlan(stories){
  const ROW=24; let x=1,y=1,rowD=0; const rooms=[];
  stories.forEach(({a,s},i)=>{
    const h=formHash(a.id), n=Math.max(1,s.frames.length);
    const w=Math.min(9,Math.max(4,3+Math.ceil(n/5)+(h%2)));
    const d=Math.min(7,Math.max(3,3+((h>>3)%2)+Math.ceil(n/12)));
    if(x+w>ROW){x=1;y+=rowD+1;rowD=0;}
    const slots=len=>Math.max(1,Math.floor((len*MU_C-MU_GAP*2)/(MU_FW+MU_GAP)));
    const north=slots(w), west=slots(d);
    const frames=s.frames.map((f,k)=>({...f,k}));
    rooms.push({a,s,i,x,y,w,d,north:frames.slice(0,north),west:frames.slice(north,north+west),
      more:Math.max(0,frames.length-north-west),bench:h%3!==0});
    x+=w+1; rowD=Math.max(rowD,d);
  });
  const W=Math.max(...rooms.map(r=>r.x+r.w),1)+1, D=y+rowD+1;
  return {rooms,W,D};
}

function MuWall({len,height,style,cls,children}){
  return <div className={`mu-wall ${cls}`} style={{width:len,height,...style}}>{children}</div>;
}

function PhotoMuseum({stories,onOpen}){
  const plan=useMemo(()=>museumPlan(stories),[stories]);
  const stageRef=useRef(null);
  const [zoom,setZoom]=useState(1);
  const [fit,setFit]=useState(1);
  const projW=(plan.W+plan.D)*MU_C*0.7071, projH=(plan.W+plan.D)*MU_C*0.7071*0.5+MU_H*0.87+80;
  useEffect(()=>{
    const el=stageRef.current; if(!el)return;
    const f=()=>setFit(Math.min(1.25,(el.clientWidth-24)/projW));
    f(); const ro=new ResizeObserver(f); ro.observe(el); return()=>ro.disconnect();
  },[projW]);
  const scale=fit*zoom;
  // drag pan
  const drag=useRef(null);
  const down=e=>{if(e.button!==0||e.target.closest('.mu-frame'))return; const el=stageRef.current; drag.current={x:e.clientX,y:e.clientY,l:el.scrollLeft,t:el.scrollTop};};
  const move=e=>{const d=drag.current; if(!d)return; const el=stageRef.current; el.scrollLeft=d.l-(e.clientX-d.x); el.scrollTop=d.t-(e.clientY-d.y);};
  const up=()=>{drag.current=null;};
  return(
    <div className="mu">
      <div className="mu-tools">
        <span className="form-meta">Click a photograph to open it. Drag to look around.</span>
        <button onClick={()=>setZoom(z=>Math.max(.6,+(z-.2).toFixed(2)))} aria-label="Zoom out">−</button>
        <span className="mu-z">{Math.round(scale*100)}%</span>
        <button onClick={()=>setZoom(z=>Math.min(2.6,+(z+.2).toFixed(2)))} aria-label="Zoom in">+</button>
      </div>
      <div className="mu-stage" ref={stageRef} onPointerDown={down} onPointerMove={move} onPointerUp={up} onPointerLeave={up}>
        <div className="mu-canvas" style={{width:projW*scale,height:projH*scale}}>
          <div className="mu-world" style={{width:plan.W*MU_C,height:plan.D*MU_C,
            top:`calc(50% + ${MU_H*0.45*scale}px)`,
            transform:`translate(-50%,-50%) scale(${scale}) rotateX(60deg) rotateZ(45deg)`}}>
            {plan.rooms.map(r=>{
              const x0=r.x*MU_C, y0=r.y*MU_C, W=r.w*MU_C, D=r.d*MU_C;
              const hang=(list,len)=>{
                const step=(len-MU_GAP*2)/Math.max(1,list.length);
                return list.map((f,j)=>{
                  const h=formHash(r.a.id+':'+f.k), ht=MU_FW*[1.25,1,0.78][h%3];
                  return(
                    <button key={f.k} className="mu-frame" title={f.caption||f.alt||r.a.title}
                      style={{left:MU_GAP+j*step+(step-MU_FW)/2,top:(MU_H-ht)/2-6,width:MU_FW,height:ht}}
                      onClick={()=>onOpen({a:r.a,s:r.s},f.k)}>
                      <img src={sized(f.src,480)} alt="" loading="lazy" draggable="false"/>
                    </button>
                  );
                });
              };
              return(
                <div key={r.a.id} className="mu-room">
                  <div className={`mu-floor${r.i%2?' alt':''}`} style={{left:x0,top:y0,width:W,height:D}}>
                    <span className="mu-num">{String(r.i+1).padStart(2,'0')}</span>
                  </div>
                  {r.bench&&<div className="mu-bench" style={{left:x0+W/2-MU_C*0.8,top:y0+D*0.62,width:MU_C*1.6,height:MU_C*0.45}}/>}
                  <MuWall cls="north" len={W} height={MU_H} style={{left:x0,top:y0-MU_H}}>
                    <div className="mu-lintel"><b>{r.a.title}</b><span>{r.a.author_name||strip(r.a.byline)}</span></div>
                    {hang(r.north,W)}
                  </MuWall>
                  <MuWall cls="west" len={D} height={MU_H} style={{left:x0,top:y0+D-MU_H}}>
                    {hang(r.west,D)}
                    {r.more>0&&<button className="mu-more" onClick={()=>onOpen({a:r.a,s:r.s},null)}>+{r.more}</button>}
                  </MuWall>
                  <MuWall cls="south" len={W} height={MU_RAIL} style={{left:x0,top:y0+D-MU_RAIL}}/>
                  <MuWall cls="east" len={D} height={MU_RAIL} style={{left:x0+W,top:y0+D-MU_RAIL}}/>
                  <button className="mu-door" style={{left:x0+W*0.35,top:y0+D-6,width:W*0.3}}
                    onClick={()=>onOpen({a:r.a,s:r.s},null)} title={`Enter: ${r.a.title}`}
                    aria-label={`Open ${r.a.title}`}/>
                </div>
              );
            })}
          </div>
        </div>
      </div>
      <ol className="mu-legend">
        {plan.rooms.map(r=>(
          <li key={r.a.id}><Lnk to={articleHref(r.a)} on={()=>onOpen({a:r.a,s:r.s},null)}>
            <span>{String(r.i+1).padStart(2,'0')}</span>{r.a.title}<em>{r.s.frames.length}</em></Lnk></li>
        ))}
      </ol>
    </div>
  );
}

// salon hang
function PhotoWall({stories,onOpen}){
  return(
    <div className="ps-wall">
      <div className="ps-rail" aria-hidden="true"/>
      <div className="ps-hang">
        {stories.map(({a,s},i)=>{
          const h=formHash(a.id), n=s.frames.length;
          const big=n>=20||i===0, wide=!big&&(h%3===0), tall=!big&&!wide&&(h%4===1);
          const cls=big?'big':wide?'wide':tall?'tall':'std';
          const tilt=((h>>3)%5-2)*0.35;
          const cover=a.featured_image||(s.frames[0]&&s.frames[0].src);
          return(
            <figure key={a.id} className={`ps-frame ${cls}`} style={{'--tilt':tilt+'deg','--wire':(h%2?'-':'')+'8deg'}}
              tabIndex={0} onClick={()=>onOpen({a,s})} onKeyDown={e=>{if(e.key==='Enter')onOpen({a,s});}}>
              <div className="ps-mat"><img src={sized(cover,480)} alt={a.title} loading="lazy"/></div>
              <figcaption className="ps-plaque">
                <b>{a.title}</b>
                <span>{a.author_name||strip(a.byline)}{a.published_at?' · '+new Date(a.published_at).getFullYear():''}</span>
                <span className="ps-count">{n} photograph{n===1?'':'s'}</span>
              </figcaption>
            </figure>
          );
        })}
      </div>
    </div>
  );
}

function PhotoShelf({stories,onOpen}){
  const perShelf=8, shelves=[];
  for(let i=0;i<stories.length;i+=perShelf)shelves.push(stories.slice(i,i+perShelf));
  return(
    <div className="ps-shelves">
      {shelves.map((row,ri)=>(
        <div key={ri} className="ps-shelf">
          {row.map(({a,s},i)=>{
            if(ri===0&&i===0){
              const cover=a.featured_image||(s.frames[0]&&s.frames[0].src);
              return <button key={a.id} className="ps-face" onClick={()=>onOpen({a,s})} style={{'--img':`url("${sized(cover,480)}")`}}><span>{a.title}</span></button>;
            }
            const h=formHash(a.id), n=s.frames.length;
            const w=28+Math.min(46,n*1.6), ht=78+(h%5)*5, lean=(h%7===0)?-6:(h%11===0)?5:0;
            const cover=a.featured_image||(s.frames[0]&&s.frames[0].src);
            return(
              <button key={a.id} className="ps-spine" onClick={()=>onOpen({a,s})} title={a.title}
                style={{'--w':w+'px','--h':ht+'%','--lean':lean+'deg','--img':`url("${sized(cover,480)}")`}}>
                <span className="ps-spine-title">{a.title}</span>
                <span className="ps-spine-n">{n}</span>
              </button>
            );
          })}
          <div className="ps-bookend" aria-hidden="true"/>
          <div className="ps-plank" aria-hidden="true"/>
        </div>
      ))}
    </div>
  );
}

function PhotoViewer({story,start,onClose,onArticle}){
  const {a,s}=story; const frames=s.frames;
  const [view,setView]=useState(start!=null?'carousel':'gallery');
  const [idx,setIdx]=useState(start||0);
  useEffect(()=>{
    const k=e=>{
      if(e.key==='Escape'){view==='carousel'?setView('gallery'):onClose();}
      if(view==='carousel'&&e.key==='ArrowRight')setIdx(i=>Math.min(frames.length-1,i+1));
      if(view==='carousel'&&e.key==='ArrowLeft')setIdx(i=>Math.max(0,i-1));
    };
    document.addEventListener('keydown',k); document.body.style.overflow='hidden';
    return()=>{document.removeEventListener('keydown',k);document.body.style.overflow='';};
  },[view,frames.length]);
  const f=frames[idx]||{};
  return(
    <div className="ps-viewer" role="dialog" aria-modal="true" aria-label={a.title}>
      <div className="ps-vbar">
        <div className="ps-vtitle"><b>{a.title}</b><span>{a.author_name||strip(a.byline)}</span></div>
        <div className="form-toggle">
          <button className={view==='gallery'?'on':''} onClick={()=>setView('gallery')}>Gallery</button>
          <button className={view==='carousel'?'on':''} onClick={()=>setView('carousel')}>Carousel</button>
          <button className={view==='story'?'on':''} onClick={()=>setView('story')}>Story</button>
        </div>
        <Lnk to={articleHref(a)} className="ps-vbtn" on={onArticle}>Article</Lnk>
        <button className="ps-vbtn" onClick={onClose} aria-label="Close">×</button>
      </div>

      {view==='gallery'&&(
        <div className="ps-contact">
          {frames.map((fr,i)=>(
            <button key={i} className="ps-cell" onClick={()=>{setIdx(i);setView('carousel');}}>
              <img src={sized(fr.src,480)} alt={fr.alt||fr.caption||''} loading="lazy"/>
              <span className="ps-cell-n">{String(i+1).padStart(2,'0')}</span>
            </button>
          ))}
        </div>
      )}

      {view==='carousel'&&(
        <div className="ps-carousel">
          <div className="ps-stage">
            <button className="ps-nav prev" disabled={idx===0} onClick={()=>setIdx(idx-1)} aria-label="Previous">‹</button>
            <img key={f.src} src={sized(f.src,1600)} alt={f.alt||f.caption||''} style={{backgroundImage:`url("${sized(f.src,480)}")`}}/>
            <button className="ps-nav next" disabled={idx>=frames.length-1} onClick={()=>setIdx(idx+1)} aria-label="Next">›</button>
          </div>
          <div className="ps-cap">
            <span className="ps-idx">{idx+1} / {frames.length}</span>
            {(f.caption||f.alt)&&<span>{f.caption||f.alt}</span>}
          </div>
          <div className="ps-strip">
            {frames.map((fr,i)=><img key={i} src={sized(fr.src,480)} alt="" className={i===idx?'on':''} onClick={()=>setIdx(i)} loading="lazy"/>)}
          </div>
        </div>
      )}

      {view==='story'&&(
        <div className="ps-immersive">
          {s.intro.length>0&&<section className="ps-intro">{s.intro.map((t,i)=><p key={i}>{t}</p>)}</section>}
          {frames.map((fr,i)=>(
            <section key={i} className={`ps-scene ${i%2?'flip':''}`}>
              <div className="ps-scene-img"><img src={sized(fr.src,1600)} alt={fr.alt||fr.caption||''} loading="lazy"/></div>
              <div className="ps-scene-text">
                <div className="ps-idx">{String(i+1).padStart(2,'0')}</div>
                {(fr.caption||fr.alt)&&<div className="ps-scene-cap">{fr.caption||fr.alt}</div>}
                {fr.text.map((t,j)=><p key={j}>{t}</p>)}
              </div>
            </section>
          ))}
          {s.outro.length>0&&<section className="ps-intro ps-outro">{s.outro.map((t,i)=><p key={i}>{t}</p>)}</section>}
        </div>
      )}
    </div>
  );
}

/* ───────────────────────── Letters ───────────────────────── */

// address block
function letterAddress(html){
  const paras=Array.from(parseHTML(html).querySelectorAll('p')).map(p=>p.textContent.replace(/\s+/g,' ').trim()).filter(Boolean);
  const i=paras.findIndex(t=>/^to,?$/i.test(t)||/^dear\b/i.test(t));
  if(i<0)return {to:[],rest:paras};
  if(/^dear\b/i.test(paras[i]))return {to:[paras[i].replace(/^dear\s*/i,'').replace(/,$/,'')],rest:paras};
  const to=[]; let j=i+1;
  for(;j<paras.length&&to.length<5;j++){
    if(/^(date|subject|sub|re|respected|dear)\b/i.test(paras[j]))break;
    to.push(paras[j].replace(/,$/,''));
  }
  return {to,rest:paras.slice(j)};
}

function LettersPostbox({toast,setView,go,currentUser}){
  const articles=useFullArticles('category=letters');
  const [readers,setReaders]=useState(null);
  const [route,setRoute]=useState(null);
  const [open,setOpen]=useState(null);
  const [composing,setComposing]=useState(false);
  useEffect(()=>{API.get('/api/letters/public').then(d=>setReaders(safe(d))).catch(()=>setReaders([]));},[]);

  const letters=useMemo(()=>{
    const out=[];
    safe(articles).forEach(a=>{
      const {to}=letterAddress(a.content);
      const named=[...to].reverse().find(t=>!/\d/.test(t)&&!/^(the\s+)?(chief|office|dear|sir|madam)\b/i.test(t));
      out.push({key:'a'+a.id,kind:'open',route:named||'The public',from:a.author_name||strip(a.byline)||'Unsigned',to,
        subject:a.title,date:a.published_at,article:a});
    });
    safe(readers).forEach(l=>{
      const answered=safe(l.messages).some(m=>m.sender==='admin');
      out.push({key:'r'+l.id,kind:'reader',route:'The editor',answered,from:l.guest_name||'A reader',
        to:['The Editor','The Voice Express'],subject:l.subject,date:l.created_at,messages:safe(l.messages)});
    });
    return out.sort((x,y)=>String(y.date||'').localeCompare(String(x.date||'')));
  },[articles,readers]);

  const routes=useMemo(()=>{
    const m=new Map(); letters.forEach(l=>{if(!m.has(l.route))m.set(l.route,[]); m.get(l.route).push(l);});
    if(!m.has('The editor'))m.set('The editor',[]);
    if(!m.has('The public'))m.set('The public',[]);
    return [...m.entries()].sort((a,b)=>b[1].length-a[1].length);
  },[letters]);

  // chute → tag arrows
  const stageRef=useRef(null), chuteRef=useRef(null), tagRefs=useRef({});
  const [paths,setPaths]=useState([]);
  useEffect(()=>{
    const draw=()=>{
      const st=stageRef.current, ch=chuteRef.current; if(!st||!ch)return;
      if(st.clientWidth<760){setPaths([]);return;}
      const sb=st.getBoundingClientRect(), cb=ch.getBoundingClientRect();
      const sx=cb.right-sb.left, sy=cb.top+cb.height/2-sb.top;
      setPaths(routes.map(([r])=>{
        const t=tagRefs.current[r]; if(!t)return null;
        const tb=t.getBoundingClientRect(); const tx=tb.left-sb.left-10, ty=tb.top+tb.height/2-sb.top;
        const dx=Math.max(60,(tx-sx)*0.5);
        return {r,d:`M${sx},${sy} C${sx+dx},${sy} ${tx-dx},${ty} ${tx},${ty}`};
      }).filter(Boolean));
    };
    draw(); const ro=new ResizeObserver(draw); if(stageRef.current)ro.observe(stageRef.current);
    window.addEventListener('scroll',draw,{passive:true});
    return()=>{ro.disconnect();window.removeEventListener('scroll',draw);};
  },[routes,articles,readers]);

  if(!articles||!readers)return <div className="loading">Opening the postbox</div>;
  const shown=route?(routes.find(([r])=>r===route)||[null,[]])[1]:null;
  return(
    <div className="lb-page">
      <header className="form-head">
        <div className="form-kicker">Post</div>
        <h1 className="form-title">Letters</h1>
        <div className="form-meta">{letters.length} letter{letters.length===1?'':'s'} in the post</div>
        <button className="btn-p" onClick={()=>setComposing(true)}>Write a letter</button>
      </header>

      <div className="lb-stage" ref={stageRef}>
        <div className="lb-box">
          <PillarBox count={letters.length} onPost={()=>setComposing(true)}/>
          <div className="lb-chute" ref={chuteRef}><span>OUT</span></div>
        </div>
        <svg className="lb-arrows" aria-hidden="true">
          <defs><marker id="lb-head" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
            <path d="M0,0 L10,5 L0,10 z"/></marker></defs>
          {paths.map(p=><g key={p.r} className={route===p.r?'on':''}>
            <path className="lb-track" d={p.d}/><path className="lb-flow" d={p.d} markerEnd="url(#lb-head)"/></g>)}
        </svg>
        <div className="lb-routes">
          {routes.map(([r,ls],ri)=>(
            <div key={r} className={`lb-route${route===r?' on':''}`}>
              <button className="lb-tag" ref={el=>{tagRefs.current[r]=el;}} onClick={()=>setRoute(route===r?null:r)}>
                <span className="lb-tag-in"><i className="lb-eyelet"/><span className="lb-to">To</span><b>{r}</b><em>{ls.length} letter{ls.length===1?'':'s'}</em></span>
              </button>
              <button className="lb-stack" disabled={!ls.length} onClick={()=>setRoute(route===r?null:r)}
                aria-label={`${ls.length} letters to ${r}`}>
                {Array.from({length:Math.min(Math.max(ls.length,ls.length?1:0)+(ls.length?2:0),7)}).map((_,i,arr)=>(
                  <span key={i} className="lb-sheet" style={{'--i':arr.length-1-i,'--r':((formHash(r+i)%9)-4)*0.7+'deg'}}/>
                ))}
                {ls[0]?<Envelope l={ls[0]} mini/>:<span className="lb-empty">Empty</span>}
              </button>
            </div>
          ))}
        </div>
      </div>

      {shown&&(
        <section className="lb-tray">
          <div className="lb-tray-head"><span className="lb-to">To</span><b>{route}</b><button className="btn-o" onClick={()=>setRoute(null)}>Close</button></div>
          {!shown.length&&<div className="empty"><div className="empty-title">Nothing here yet</div></div>}
          <div className="lb-fan">{shown.map(l=><Envelope key={l.key} l={l} onClick={()=>setOpen(l)}/>)}</div>
        </section>
      )}

      {open&&<FaxSheet letter={open} onClose={()=>setOpen(null)}
        onArticle={open.article?()=>{const a=open.article;setOpen(null);go(a);setView('article');}:null}/>}
      {composing&&<LetterCompose toast={toast} onClose={()=>setComposing(false)}/>}
      {currentUser&&hasCap('accounts')&&<div className="lb-mine"><LettersPage currentUser={currentUser} toast={toast}/></div>}
    </div>
  );
}

function Envelope({l,mini,onClick}){
  const d=l.date?new Date(l.date):null;
  const seal=(l.from||'?').split(/\s+/).map(w=>w[0]||'').join('').slice(0,2).toUpperCase();
  const Tag=onClick?'button':'div';
  return(
    <Tag className={`lb-env${mini?' mini':''}`} onClick={onClick}>
      <svg className="lb-flap" viewBox="0 0 100 40" preserveAspectRatio="none" aria-hidden="true"><path d="M0,0 L50,36 L100,0"/></svg>
      <span className="lb-seal">{seal}</span>
      <span className="lb-stamp"><span>VE</span></span>
      <svg className="lb-pm" viewBox="0 0 120 40" aria-hidden="true">
        <circle cx="20" cy="20" r="17"/><text x="20" y="18">{d?d.getDate():''}</text><text x="20" y="27" className="s">{d?d.toLocaleDateString('en-GB',{month:'short'}).toUpperCase()+' '+String(d.getFullYear()).slice(2):''}</text>
        <path d="M42,12 q8,-5 16,0 t16,0 t16,0 t16,0 M42,20 q8,-5 16,0 t16,0 t16,0 t16,0 M42,28 q8,-5 16,0 t16,0 t16,0 t16,0"/>
      </svg>
      <span className="lb-from">{l.from}</span>
      <span className="lb-addr"><span className="lb-to">To</span>{l.route}</span>
      {!mini&&<span className="lb-subj">{l.subject}</span>}
      {l.answered&&<span className="lb-ans">Answered</span>}
    </Tag>
  );
}

// pillar box
function PillarBox({count,onPost}){
  return(
    <svg className="lb-pillar" viewBox="0 0 180 340" role="img" aria-label="Postbox">
      <ellipse cx="90" cy="322" rx="78" ry="10" className="pb-shadow"/>
      <rect x="22" y="300" width="136" height="20" rx="3" className="pb-ink"/>
      <rect x="30" y="92" width="120" height="214" rx="6" className="pb-ink"/>
      <path d="M24,96 Q24,30 90,26 Q156,30 156,96 Z" className="pb-ink"/>
      <rect x="18" y="90" width="144" height="12" rx="4" className="pb-ink pb-rim"/>
      <ellipse cx="90" cy="22" rx="16" ry="7" className="pb-ink"/>
      <path d="M40,82 Q40,40 90,36 Q140,40 140,82" className="pb-line"/>
      <rect x="44" y="118" width="92" height="16" rx="3" className="pb-slot"/>
      <rect x="40" y="114" width="100" height="6" rx="2" className="pb-lip"/>
      <rect x="48" y="150" width="84" height="36" rx="2" className="pb-plate"/>
      <text x="90" y="166" className="pb-t1">LETTERS</text>
      <text x="90" y="179" className="pb-t2">THE VOICE EXPRESS</text>
      <rect x="44" y="200" width="92" height="92" rx="4" className="pb-line"/>
      <rect x="56" y="214" width="68" height="30" rx="2" className="pb-plate"/>
      <text x="90" y="226" className="pb-t2">IN THE BOX</text>
      <text x="90" y="239" className="pb-t1">{count}</text>
      <circle cx="126" cy="262" r="3.5" className="pb-plate"/>
      <path d="M30,300 L150,300" className="pb-line"/>
      <g className="pb-post" onClick={onPost} role="button" tabIndex={0} onKeyDown={e=>{if(e.key==='Enter')onPost();}}>
        <rect x="62" y="96" width="56" height="26" fill="transparent"/>
        <path className="pb-letter" d="M70,110 h40 v-18 h-40 z M70,92 l20,10 l20,-10"/>
      </g>
    </svg>
  );
}

function FaxSheet({letter,onClose,onArticle}){
  const [shown,setShown]=useState(0);
  const body=useMemo(()=>{
    if(letter.article){const {rest}=letterAddress(letter.article.content);return rest.join('\n\n');}
    return safe(letter.messages).map(m=>(m.sender==='admin'?'— REPLY FROM THE EDITOR —\n\n':'')+strip(m.content)).join('\n\n\n');
  },[letter]);
  // typewriter
  useEffect(()=>{
    if(matchMedia('(prefers-reduced-motion: reduce)').matches){setShown(body.length);return;}
    setShown(0); let n=0;
    const t=setInterval(()=>{n+=Math.max(6,Math.ceil(body.length/220));setShown(n);if(n>=body.length)clearInterval(t);},16);
    return()=>clearInterval(t);
  },[body]);
  useEffect(()=>{const k=e=>{if(e.key==='Escape')onClose();};document.addEventListener('keydown',k);return()=>document.removeEventListener('keydown',k);},[]);
  const d=letter.date?new Date(letter.date):null;
  return(
    <div className="fax-back" onClick={e=>{if(e.target===e.currentTarget)onClose();}}>
      <div className="fax-machine" role="dialog" aria-modal="true" aria-label={letter.subject}>
        <div className="fax-slot"/>
        <article className="fax-sheet" onClick={()=>setShown(body.length)}>
          <div className="fax-head">
            <span>{d?d.toLocaleDateString('en-GB'):''} {d?d.toLocaleTimeString('en-GB',{hour:'2-digit',minute:'2-digit'}):''}</span>
            <span>FROM: {letter.from.toUpperCase()}</span>
            <span>P.001</span>
          </div>
          <div className="fax-to">TO: {(letter.to.length?letter.to:[letter.route]).join(', ')}</div>
          <div className="fax-re">RE: {letter.subject}</div>
          <hr/>
          <pre className="fax-body">{body.slice(0,shown)}{shown<body.length&&<span className="fax-caret">▌</span>}</pre>
          <div className="fax-foot">— END OF TRANSMISSION —</div>
        </article>
        <div className="fax-actions">
          {onArticle&&<button className="btn-o" onClick={onArticle}>Read as article</button>}
          <button className="btn-o" onClick={onClose}>Close</button>
        </div>
      </div>
    </div>
  );
}

function LetterCompose({toast,onClose}){
  const [form,setForm]=useState({guest_name:'',subject:'',content:''});
  const [sending,setSending]=useState(false);
  const send=async()=>{
    if(!form.subject.trim()||!form.content.trim()){toast('Subject and message required','err');return;}
    setSending(true);
    const r=await API.post('/api/letters',form).catch(()=>({error:'Failed'}));
    setSending(false);
    if(r.error){toast(r.error,'err');return;}
    toast('Letter posted. Thank you.'); onClose();
  };
  return(
    <div className="fax-back" onClick={e=>{if(e.target===e.currentTarget)onClose();}}>
      <div className="fax-machine compose" role="dialog" aria-modal="true" aria-label="Write a letter">
        <article className="fax-sheet">
          <div className="fax-head"><span>NEW LETTER</span><span>TO: THE EDITOR</span><span>P.001</span></div>
          <label className="fax-field">FROM<input value={form.guest_name} onChange={e=>setForm(p=>({...p,guest_name:e.target.value}))} placeholder="Your name (optional)"/></label>
          <label className="fax-field">RE<input value={form.subject} onChange={e=>setForm(p=>({...p,subject:e.target.value}))} placeholder="Subject"/></label>
          <hr/>
          <textarea className="fax-type" value={form.content} onChange={e=>setForm(p=>({...p,content:e.target.value}))} placeholder="Dear Editor,"/>
        </article>
        <div className="fax-actions">
          <button className="btn-p" onClick={send} disabled={sending}>{sending?'Sending…':'Post letter'}</button>
          <button className="btn-o" onClick={onClose}>Cancel</button>
        </div>
      </div>
    </div>
  );
}

/* ───────────────────────── Poetry ───────────────────────── */

const graphemes=s=>{try{return [...new Intl.Segmenter(undefined,{granularity:'grapheme'}).segment(s)].map(x=>x.segment);}catch{return [...s];}};
const SHORT_TAIL=new Set(['है','हैं','थे','था','थी','में','की','के','का','को','से','ने','ना','न','हो','जी']);

// rhyme key
function rhymeKey(line){
  const clean=line.replace(/[।॥.,!?;:"“”‘’'()\-—–…]/g,' ').trim().toLowerCase();
  const words=clean.split(/\s+/).filter(Boolean); if(!words.length)return '';
  const last=words[words.length-1];
  if(/[ऀ-ॿ]/.test(last)){
    const g=graphemes(last).map(x=>x.replace('़','').replace('ँ','ं'));
    const tail=g[g.length-1];
    if((g.length<=1||SHORT_TAIL.has(last))&&words.length>1){
      const pg=graphemes(words[words.length-2]); return pg[pg.length-1]+' '+last;
    }
    return tail;
  }
  const m=last.match(/[aeiouy]+[^aeiouy]*$/); return m?m[0]:last.slice(-2);
}

function poemOf(a){
  const root=parseHTML(a.content);
  let stanzas=Array.from(root.querySelectorAll('p')).map(p=>p.innerHTML.split(/<br\s*\/?>/i).map(x=>strip(x)).filter(Boolean)).filter(s=>s.length);
  return {a,stanzas,lines:stanzas.flatMap((s,si)=>s.map((t,li)=>({t,si,li})))};
}

function PoetryPage({setView,go}){
  const items=useFullArticles('section=poetry');
  const [tab,setTab]=useState('poems');
  const [reading,setReading]=useState(null);
  const [q,setQ]=useState('');
  const [sort,setSort]=useState('shuffle');
  const [seed,setSeed]=useState(()=>Math.floor(Math.random()*1e9));
  const poems=useMemo(()=>safe(items).map(poemOf),[items]);
  const lines=useMemo(()=>poems.flatMap(p=>p.lines.map(l=>({...l,p}))),[poems]);
  const day=Math.floor(Date.now()/864e5);
  const lineOfDay=lines.length?lines[formHash(day)%lines.length]:null;

  const shownLines=useMemo(()=>{
    let out=lines.filter(l=>!q||l.t.toLowerCase().includes(q.toLowerCase()));
    if(sort==='shuffle')out=[...out].sort((x,y)=>formHash(seed+x.t)-formHash(seed+y.t));
    if(sort==='short')out=[...out].sort((x,y)=>x.t.length-y.t.length);
    if(sort==='long')out=[...out].sort((x,y)=>y.t.length-x.t.length);
    return out;
  },[lines,q,sort,seed]);

  const rhymes=useMemo(()=>{
    const m=new Map();
    lines.forEach(l=>{const k=rhymeKey(l.t); if(!k)return; if(!m.has(k))m.set(k,[]); m.get(k).push(l);});
    return [...m.entries()].filter(([,v])=>v.length>1).sort((a,b)=>b[1].length-a[1].length);
  },[lines]);

  if(!items)return <div className="loading">Loading poems</div>;
  return(
    <div className="po-page">
      <header className="po-head">
        <div className="form-kicker">Poetry</div>
        {lineOfDay
          ?<blockquote className="po-hero" onClick={()=>setReading({p:lineOfDay.p,hl:lineOfDay})}>
              <span>{lineOfDay.t}</span>
              <cite>{lineOfDay.p.a.title} · {lineOfDay.p.a.author_name}</cite>
            </blockquote>
          :<h1 className="form-title">Poetry</h1>}
        <div className="form-meta">{poems.length} poem{poems.length===1?'':'s'} · {lines.length} lines · {rhymes.length} rhyme sets</div>
        <div className="form-toggle">
          {[['poems','Poems'],['lines','Lines'],['rhymes','Rhymes']].map(([k,l])=>
            <button key={k} className={tab===k?'on':''} onClick={()=>setTab(k)}>{l}</button>)}
        </div>
      </header>

      {!poems.length&&<div className="empty"><div className="empty-title">No poems yet</div></div>}

      {tab==='poems'&&(
        <div className="po-index">
          {poems.map(p=>(
            <Lnk block key={p.a.id} to={articleHref(p.a)} className="po-card" on={()=>setReading({p})}>
              <span className="po-card-title">{p.a.title}</span>
              <span className="po-card-by">{p.a.author_name}</span>
              <span className="po-card-first">{(p.lines[0]||{}).t}</span>
              <span className="po-card-meta">{p.lines.length} lines · {p.stanzas.length} stanzas</span>
            </Lnk>
          ))}
        </div>
      )}

      {tab==='lines'&&(
        <>
          <div className="po-tools">
            <input value={q} onChange={e=>setQ(e.target.value)} placeholder="Find a line"/>
            <select value={sort} onChange={e=>setSort(e.target.value)}>
              <option value="shuffle">Shuffled</option><option value="order">In order</option>
              <option value="short">Shortest first</option><option value="long">Longest first</option>
            </select>
            {sort==='shuffle'&&<button className="btn-o" onClick={()=>setSeed(s=>s+1)}>Shuffle</button>}
          </div>
          <div className="po-lines">
            {shownLines.map((l,i)=>(
              <button key={l.p.a.id+'-'+l.si+'-'+l.li} className="po-line" style={{'--d':(i%12)*25+'ms'}}
                onClick={()=>setReading({p:l.p,hl:l})}>
                <span>{l.t}</span><cite>{l.p.a.title}</cite>
              </button>
            ))}
          </div>
        </>
      )}

      {tab==='rhymes'&&(
        <div className="po-rhymes">
          {!rhymes.length&&<div className="empty"><div className="empty-title">No rhyme sets yet</div></div>}
          {rhymes.map(([k,ls])=>(
            <section key={k} className="po-rset">
              <div className="po-rkey">–{k}<em>{ls.length}</em></div>
              {ls.map(l=>(
                <button key={l.p.a.id+'-'+l.si+'-'+l.li} className="po-rline" onClick={()=>setReading({p:l.p,hl:l})}>
                  <span>{l.t.replace(/[।.,!?]+$/,'')}</span><cite>{l.p.a.title}</cite>
                </button>
              ))}
            </section>
          ))}
        </div>
      )}

      {reading&&<PoemReader {...reading} onClose={()=>setReading(null)}
        onArticle={()=>{const a=reading.p.a;setReading(null);go(a);setView('article');}}/>}
    </div>
  );
}

function PoemReader({p,hl,onClose,onArticle}){
  const ref=useRef(null);
  useEffect(()=>{
    const k=e=>{if(e.key==='Escape')onClose();};
    document.addEventListener('keydown',k); document.body.style.overflow='hidden';
    const el=ref.current&&ref.current.querySelector('.hl'); if(el)el.scrollIntoView({block:'center'});
    return()=>{document.removeEventListener('keydown',k);document.body.style.overflow='';};
  },[]);
  return(
    <div className="po-reader" role="dialog" aria-modal="true" aria-label={p.a.title} ref={ref}>
      <div className="po-rbar">
        <Lnk to={articleHref(p.a)} className="ps-vbtn" on={onArticle}>Article</Lnk>
        <button className="ps-vbtn" onClick={onClose} aria-label="Close">×</button>
      </div>
      <div className="po-sheet">
        <h2>{p.a.title}</h2>
        <div className="po-by">{p.a.author_name}</div>
        {p.stanzas.map((s,si)=>(
          <p key={si} className="po-stanza">
            {s.map((t,li)=><span key={li} className={hl&&hl.si===si&&hl.li===li?'hl':''}>{t}</span>)}
          </p>
        ))}
        {p.a.author_bio&&<div className="po-bio">{p.a.author_bio}</div>}
      </div>
    </div>
  );
}

/* ───────────────────────── Press releases ───────────────────────── */

// cover note / statement / sign-off, split at hr
function pressParts(html){
  const root=parseHTML(html);
  root.querySelectorAll('sup a').forEach(a=>a.replaceWith(...a.childNodes));
  const groups=[[]];
  Array.from(root.children).forEach(el=>{
    if(el.matches('hr'))groups.push([]);
    else if(el.textContent.trim()||el.querySelector('img'))groups[groups.length-1].push(el);
  });
  const g=groups.filter(x=>x.length);
  const note=x=>x[0].getAttribute('data-text-role')==='note';
  const intro=g.length>1&&note(g[0])?g.shift():[];
  const outro=g.length>1&&g[g.length-1].every(e=>note([e]))?g.pop():[];
  // phone links
  outro.forEach(el=>{
    const w=document.createTreeWalker(el,NodeFilter.SHOW_TEXT), nodes=[];
    while(w.nextNode())if(!w.currentNode.parentElement.closest('a'))nodes.push(w.currentNode);
    nodes.forEach(n=>{
      const bits=n.data.split(/\b(\d{10})\b/); if(bits.length<2)return;
      n.replaceWith(...bits.map((b,i)=>{
        if(i%2===0)return document.createTextNode(b);
        const a=document.createElement('a'); a.href='tel:+91'+b; a.textContent=b; return a;
      }));
    });
  });
  const out=x=>x.map(e=>e.outerHTML).join('');
  const body=g.map(out);
  return {intro:out(intro),body:body.join('<hr class="section-divider">'),outro:out(outro),
    text:[intro,...g,outro].map(x=>x.map(e=>{
      const c=e.cloneNode(true); c.querySelectorAll('br').forEach(b=>b.replaceWith('\n')); return c.textContent.trim();
    }).join('\n\n')).filter(Boolean).join('\n\n')};
}

function PressRelease({r,open,onToggle,onArticle,toast}){
  const {a,p,n}=r;
  const copy=()=>navigator.clipboard.writeText(a.title.trim()+'\n\n'+p.text)
    .then(()=>toast('Text copied')).catch(()=>toast('Could not copy','err'));
  const slip=[['No.',String(n).padStart(3,'0')],['Date',fmtDate(a.published_at)],['Place',a.location_name],['Desk',a.section_name]].filter(x=>x[1]);
  const bodyId='pr-body-'+a.id;
  return(
    <article className="pr-sheet" id={'pr-'+a.id}>
      <dl className="pr-slip">{slip.map(([k,v])=><div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      <h2 className="pr-title"><Lnk to={articleHref(a)} on={onArticle}>{a.title}</Lnk></h2>
      {a.author_name&&<div className="pr-by">{byName(a.author_name)}</div>}
      {p.intro&&<div className="pr-note" dangerouslySetInnerHTML={{__html:p.intro}}/>}
      {a.featured_image&&<img className="pr-img" src={a.featured_image} alt="" loading="lazy"/>}
      <div id={bodyId} className={`pr-body art-content${open?'':' folded'}`} inert={open?undefined:''} dangerouslySetInnerHTML={{__html:p.body}}/>
      {open&&p.outro&&<div className="pr-sign" dangerouslySetInnerHTML={{__html:p.outro}}/>}
      <div className="pr-acts">
        <button className="btn-p" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>{open?'Fold':'Read in full'}</button>
        <button className="btn-o" onClick={copy}>Copy text</button>
        <button className="btn-o" onClick={()=>shareLink(articleHref(a),a.title,toast)}>Share</button>
        <Lnk to={articleHref(a)} className="btn-o" on={onArticle}>Article page</Lnk>
      </div>
    </article>
  );
}

function PressReleasesPage({setView,go,toast}){
  const items=useFullArticles('category=press-releases');
  const [open,setOpen]=useState({});
  const rels=useMemo(()=>{
    const s=[...safe(items)].sort((x,y)=>String(y.published_at).localeCompare(String(x.published_at)));
    return s.map((a,i)=>({a,p:pressParts(a.content),n:s.length-i}));
  },[items]);
  if(!items)return <div className="loading">Loading press releases</div>;
  const jump=id=>{const el=document.getElementById('pr-'+id);if(el)el.scrollIntoView({behavior:'smooth',block:'start'});};
  return(
    <div className="pr-page">
      <header className="form-head">
        <h1 className="form-title">Press releases</h1>
        <div className="form-meta">{rels.length} release{rels.length===1?'':'s'}</div>
      </header>
      {!rels.length&&<div className="empty"><div className="empty-title">No press releases yet</div></div>}
      {rels.length>0&&(
        <div className="pr-desk">
          <nav className="pr-log" aria-label="Releases">
            {rels.map(({a,n})=>(
              <button key={a.id} onClick={()=>jump(a.id)}>
                <span>{String(n).padStart(3,'0')} · {fmtDate(a.published_at)}</span>{a.title}
              </button>
            ))}
          </nav>
          <div className="pr-feed">
            {rels.map(r=><PressRelease key={r.a.id} r={r} toast={toast} open={!!open[r.a.id]}
              onToggle={()=>{if(open[r.a.id])jump(r.a.id);setOpen(o=>({...o,[r.a.id]:!o[r.a.id]}));}}
              onArticle={()=>{go(r.a);setView('article');}}/>)}
          </div>
        </div>
      )}
    </div>
  );
}
