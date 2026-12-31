// Visual motion only. Coordinates use the original 960x540 artwork.
export function shipMotion(t){return Math.sin(t/1350)*2.5;}
export function drawWaterMotion(c,map,t){
 const w=map.width,h=map.height;c.save();c.scale(w/960,h/540);
 // Open-water lanes outside the hull; never paint over the walkable deck.
 const lanes=[[0,0,960,36],[0,36,235,90],[0,126,110,140],[0,266,48,220],[0,520,960,20],[890,110,70,410],[650,475,240,45]];
 for(let k=0;k<lanes.length;k++){const [x,y,a,b]=lanes[k];c.save();c.beginPath();c.rect(x,y,a,b);c.clip();for(let j=0;j<Math.ceil(a*b/2700);j++){const px=x+(j*83+t*.025)%a,py=y+(j*47+13)%b;const alpha=.16+.16*Math.sin(t/420+j);c.strokeStyle=`rgba(207,246,255,${alpha})`;c.lineWidth=1.5;c.beginPath();c.moveTo(px-9,py);c.lineTo(px-3,py-2);c.lineTo(px+3,py-2);c.lineTo(px+10,py);c.stroke();}c.restore();}c.restore();
}
export function drawFlag(c,asset,map,t){
 if(!asset||map.width!==960||map.height!==540)return;
 const sx=asset.width/960,sy=asset.height/540;
 // Warp the existing flag in narrow vertical strips; keep the mast fixed.
 c.save();c.beginPath();c.rect(287,43,40,36);c.clip();
 for(let x=287;x<327;x+=2){const dy=Math.sin(t/190+(x-287)/7)*(x-287)/40*2.5;c.drawImage(asset,x*sx,40*sy,2*sx,42*sy,x,40+dy,2.1,42);}
 c.restore();
}
export function actorMotion(status,moving,t,i){const p=t+i*173;if(moving)return Math.floor(p/130)%2; if(status==='working')return Math.floor(p/170)%2;if(status==='done')return Math.sin(p/700)*.7;return Math.sin(p/520)*.9;}
export function drawBeacon(c,x,y,t){const phase=(t%1100)/1100;c.save();c.strokeStyle=`rgba(255,207,80,${.8*(1-phase)})`;c.lineWidth=2;c.beginPath();c.ellipse(x,y,12+phase*14,5+phase*7,0,0,Math.PI*2);c.stroke();c.fillStyle='#ffcf50';c.font='bold 24px monospace';c.textAlign='center';c.fillText('!',x,y-42+Math.sin(t/180)*3);c.restore();}
export function drawActionAura(c,i,x,y,t){const p=t/340;c.save();c.translate(x,y-9);const colors=['#ffce80','#9fffc4','#fff087','#f8d494','#ff923c','#a2f8b4','#e2a9ff','#83e8ff','#c5e6ff','#71dfff'];c.strokeStyle=colors[i];c.fillStyle=colors[i];c.lineWidth=2.5;
 if([1,4,9].includes(i)){for(let j=0;j<3;j++){c.globalAlpha=.65-j*.15;c.beginPath();c.ellipse(0,0,19+j*5,11+j*3, i===1?-.6:0,p+j*2,p+j*2+1.8);c.stroke();}}
 for(let j=0;j<6;j++){const a=p*.65+j*1.047,r=15+(j%3)*5;c.globalAlpha=.4+.3*Math.sin(p+j);c.fillRect(Math.round(Math.cos(a)*r),Math.round(Math.sin(a)*r*.7),2+(j%2),3);}
 c.restore();}
// Every route segment takes 300-700ms, scaled by its length.
export function segmentDuration(distance){return Math.min(700,Math.max(300,distance/.16));}
export function advanceRoute(p,dt){
 const goal=p.route[0];if(!goal){p.seg=null;return;}
 if(!p.seg||p.seg.goal!==goal)p.seg={goal,x:p.x,y:p.y,elapsed:0,duration:segmentDuration(Math.hypot(goal.x-p.x,goal.y-p.y))};
 p.seg.elapsed+=dt;const k=Math.min(1,p.seg.elapsed/p.seg.duration);
 p.x=p.seg.x+(goal.x-p.seg.x)*k;p.y=p.seg.y+(goal.y-p.seg.y)*k;
 if(k>=1){p.route.shift();p.seg=null;}
}
