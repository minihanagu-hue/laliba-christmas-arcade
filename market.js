const fullButton=document.getElementById('fullscreen');
fullButton.addEventListener('click',async()=>{
 const entering=!document.body.classList.contains('showcase');document.body.classList.toggle('showcase',entering);
 try{if(entering&&!document.fullscreenElement)await document.documentElement.requestFullscreen();else if(!entering&&document.fullscreenElement)await document.exitFullscreen()}catch{}
 fullButton.textContent=entering?'離開展示 Esc':'全螢幕展示 ⛶';
});
document.addEventListener('fullscreenchange',()=>{if(!document.fullscreenElement){document.body.classList.remove('showcase');fullButton.textContent='全螢幕展示 ⛶'}});
document.addEventListener('keydown',e=>{if(e.code==='Escape')document.body.classList.remove('showcase')});
// 2026-12 showcase mode: scale the whole play area to fill the screen (enlarge on big monitors, shrink slightly on short laptops).
(()=>{const main=document.querySelector('main');let frame=0;
 function fit(){frame=0;main.style.removeProperty('zoom');delete main.dataset.scaled;
  if(!document.body.classList.contains('showcase')||innerWidth<901)return;
  const box=main.getBoundingClientRect(),scale=Math.min((innerHeight-12)/box.height,(innerWidth-24)/box.width);
  if(Math.abs(scale-1)>.03){main.style.setProperty('zoom',String(Math.max(.6,Math.floor(scale*100)/100)),'important');if(scale>1)main.dataset.scaled=''}}
 const queue=()=>{if(!frame)frame=requestAnimationFrame(fit)};
 addEventListener('resize',queue);new MutationObserver(queue).observe(document.body,{attributes:true,attributeFilter:['class']});queue();
})();
