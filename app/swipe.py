"""Compact product gallery with direction-locked Tinder-style voting."""
from __future__ import annotations

import streamlit as st

CSS = """
:host { display:block; }
.c4m-vote-root { width:100%; min-width:0; }
.wrap { width:min(100%,390px); margin:auto; color:#16161d; font-family:system-ui,sans-serif; padding:16px 9px 28px; box-sizing:border-box; }
.stack { position:relative; isolation:isolate; margin:0 8px; touch-action:pan-y; } .c4m-vote-root { overflow-x:clip; } .card { touch-action:pan-y; }
.stack::before,.stack::after { content:""; position:absolute; inset:9px 5px -3px; border-radius:29px; z-index:-1; pointer-events:none; }
.stack::before { background:#CDB4F6; transform:rotate(-3deg); }
.stack::after { background:#E3F36B; transform:rotate(3deg); }
.gallery-only .stack::before,.gallery-only .stack::after { display:none; }
.card { background:white; border-radius:28px; box-shadow:0 9px 25px rgba(22,22,29,.13); overflow:hidden; }
.track { position:relative; width:100%; min-width:0; overflow:hidden; touch-action:pan-y; } .track-inner { display:flex; width:100%; transition:transform .2s ease; will-change:transform; }
.track::-webkit-scrollbar { display:none; }
.photo-progress { position:absolute; top:8px; left:10px; right:10px; display:flex; gap:4px; z-index:2; pointer-events:none; }
.photo-progress span { flex:1; height:4px; border-radius:4px; background:rgba(255,255,255,.55); box-shadow:0 1px 3px rgba(0,0,0,.35); }
.photo-progress span.active { background:white; }
.slide { flex:0 0 100%; width:100%; min-width:100%; max-width:100%; box-sizing:border-box; display:flex; justify-content:center; background:#f5f4f8; }
.slide img { width:100%; max-width:100%; height:clamp(120px,25dvh,210px); object-fit:contain; display:block; cursor:zoom-in; }
.tools { display:flex; align-items:center; justify-content:space-between; flex-wrap:wrap; gap:6px 8px; padding:9px 15px; }
.nav { display:flex; align-items:center; gap:8px; }
.nav { flex-wrap:nowrap; } .nav button,.zoom { white-space:nowrap; border:0; background:#F3F0FA; color:#535366; border-radius:999px; min-height:30px; padding:4px 10px; cursor:pointer; font-size:12px; }
.counter { font-size:12px; color:#6b6b78; white-space:nowrap; }
.body { padding:10px 18px 18px; touch-action:pan-y; cursor:grab; user-select:none; } .card { position:relative; } .stamp { position:absolute; top:12px; left:12px; z-index:4; pointer-events:none; border:3px solid currentColor; border-radius:8px; padding:5px 10px; font-size:22px; font-weight:900; background:white; transform:rotate(-10deg); }
.title { font-weight:800; font-size:18px; letter-spacing:-.025em; line-height:1.2; overflow-wrap:anywhere; }
.price { font-size:16px; font-weight:800; margin-top:4px; }
.over { color:#c62828; }
.budget { display:block; font-size:12px; font-weight:600; color:#6b6b78; margin-top:2px; white-space:nowrap; }
.price.unknown { font-size:14px; font-weight:700; color:#6b6b78; }
.gallery-only .wrap, .gallery-only { padding-left:4px; padding-right:4px; }
.gallery-only .title { display:-webkit-box; -webkit-line-clamp:3; -webkit-box-orient:vertical; overflow:hidden; font-size:16px; }
.gallery-only .tools { padding:8px 10px; } .gallery-only .body { padding:8px 12px 14px; }
.details { margin:9px 0 0; font-size:12px; line-height:1.45; }
.details summary { cursor:pointer; color:#535366; font-weight:600; padding:8px 0; }
.label { font-weight:750; color:#777383; font-size:10px; letter-spacing:.06em; text-transform:uppercase; margin-top:10px; }
.need { overflow-wrap:anywhere; } .chips { display:flex; flex-wrap:wrap; gap:5px; margin-top:5px; } .chip { border:1px solid #ded8ee; background:#F4F0FC; border-radius:999px; padding:4px 9px; font-size:11px; line-height:1.2; } .highlight-chip { background:#F3F7D9; border-color:#E5EDAC; } .brand { font-size:11px; color:#777383; margin-bottom:5px; }
.votes { position:sticky; bottom:max(8px,env(safe-area-inset-bottom)); z-index:5; display:flex; justify-content:center; align-items:flex-start; gap:clamp(12px,5vw,24px); padding:6px 0 4px; margin-top:22px; background:transparent; }
.vote-col { display:flex; flex-direction:column; align-items:center; gap:4px; min-width:64px; }
.vote-label { font-size:11px; color:#6b6b78; white-space:nowrap; }
.vote-col.middle { padding-top:5px; }
.vote-col.middle .vote { width:46px; height:46px; min-height:46px; font-size:21px; }
.vote { width:56px; height:56px; min-height:56px; border:0; border-radius:50%; font-weight:800; font-size:25px; color:#16161d; cursor:pointer; touch-action:manipulation; box-shadow:0 5px 15px rgba(22,22,29,.15); transition:transform .15s; }
.vote:hover { transform:scale(1.07); } .vote:active { transform:scale(.94); }
.vote:disabled { opacity:.55; }
dialog { width:min(92vw,760px); max-height:85dvh; overflow:auto; border:0; border-radius:12px; padding:12px; }
dialog::backdrop { background:rgba(0,0,0,.65); }
dialog img { display:block; width:100%; height:auto; margin:10px 0; }
.pickable .card { height:570px; display:flex; flex-direction:column; cursor:pointer; border:2px solid transparent; transition:border-color .15s, box-shadow .15s, transform .15s; }
.pickable .card:hover, .pickable .card:focus-visible { border-color:#16161d; box-shadow:0 12px 30px rgba(22,22,29,.18); transform:translateY(-2px); outline:none; }
.pickable .body { flex:1; min-height:0; overflow-y:auto; scrollbar-width:none; cursor:pointer; } .pickable .body::-webkit-scrollbar { display:none; }
.pickable .slide img { height:200px; cursor:pointer; }
@media(max-width:640px) { .pickable .card { height:auto; } }
@media(max-width:480px) { .body { padding:10px 15px 16px; } .slide img { height:clamp(105px,22dvh,175px); } }
"""
JS = """
export default function({data,setTriggerValue,parentElement}) {
  const root = parentElement.querySelector(".c4m-vote-root");
  if (!root) throw new Error("Vote component mount missing");
  root.replaceChildren();
  const mk=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
  const button=(cls,text,action)=>{const e=mk('button',cls,text);e.type='button';e.onclick=action;return e;};
  const wrap=mk('div','wrap'),card=mk('div','card'),body=mk('div','body'),stack=mk('div','stack');
  const photos=(data.images?.length?data.images:[data.image]).filter(Boolean);
  if(photos.length){
    const track=mk('div','track');track.tabIndex=0;track.setAttribute('aria-label','Product photos, tap left or right to browse');
    const inner=mk('div','track-inner');track.append(inner);
    const dialog=mk('dialog');
    const close=button('zoom','Close ×',()=>dialog.close());close.style.cssText='position:sticky;top:0;display:block;margin-left:auto;z-index:1;background:white';
    dialog.append(close);
    let index=0;
    const full=()=>{if(!dialog.open){dialog.showModal();const photo=dialog.querySelectorAll('img')[index];if(photo)photo.scrollIntoView({block:'nearest'});}};
    photos.forEach((src,i)=>{
      const slide=mk('div','slide'),img=mk('img');img.src=src;img.alt='Product photo '+(i+1);img.draggable=false;
      slide.append(img);inner.append(slide);
      const large=mk('img');large.src=src;large.alt=img.alt;dialog.append(large);
    });
    const tools=mk('div','tools'),nav=mk('div','nav'),count=mk('span','counter','1 / '+photos.length);
    const progress=mk('div','photo-progress');
    const bars=photos.map((_,i)=>{const bar=mk('span',i===0?'active':'');progress.append(bar);return bar;});
    if(photos.length>1)track.append(progress);
    const go=delta=>{index=Math.max(0,Math.min(photos.length-1,index+delta));inner.style.transform='translateX('+(-index*100)+'%)';count.textContent=(index+1)+' / '+photos.length;bars.forEach((bar,i)=>bar.classList.toggle('active',i===index));};
    if(photos.length>1){
      const prev=button('','‹',()=>go(-1)),next=button('','›',()=>go(1));
      prev.setAttribute('aria-label','Previous image');next.setAttribute('aria-label','Next image');
      nav.append(prev,count,next);
    }else nav.append(count);
    let tap=null;
    track.addEventListener('pointerdown',e=>{if(e.isPrimary)tap={x:e.clientX,y:e.clientY,id:e.pointerId};});
    track.addEventListener('pointercancel',()=>{tap=null;});
    track.addEventListener('pointerup',e=>{
      if(!tap||tap.id!==e.pointerId)return;
      const dx=e.clientX-tap.x,dy=e.clientY-tap.y;tap=null;
      if(Math.abs(dx)>8||Math.abs(dy)>8||done||data.pickable)return;
      if(photos.length===1){full();return;}
      const rect=track.getBoundingClientRect();
      go(e.clientX-rect.left<rect.width/2?-1:1);
    });
    track.addEventListener('keydown',e=>{if(e.key==='ArrowLeft'){e.preventDefault();go(-1);}else if(e.key==='ArrowRight'){e.preventDefault();go(1);}else if(e.key==='Enter'){full();}});
    tools.append(nav,button('zoom','View full images',full));card.append(track,tools);wrap.append(dialog);
  }
  if(data.brand)body.append(mk('div','brand',data.brand));
  const titleEl=mk('div','title',data.title||'Product');titleEl.title=data.title||'';body.append(titleEl);
  const unknownPrice=!data.price||/unknown/i.test(data.price);
  const price=mk('div','price'+(data.over_budget?' over':'')+(unknownPrice?' unknown':''),data.price||'Price unknown');
  if(data.budget)price.append(mk('span','budget','Budget '+data.budget));
  body.append(price);
  const details=mk('div','details');
  const add=(label,text)=>{if(text){details.append(mk('div','label',label),mk('div','need',text));}};
  const chips=(label,items,extra='')=>{if(!items?.length)return;details.append(mk('div','label',label));const row=mk('div','chips');items.forEach(t=>row.append(mk('span','chip '+extra,t)));details.append(row);};
  add('For',data.use);chips('Must-haves',data.must_haves);add('Unsure about',data.doubt);chips('Highlights',data.highlights,'highlight-chip');
  body.append(details);card.append(body);
  const votes=mk('div','votes');
  let done=false;
  const stamp=mk('div','stamp');stamp.hidden=true;card.append(stamp);
  const mark=value=>{stamp.hidden=false;stamp.textContent=value==='support'?'BUY IT':value==='against'?'NOT NOW':'NOT SURE';stamp.style.color=value==='support'?'#398a28':value==='against'?'#c84c24':'#7050ae';};
  const vote=(value)=>{if(done||data.preview_only)return;done=true;votes.querySelectorAll('button').forEach(b=>b.disabled=true);mark(value);
    card.style.transition='transform .2s ease, opacity .2s';card.style.transform=value==='support'?'translateX(110%) rotate(12deg)':value==='against'?'translateX(-110%) rotate(-12deg)':'translateY(30px)';card.style.opacity='0';setTimeout(()=>setTriggerValue('vote',value),200);};
  if(!data.gallery_only){
    [['against','✕','Not now','#F26A3D'],['not_sure','?','Not sure','#CDB4F6'],['support','♥','Buy it','#E3F36B']].forEach(([v,symbol,label,color])=>{const col=mk('div','vote-col'+(v==='not_sure'?' middle':''));const b=button('vote',symbol,()=>vote(v));b.setAttribute('aria-label',label);b.disabled=Boolean(data.preview_only);b.style.background=color;if(v==='against')b.style.color='white';col.append(b,mk('div','vote-label',label));votes.append(col);});
  }
  if(!data.gallery_only && !data.preview_only){
    // Vote from the card except the multi-image carousel and interactive controls.
    // Native vertical scrolling remains enabled; canceled gestures never vote.
    const hint=mk('div','counter','← Swipe to vote →');hint.style.cssText='text-align:center;padding:5px 0 9px;color:#6b6b78';body.prepend(hint);
    let gesture=null;
    const reset=()=>{gesture=null;if(done)return;card.style.transition='transform .15s ease';card.style.transform='';stamp.hidden=true;};
    // The stationary stack captures the pointer while the card itself moves.
    stack.addEventListener('pointerdown',e=>{
      if(done||!e.isPrimary||(e.pointerType==='mouse'&&e.button!==0)||e.target.closest('button,.tools'))return;
      gesture={id:e.pointerId,x:e.clientX,y:e.clientY,t:performance.now(),locked:false};
    });
    stack.addEventListener('pointermove',e=>{
      if(!gesture||gesture.id!==e.pointerId||done)return;
      const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y;
      if(!gesture.locked){
        if(Math.abs(dy)>10&&Math.abs(dy)>=Math.abs(dx)){reset();return;}
        if(Math.abs(dx)<8||Math.abs(dx)<1.2*Math.abs(dy))return;
        gesture.locked=true;try{stack.setPointerCapture(e.pointerId);}catch(_){}card.style.transition='none';
      }
      card.style.transform='translateX('+dx+'px) rotate('+Math.max(-12,Math.min(12,dx/15))+'deg)';
      if(Math.abs(dx)>18)mark(dx>0?'support':'against');else stamp.hidden=true;
    });
    stack.addEventListener('pointerup',e=>{
      if(!gesture||gesture.id!==e.pointerId)return;
      const dx=e.clientX-gesture.x,dy=e.clientY-gesture.y;
      const speed=Math.abs(dx)/Math.max(1,performance.now()-gesture.t);
      const enough=Math.abs(dx)>=Math.max(38,card.clientWidth*.12)||(Math.abs(dx)>=22&&speed>.35);
      if(gesture.locked&&enough&&Math.abs(dx)>1.2*Math.abs(dy)){gesture=null;vote(dx>0?'support':'against');}else reset();
    });
    stack.addEventListener('pointercancel',reset);
    // Touch browsers can drop the capture right after we take it; keep a locked swipe alive (pointercancel still resets).
    stack.addEventListener('lostpointercapture',()=>{if(gesture&&!gesture.locked)reset();});
    stack.addEventListener('pointerleave',()=>{if(gesture&&!gesture.locked)reset();});

  }
  if(data.pickable){  // Pick one: the whole card is the button; arrows still browse photos
    wrap.classList.add('pickable');card.tabIndex=data.preview_only?-1:0;card.setAttribute('role','button');
    card.setAttribute('aria-label','Pick '+(data.title||'this product'));
    const pick=()=>{if(!data.preview_only)setTriggerValue('vote','pick');};
    card.addEventListener('click',e=>{if(!e.target.closest('button,dialog'))pick();});
    card.addEventListener('keydown',e=>{if(e.key==='Enter'&&e.target===card)pick();});
  }
  stack.append(card);wrap.append(stack);if(!data.gallery_only)wrap.append(votes);else wrap.classList.add('gallery-only');
  root.append(wrap);
}
"""
_swipe = st.components.v2.component("c4m_swipe_card", html='<div class="c4m-vote-root"></div>', css=CSS, js=JS)

def swipe_card(data: dict, key: str) -> str | None:
    result = _swipe(data=data, key=key, on_vote_change=lambda: None)
    return getattr(result, "vote", None)
