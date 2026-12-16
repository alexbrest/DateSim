// size the stage column to the clip: as tall as the room allows, never cropped
function fit(){
  const g=document.querySelector('.stagegrid'),w=g.querySelector('.stagewrap'),s=w.querySelector('.stage');
  if(!g||!s)return;
  w.style.setProperty('--sw','100%');
  const avail=g.clientWidth-20-150-20; // leave at least one takes column
  const h=s.clientHeight, ar=(s.dataset.ar||1216/512);
  const wd=Math.min(avail,Math.floor(h*ar));
  w.style.setProperty('--sw',wd+'px');
}
addEventListener('resize',fit);addEventListener('load',fit);setTimeout(fit,50);
