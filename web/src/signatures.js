// Original pixel effects, driven by the actual working state, not a timer pretending work.
export const signatureIcons=['⇶','⚔','☁','◎','♨','✚','▤','⚙','♪','≋'];
export const signatures=['Gomu-Gomu Dispatch','Onigiri Diff','Weather Log','Snipe Test','Mise en Place','Pulse Check','Cio-Fleur Index','Coups de Build','Soul Replay','Current Guard'];
// One effect per crew slot, following the requirements document. Effects only:
// they are layered over the existing sprite. Local origin is the sprite's chest.
export function drawSignature(c,i,x,y,t,scale=1){
 const phase=(t%1200)/1200, wave=Math.sin(phase*Math.PI*2), TAU=Math.PI*2;
 c.save();c.translate(x,y-10);c.scale(scale,scale);c.lineCap='round';
 const r=(x,y,w,h,col)=>{c.fillStyle=col;c.fillRect(Math.round(x),Math.round(y),w,h);};
 const line=(pts,col,w=2)=>{c.strokeStyle=col;c.lineWidth=w;c.beginPath();pts.forEach(([x,y],j)=>j?c.lineTo(x,y):c.moveTo(x,y));c.stroke();};
 const arc=(x,y,rx,ry,col,w=1.5,from=0,to=TAU)=>{c.strokeStyle=col;c.lineWidth=w;c.beginPath();c.ellipse(x,y,rx,ry,0,from,to);c.stroke();};
 const dot=(x,y,rad,col)=>{c.fillStyle=col;c.beginPath();c.arc(x,y,rad,0,TAU);c.fill();};
 switch(i){
 case 0: // Orchestrator: dispatches packets along routes to nodes.
  for(const [j,[nx,ny]] of [[-30,-8],[-20,-27],[22,-27],[31,-6]].entries()){line([[0,-6],[nx,ny]],'#ffd36b88',1);r(nx-3,ny-3,6,6,'#15262e');r(nx-2,ny-2,4,4,'#ffd36b');const k=(phase+j*.25)%1;dot(nx*k,-6+(ny+6)*k,2.5,'#fff6cf');}
  break;
 case 1: // Reviewer: sword slash plus diff lines.
  {const k=Math.min(1,phase*2),end=-2.4+k*3.6;arc(0,-4,24,20,'#e9fff0',3,end-1.3,end);arc(0,-4,19,16,'#7ee89a',2,end-1,end);
  line([[2,-4],[2+Math.cos(end)*24,-4+Math.sin(end)*20]],'#d9e2ea',2);
  for(let j=0;j<3;j++){const yy=-22+j*7,add=j!==1;r(19,yy,18,5,add?'#1f5c38':'#6b2b32');r(21,yy+2,4,1,'#fff');if(add)r(22,yy+1,1,3,'#fff');r(28,yy+2,7,1,add?'#8ff0a8':'#ff9c9c');}}
  break;
 case 2: // Planner: small storm cloud over a map table.
  {r(12,2,24,10,'#8a5b36');r(14,0,20,8,'#efdcae');line([[16,5],[21,2],[26,6],[31,3]],'#b4574a',1);
  const cy=-24+wave;for(const [dx,dy,d] of [[16,0,6],[24,-3,8],[32,0,6]])dot(dx,cy+dy,d,'#dbe9f2');r(14,cy,20,5,'#dbe9f2');
  if(phase<.35||(phase>.55&&phase<.7))line([[25,cy+6],[20,cy+14],[26,cy+13],[21,cy+22]],'#ffe34d',2.5);
  line([[9,4],[13,-14]],'#8ec7e8',2);dot(13,-15,3,'#ffe34d');}
  break;
 case 3: // QA: slingshot aimed at a test target.
  {line([[10,2],[10,-6],[6,-12]],'#b98347',2.5);line([[10,-6],[14,-12]],'#b98347',2.5);
  for(const [d,col] of [[9,'#fff'],[6,'#e2504a'],[3,'#fff'],[1.2,'#e2504a']])dot(38,-12,d,col);
  const k=Math.min(1,phase/.65);if(phase<.65){line([[6,-12],[10-4*(1-k),-9],[14,-12]],'#f3e3bd',1);dot(12+26*k,-11-Math.sin(k*Math.PI)*7,2.5,'#9be36b');}
  else for(let j=0;j<6;j++){const a=j*TAU/6,d=6+(phase-.65)*28;line([[38+Math.cos(a)*d,-12+Math.sin(a)*d],[38+Math.cos(a)*(d+4),-12+Math.sin(a)*(d+4)]],'#ffe34d',1.5);}}
  break;
 case 4: // Builder: leg fire while arranging the payload.
  for(let j=0;j<7;j++){const k=(phase*2+j/7)%1,fx=-12+j*4+Math.sin(k*9+j)*2,h=(1-k)*13+3;c.fillStyle=j%2?'#ff7b2e':'#ffc247';c.globalAlpha=1-k*.6;c.beginPath();c.moveTo(fx-4,12);c.quadraticCurveTo(fx-3,8-h/2,fx,12-h-k*7);c.quadraticCurveTo(fx+4,8-h/2,fx+4,12);c.fill();}
  c.globalAlpha=1;for(let j=0;j<3;j++)r(17,-4-j*6-(j===2?Math.abs(wave)*4:0),12,5,['#d8b074','#e9c995','#f6e0b5'][j]);
  break;
 case 5: // Diagnostics: medical pulse and latency scope.
  arc(0,-2,10+phase*20,8+phase*15,`rgba(255,120,150,${1-phase})`,2);
  r(-19,-25,10,10,'#fff');r(-16,-23,4,6,'#e2455f');r(-17,-22,6,4,'#e2455f');
  {r(9,-27,30,18,'#10262c');const pts=[[11,-18],[17,-18],[20,-24],[23,-12],[26,-18],[37,-18]];line(pts,'#2f6e55',1);const n=Math.max(2,Math.ceil(phase*pts.length));line(pts.slice(0,n),'#8ff0b4',1.5);}
  break;
 case 6: // Researcher: hands bloom and pull documents out of an archive.
  r(16,2,20,11,'#6d4a35');r(16,2,20,3,'#a2764f');r(23,7,6,2,'#f1d9a0');
  for(let j=0;j<3;j++){const k=Math.sin(((phase+j/3)%1)*Math.PI),hx=18+j*8,hy=2-k*(16+j*4);line([[hx,3],[hx-2,hy+6]],'#efbd97',2.5);dot(hx-2,hy+5,2.5,'#efbd97');r(hx-6,hy-7,9,11,'#fff6dc');r(hx-4,hy-4,5,1,'#8b557d');r(hx-4,hy-1,5,1,'#8b557d');dot(hx-20+j*3,hy+10,1.6,'#f2a6d0');}
  break;
 case 7: // Pipeline: meshing gears, sparks and a wrench.
  {const gear=(gx,gy,d,a,col)=>{for(let j=0;j<8;j++){const q=a+j*TAU/8;line([[gx,gy],[gx+Math.cos(q)*(d+3),gy+Math.sin(q)*(d+3)]],col,3);}dot(gx,gy,d,col);dot(gx,gy,d*.4,'#15262e');};
  gear(22,-14,7,phase*TAU,'#7fd8ee');gear(33,-3,4,-phase*TAU*2,'#f6c865');
  line([[-12,-6],[-22,-16-wave*5]],'#c9d3da',3);arc(-24,-18-wave*5,4,4,'#c9d3da',2.5,.2,4.9);
  for(let j=0;j<6;j++){const a=j*1.05,d=5+((phase*3+j/6)%1)*12;r(26+Math.cos(a)*d,-9+Math.sin(a)*d,2,2,'#ffe34d');}}
  break;
 case 8: // Logger: notes floating above a replay timeline.
  line([[-26,14],[26,14]],'#e8f4ff',1.5);for(let j=0;j<6;j++)r(-26+j*10,11,2,6,'#9fc4dc');r(-27+phase*52,9,3,10,'#ffcf50');
  for(let j=0;j<3;j++){const k=(phase+j/3)%1,nx=-22+j*19+Math.sin(k*TAU)*3,ny=-6-k*24;c.globalAlpha=1-k*.6;dot(nx,ny,3.5,'#fff');line([[nx+3,ny],[nx+3,ny-10],[nx+8,ny-7]],'#fff',1.8);}
  break;
 case 9: // Security: water ripples that settle the queue.
  for(let j=0;j<3;j++){const k=(phase+j/3)%1;c.globalAlpha=1-k;arc(0,9,10+k*26,4+k*11,'#6fd8ff',2.5);}
  c.globalAlpha=1;for(let j=0;j<4;j++){r(17+j*7,-12+Math.sin(phase*TAU+j)*(4-j),5,5,j===3?'#a8f0c0':'#8fdcff');}
  break;
 }
 c.restore();
}
// New original red-haired, caped owner sprite; no imported game asset.
export function drawOwner(c,x,y,s,step){
 const r=(a,b,w,h,col)=>{c.fillStyle=col;c.fillRect(Math.round(x+a*s),Math.round(y+b*s),w*s,h*s);};
 r(2,8,12,11,'#282b36');r(1,10,3,9,'#41414d');r(4,13,3,5+step,'#5c483d');r(9,13,3,6-step,'#5c483d');
 r(3,18,5,2,'#28252b');r(9,18,4,2,'#28252b');r(5,8,7,7,'#f2e0c4');r(5,12,7,2,'#8f4e43');r(12,9,2,5,'#d69c75');
 r(4,2,8,6,'#efbb8f');r(3,0,10,3,'#9e333c');r(3,2,2,4,'#a63b44');r(11,2,2,2,'#c34d49');r(5,4,1,1,'#352e36');r(10,4,1,1,'#352e36');r(5,5,2,1,'#a75d58');r(13,13,2,6,'#bfa56f');
}

// Small animated workstation prop, independent of the crew role configuration.
export function drawWorkstation(c,i,x,y,t,s){
 c.save();c.translate(x+12*s,y+2*s);c.scale(s,s);
 const r=(x,y,w,h,col)=>{c.fillStyle=col;c.fillRect(x,y,w,h)};
 r(-2,-4,14,7,'#493b32');r(-3,-8,16,6,'#9e7047');r(-2,-8,14,2,'#e0b47a');
 r(1,-15,9,7,'#263a42');r(2,-14,7,5,['#e9bf77','#94d6a1','#8ed4ed'][i%3]);
 for(let j=0;j<3;j++)r(3,-13+j,Math.max(1,(Math.floor(t/180)+j+i)%5),1,'#29434a');
 c.restore();
}
