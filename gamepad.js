'use strict';
// 2026-12 USB arcade stick / gamepad support (Gamepad API). Turns stick and button presses into the
// keyboard codes game.js already handles, so the game logic stays unchanged.
// Works with X_INPUT ("standard" mapping, Windows) and D_INPUT (raw axes / hat switch, e.g. macOS).
(()=>{
 const nav=window.navigator;if(!nav||typeof nav.getGamepads!=='function')return;
 const send=code=>window.dispatchEvent(new KeyboardEvent('keydown',{code,key:code,bubbles:true,cancelable:true}));
 const playing=()=>document.getElementById('status')?.textContent==='遊戲進行中';
 const NAMES={ArrowUp:'旋轉',Space:'直接落下',KeyZ:'逆時針旋轉',KeyX:'順時針旋轉',Enter:'開始／暫停',ArrowDown:'加速下降',ArrowLeft:'左移',ArrowRight:'右移'};
 // Standard-mapping button index -> keyboard code. Directions repeat while held; the rest fire once.
 const BUTTONS={0:'ArrowUp',3:'ArrowUp',1:'Space',2:'Space',4:'KeyZ',5:'KeyX',6:'Space',7:'Space',9:'Enter',12:'ArrowUp',13:'ArrowDown',14:'ArrowLeft',15:'ArrowRight'};
 // "−" (8): short press opens/closes the records board, hold 1 s restarts. HOME (16) also toggles the board when the browser receives it.
 const MINUS=8,HOME=16,RESTART_HOLD=1000;
 const REPEAT={ArrowLeft:[170,65],ArrowRight:[170,65],ArrowDown:[110,45]};
 const held=new Map(),hatAxes=new Map(),lastButtons=new Map();let frame=0,minusAt=0,minusDone=false,homeWas=false,badgeTimer=0;
 const style=document.createElement('style');style.textContent=".gamepad-status{position:fixed;z-index:60;left:16px;bottom:16px;max-width:calc(100vw - 32px);padding:9px 14px;border:3px solid #123724;background:#28583f;color:#fff5d7;box-shadow:inset 3px 3px 0 #83b083,0 4px 0 #123724,2px 4px 0 #101821;font:700 13px/1.4 ui-monospace,'Courier New',monospace;pointer-events:none}.gamepad-status[hidden]{display:none}";document.head.append(style);
 const badge=document.createElement('div');badge.id='gamepadStatus';badge.className='gamepad-status';badge.setAttribute('role','status');badge.hidden=true;document.body.append(badge);
 function show(text,sticky){badge.textContent=text;badge.hidden=false;clearTimeout(badgeTimer);if(!sticky)badgeTimer=setTimeout(()=>{badge.hidden=true},4000)}

 function hatDirections(value,out){
  // D_INPUT hat switch: -1 up, -0.43 right, 0.14 down, 0.71 left (diagonals in between); ~1.29 means centred.
  if(typeof value!=='number'||value>1.05||value<-1.05)return;
  const near=t=>Math.abs(value-t)<.2;
  if(near(-1)||near(1)||near(-.71))out.add('ArrowUp');
  if(near(-.71)||near(-.43)||near(-.14))out.add('ArrowRight');
  if(near(-.14)||near(.14)||near(.43))out.add('ArrowDown');
  if(near(.43)||near(.71)||near(1))out.add('ArrowLeft');
 }
 function pressedCodes(pad){
  const out=new Set(),b=i=>pad.buttons[i]&&(pad.buttons[i].pressed||pad.buttons[i].value>.5);
  for(const [i,code] of Object.entries(BUTTONS))if(b(Number(i)))out.add(code);
  const x=pad.axes[0]||0,y=pad.axes[1]||0;
  if(x<-.5)out.add('ArrowLeft');if(x>.5)out.add('ArrowRight');if(y>.5)out.add('ArrowDown');if(y<-.5)out.add('ArrowUp');
  if(pad.mapping!=='standard'){
   // Only treat an axis as a hat switch once it has reported the hat's centred value (~1.29), so resting triggers (-1) are ignored.
   const seen=hatAxes.get(pad.index)||new Set();hatAxes.set(pad.index,seen);
   for(let i=2;i<pad.axes.length;i++){if(pad.axes[i]>1.05&&pad.axes[i]<1.5)seen.add(i);if(seen.has(i))hatDirections(pad.axes[i],out)}}
  return out;
 }
 const dialogOpen=()=>!!document.querySelector('dialog[open]');
 function toggleRecords(){const d=document.getElementById('recordsDialog');if(d?.open){document.getElementById('recordsClose')?.click()}else if(!dialogOpen()){document.getElementById('recordsOpen')?.click()}}
 function newPress(pad){const prev=lastButtons.get(pad.index)||[],now=pad.buttons.map(b=>!!(b&&b.pressed));lastButtons.set(pad.index,now);for(let i=0;i<now.length;i++)if(now[i]&&!prev[i])return i;return -1}

 function poll(now){
  frame=0;const pads=[...nav.getGamepads()].filter(Boolean);if(!pads.length){for(const k of held.keys())held.delete(k);return}
  const codes=new Set();let minusHeld=false,homeHeld=false,pressedIndex=-1;
  for(const pad of pads){for(const c of pressedCodes(pad))codes.add(c);if(pad.buttons[MINUS]?.pressed)minusHeld=true;if(pad.buttons[HOME]?.pressed)homeHeld=true;const np=newPress(pad);if(pressedIndex<0)pressedIndex=np}
  if(document.hidden||dialogOpen())codes.clear();
  for(const code of [...held.keys()])if(!codes.has(code))held.delete(code);
  for(const code of codes){
   const h=held.get(code);
   if(!h){held.set(code,{next:REPEAT[code]?now+REPEAT[code][0]:Infinity});send(code==='Enter'&&playing()?'KeyP':code)}
   else if(now>=h.next){send(code);h.next=now+REPEAT[code][1]}
  }
  if(minusHeld){if(!minusAt){minusAt=now;minusDone=false}else if(!minusDone&&now-minusAt>=RESTART_HOLD&&!document.hidden&&!dialogOpen()){minusDone=true;send('KeyR')}}
  else if(minusAt){if(!minusDone&&now-minusAt<RESTART_HOLD&&!document.hidden)toggleRecords();minusAt=0}
  if(homeHeld&&!homeWas&&!document.hidden)toggleRecords();homeWas=homeHeld;
  // Before a round starts, show which button number was pressed and what it does (helps check the mapping).
  if(pressedIndex>=0&&!['遊戲進行中','已暫停'].includes(document.getElementById('status')?.textContent)&&!dialogOpen()){const code=BUTTONS[pressedIndex],what=pressedIndex===MINUS?'短按 排行榜 · 長按 1 秒重新開始':pressedIndex===HOME?'排行榜':code?NAMES[code]:'未使用';show(`搖桿按鍵 #${pressedIndex} → ${what}`)}
  frame=requestAnimationFrame(poll);
 }
 const start=()=>{if(!frame)frame=requestAnimationFrame(poll)};
 window.addEventListener('gamepadconnected',e=>{show('搖桿已連線 ✓　＋ 開始／暫停 · － 排行榜（長按重新開始）');start()});
 window.addEventListener('gamepaddisconnected',()=>{held.clear();if(![...nav.getGamepads()].some(Boolean))show('搖桿已中斷連線')});
  if([...nav.getGamepads()].some(Boolean))start();
 window.arcadeGamepad={poll:t=>poll(t),held};
})();
