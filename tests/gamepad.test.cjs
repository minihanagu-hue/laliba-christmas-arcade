const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
// Minimal browser stand-ins: a fake gamepad the test presses, a manual animation-frame clock and a key log.
const sent=[],listeners={},frames=[];let dialogOpen=false,status='等待挑戰';
const btn=()=>({pressed:false,value:0});
const pad={index:0,mapping:'standard',axes:[0,0,0,0],buttons:Array.from({length:17},btn)};
let pads=[];
class KeyboardEvent{constructor(type,init){this.type=type;Object.assign(this,init)}}
const el=()=>({hidden:false,textContent:'',dataset:{},setAttribute(){},append(){}});
const badge=el();
let opens=0,closes=0;const records={get open(){return dialogOpen}},ids={recordsDialog:records,recordsOpen:{click(){opens++;dialogOpen=true}},recordsClose:{click(){closes++;dialogOpen=false}}};
const document={hidden:false,head:{append(){}},body:{append(){}},createElement:t=>t==='div'?badge:el(),getElementById:id=>id==='status'?{textContent:status}:ids[id]||null,querySelector:s=>s==='dialog[open]'&&dialogOpen?{}:null};
const window={navigator:{getGamepads:()=>pads},addEventListener:(t,f)=>listeners[t]=f,dispatchEvent:e=>sent.push(e.code)};
const ctx={window,document,KeyboardEvent,requestAnimationFrame:f=>{frames.push(f);return frames.length},setTimeout:()=>0,clearTimeout(){}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname,'..','gamepad.js'),'utf8'),ctx);
let t=0;const tick=(ms=16)=>{t+=ms;const f=frames.shift();if(f)f(t)};const run=ms=>{const end=t+ms;while(t<end)tick()};
const press=(i,on=true)=>{pad.buttons[i].pressed=on;pad.buttons[i].value=on?1:0};

// Nothing is polled until a pad connects.
assert.equal(frames.length,0);pads=[pad];listeners.gamepadconnected({gamepad:pad});assert.equal(frames.length,1);assert(badge.textContent.includes('搖桿已連線'));
// "+" (button 9) starts the game; while playing it pauses instead.
press(9);tick();assert.deepEqual(sent,['Enter']);press(9,false);tick();
status='遊戲進行中';sent.length=0;press(9);tick();assert.deepEqual(sent,['KeyP']);press(9,false);tick();sent.length=0;
// Holding left repeats like the on-screen D-pad (170 ms delay, then every 65 ms); releasing stops it.
press(14);run(400);const lefts=sent.filter(c=>c==='ArrowLeft').length;assert(lefts>=4&&lefts<=6,`left repeats ${lefts}`);press(14,false);tick();sent.length=0;run(200);assert.equal(sent.length,0);
// Analog / D_INPUT stick axes work too.
pad.axes[0]=1;tick();assert.deepEqual(sent,['ArrowRight']);pad.axes[0]=0;tick();sent.length=0;
pad.axes[1]=1;tick();assert.deepEqual(sent,['ArrowDown']);pad.axes[1]=0;tick();sent.length=0;
// Face buttons: one fires once per press (no auto-repeat for rotate / drop).
press(0);run(300);assert.deepEqual(sent,['ArrowUp']);press(0,false);tick();sent.length=0;
press(1);run(300);assert.deepEqual(sent,['Space']);press(1,false);tick();sent.length=0;
press(4);tick();press(4,false);press(5);tick();press(5,false);tick();assert.deepEqual(sent,['KeyZ','KeyX']);sent.length=0;
// "-" (button 8) restarts only after being held for one second.
press(8);run(500);assert.equal(sent.length,0);run(600);assert.deepEqual(sent,['KeyR']);run(1500);assert.deepEqual(sent,['KeyR']);press(8,false);tick();sent.length=0;
// Short "-" opens the records board; another short press closes it. No restart, no key events.
status='遊戲進行中';press(8);run(200);press(8,false);tick();assert.equal(opens,1);assert(dialogOpen);assert.equal(sent.length,0);
press(8);run(200);press(8,false);tick();assert.equal(closes,1);assert(!dialogOpen);assert.equal(sent.length,0);
// HOME (16) toggles the board too, once per press.
press(16);run(300);assert.equal(opens,2);press(16,false);tick();press(16);tick();assert.equal(closes,2);press(16,false);tick();
// A long hold that restarted must not also open the board on release.
press(8);run(1100);assert.deepEqual(sent,['KeyR']);press(8,false);tick();assert.equal(opens,2);sent.length=0;
// Open dialogs (records, portrait) swallow stick input.
dialogOpen=true;press(1);run(100);press(8);run(1500);assert.equal(sent.length,0);press(1,false);press(8,false);dialogOpen=false;tick();sent.length=0;
// D_INPUT hat switch: only axes seen at the centred value (~1.29) count, so a resting trigger at -1 is not "up".
const raw={index:1,mapping:'',axes:[0,0,-1,0,0,0,0,0,0,1.2857],buttons:Array.from({length:12},btn)};pads=[raw];
run(100);assert.equal(sent.length,0,'resting trigger axis must not press up');
raw.axes[9]=0.714;tick();assert.deepEqual(sent,['ArrowLeft']);raw.axes[9]=1.2857;tick();sent.length=0;
raw.axes[9]=-0.428;tick();assert.deepEqual(sent,['ArrowRight']);raw.axes[9]=1.2857;tick();sent.length=0;
// Before a round, the badge names the button pressed so the mapping can be checked.
status='等待挑戰';raw.buttons[3].pressed=true;tick();assert(badge.textContent.includes('#3'));assert(badge.textContent.includes('旋轉'));raw.buttons[3].pressed=false;tick();
raw.buttons[8].pressed=true;tick();assert(badge.textContent.includes('排行榜'));raw.buttons[8].pressed=false;tick();if(dialogOpen){ids.recordsClose.click()}
// Unplugging stops polling.
pads=[];tick();assert.equal(frames.length,0);
console.log('PASS: gamepad connect badge, +/start-pause, held-direction repeat, analog axes, single-shot buttons, hold − to restart, short −/HOME toggle records, dialog guard, D_INPUT hat switch, mapping hint, disconnect');
