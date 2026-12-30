// Original pixel effects, driven by the actual working state, not a timer pretending work.
export const signatures=['Gomu-Gomu Dispatch','Onigiri Diff','Weather Log','Snipe Test','Mise en Place','Pulse Check','Cio-Fleur Index','Coups de Build','Soul Replay','Current Guard'];
export function drawSignature(c,i,x,y,t,scale=1){
 const phase=(t%1200)/1200, wave=Math.sin(phase*Math.PI*2), step=Math.floor(t/150)%8;
 c.save();c.translate(x,y-10);c.scale(scale,scale);
 const r=(x,y,w,h,col)=>{c.fillStyle=col;c.fillRect(Math.round(x),Math.round(y),w,h);};
 const line=(x,y,x2,y2,col,w=2)=>{c.strokeStyle=col;c.lineWidth=w;c.beginPath();c.moveTo(x,y);c.lineTo(x2,y2);c.stroke();};
 const ring=(x,y,r,col)=>{c.strokeStyle=col;c.lineWidth=1.5;c.beginPath();c.arc(x,y,r,0,Math.PI*2);c.stroke();};
 switch(i){
 case 0:{const reach=8+Math.abs(wave)*22;line(5,-6,reach,-12,'#e9ae78',4);r(reach-2,-15,7,6,'#f8ce9a');r(-reach,-5,8,6,'#f8ce9a');line(-5,-3,-reach+4,-3,'#e9ae78',3);break;}
 case 1:for(let j=0;j<3;j++){const a=phase*Math.PI*2+j*1.7;line(Math.cos(a)*8,Math.sin(a)*8,Math.cos(a)*25,Math.sin(a)*25,'#b6f4bb',2);line(Math.cos(a)*16,Math.sin(a)*16,Math.cos(a)*26,Math.sin(a)*26,'#fff9dc',1);}break;
 case 2: for(let j=0;j<3;j++)r(9+j*6,-24+Math.abs(wave)*3,9,4,'#c5f1f4');line(20,-19,15,-10,'#f5df69',2);line(15,-10,21,-11,'#f5df69',2);break;
 case 3: ring(20,-13,8,'#e5bd79');line(9,-13,31,-13,'#e5bd79',1);line(20,-24,20,-2,'#e5bd79',1);r(7+step*3,-14,3,3,'#f5e4ad');break;
 case 4: r(12,-3,18,5,'#4a3532');line(28,-1,34,-6,'#e7bf80',2);for(let j=0;j<3;j++)r(14+j*5,-8-(step+j)%5*2,3,4,j%2?'#ffcb68':'#ef8d55');break;
 case 5: r(12,-20,24,14,'#203c43');line(14,-13,19,-13,'#97e1ad');line(19,-13,22,-19,'#97e1ad');line(22,-19,25,-9,'#97e1ad');line(25,-9,29,-13,'#97e1ad');r(29,-14,2+step%4,2,'#b2f4ce');break;
 case 6:for(let j=0;j<5;j++){const a=phase*Math.PI*2+j*Math.PI*2/5;r(Math.cos(a)*24-2,Math.sin(a)*12-10,4,4,'#d7a8ef');}r(10,-4,14,8,'#e7d6ad');line(17,-4,17,4,'#8b557d',1);break;
 case 7:for(let j=0;j<4;j++){const a=phase*6.28+j*1.57;line(16,-10,16+Math.cos(a)*11,-10+Math.sin(a)*11,'#f6c865',2);}ring(16,-10,6,'#9be5e8');r(13,-13,6,6,'#487d91');break;
 case 8:for(let j=0;j<3;j++){const yy=-8-((step+j*3)%8)*3,xx=11+j*8;r(xx,yy,4,3,'#c8eafa');line(xx+3,yy,xx+3,yy-6,'#c8eafa',1);line(xx+3,yy-6,xx+7,yy-4,'#c8eafa',1);}break;
 case 9:for(let j=0;j<3;j++)ring(0,0,8+((phase+j/3)%1)*20,'#77d4ed');break;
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
