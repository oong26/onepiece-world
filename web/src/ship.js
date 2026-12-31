// Original pixel-art vessel. The map definition is deliberately independent of
// the character atlas and runtime configuration. Coordinates are logical pixels.
export const defaultMap={
  width:960,height:480,name:'Custom pirate ship',
  deck:[[100,136],[168,92],[682,92],[792,124],[862,190],[896,240],[862,290],[792,356],[682,388],[168,388],[100,344],[76,240]],
  stations:Array.from({length:10},(_,i)=>({x:225+(i%5)*112,y:i<5?164:296})),
  obstacles:[{x:120,y:204,w:48,h:72},{x:773,y:199,w:62,h:82},{x:452,y:210,w:56,h:60},...Array.from({length:5},(_,i)=>({x:208+i*112,y:115,w:72,h:45})),...Array.from({length:5},(_,i)=>({x:208+i*112,y:348,w:72,h:25}))],
  spawn:{x:392,y:224}
};
function pointInPolygon(x,y,p){let inside=false;for(let i=0,j=p.length-1;i<p.length;j=i++){const [xi,yi]=p[i],[xj,yj]=p[j];if((yi>y)!==(yj>y)&&x<(xj-xi)*(y-yi)/(yj-yi)+xi)inside=!inside;}return inside;}
export function walkable(map,x,y){return [[-9,0],[9,0],[0,-8],[0,8]].every(([a,b])=>[map.deck,...(map.extraDecks||[])].some(poly=>pointInPolygon(x+a,y+b,poly)))&&!map.obstacles.some(o=>x+8>o.x&&x-8<o.x+o.w&&y+7>o.y&&y-7<o.y+o.h);}
export function validateMap(m){
 const validPoint=p=>Array.isArray(p)&&p.length===2&&p.every(Number.isFinite);
 if(!m||m.width!==960||!Number.isInteger(m.height)||m.height<400||m.height>800||!Array.isArray(m.deck)||m.deck.length<3||!m.deck.every(validPoint)||!Array.isArray(m.stations)||m.stations.length!==10||!m.stations.every(p=>Number.isFinite(p.x)&&Number.isFinite(p.y))||!Array.isArray(m.obstacles)||!m.obstacles.every(o=>[o.x,o.y,o.w,o.h].every(Number.isFinite)&&o.w>0&&o.h>0)||(m.spriteScale!==undefined&&(!Number.isFinite(m.spriteScale)||m.spriteScale<1||m.spriteScale>3))||!m.spawn||!Number.isFinite(m.spawn.x)||!Number.isFinite(m.spawn.y))throw Error('Invalid map layout.');
 if(m.deck.some(([x,y])=>x<0||x>960||y<0||y>m.height)||!walkable(m,m.spawn.x,m.spawn.y)||!m.stations.every(p=>walkable(m,p.x+8*(m.spriteScale||2),p.y+19*(m.spriteScale||2))))throw Error('Map coordinates or stations are outside walkable deck.');
 return m;
}
export function drawOcean(c,t){c.fillStyle='#1d637d';c.fillRect(0,0,960,480);for(let j=0;j<15;j++)for(let i=0;i<23;i++){let x=(i*43+j*19+t/120)%990-15,y=j*34+8;c.fillStyle='#2b7f95';c.fillRect(x,y,18,2);c.fillStyle='#79b7bd';c.fillRect(x+5,y+3,7,2);}}
export function drawShip(c,map){
 const r=(x,y,w,h,col)=>{c.fillStyle=col;c.fillRect(x,y,w,h)};
 const poly=(p,col,stroke,width=1)=>{c.beginPath();p.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));c.closePath();if(col){c.fillStyle=col;c.fill()}if(stroke){c.strokeStyle=stroke;c.lineWidth=width;c.stroke()}};
 const offset=(p,dx,dy)=>p.map(([x,y])=>[x+dx,y+dy]);
 const deck=map.deck;
 // Wake, substantial hull, gold rail, inner deck boards.
 poly(offset(deck,0,18),'#174255','#9bcbd0',6);poly(offset(deck,0,12),'#432a29','#2a3437',7);poly(offset(deck,0,7),'#8c5139','#4e3429',5);poly(deck,'#d5aa69','#573d32',16);
 c.save();poly(deck);c.clip();
 r(65,79,850,320,'#c79958');
 for(let y=84;y<400;y+=12){r(64,y,850,1,'#9b693d');r(64,y+1,850,1,'#e1b977');for(let x=72+(y%24)*4;x<900;x+=61){r(x,y+2,1,10,'#97663e');}}
 poly(deck,null,'#e5c18a',10);poly(deck,null,'#92613b',3);
 // Rail posts, raised platforms, navigation wheel.
 for(let x=180;x<=716;x+=42){r(x,94,6,12,'#684333');r(x+1,94,4,6,'#f4d29a');r(x,374,6,11,'#684333');r(x+1,375,4,6,'#f4d29a');}
 function box(x,y,w,h,color='#a46c44'){r(x+3,y+4,w,h,'#72503c');r(x,y,w,h,color);r(x+2,y+2,w-4,3,'#e5ba76');r(x,y+h-4,w,4,'#714a32');}
 function desk(x,y,i){box(x,y,72,26);r(x+8,y+7,21,12,'#f4deaa');r(x+11,y+10,14,2,'#9f8461');r(x+42,y+5,22,16,'#384a4a');r(x+45,y+7,16,10,'#73b9b0');r(x+24,y+29,24,11,'#72503c');if(i%2===0){r(x+8,y+20,4,4,'#385f5a');}}
 for(let i=0;i<5;i++){desk(208+i*112,116,i);desk(208+i*112,348,i+5);}
 // Stern chart room, storage barrels, bow observation platform.
 box(116,194,54,89,'#735843');r(121,200,44,77,'#315a59');r(126,205,34,27,'#aac6a1');r(131,210,24,17,'#e9d0a2');r(126,240,34,28,'#477b79');
 for(let j=0;j<3;j++){box(173,116+j*19,20,16,'#a97848');r(177,119+j*19,12,3,'#63503b');}
 box(764,192,75,91,'#aa7042');r(771,199,61,76,'#b58a53');
 c.strokeStyle='#5e3d29';c.lineWidth=5;c.beginPath();c.arc(802,238,19,0,Math.PI*2);c.stroke();for(let i=0;i<8;i++){const a=i*Math.PI/4;c.beginPath();c.moveTo(802,238);c.lineTo(802+24*Math.cos(a),238+24*Math.sin(a));c.stroke();}r(797,233,10,10,'#e8c07a');
 // Central mast and rug; small folded canvas canopy rather than an obstructing sail.
 r(447,205,66,72,'#8f5544');r(451,209,58,64,'#d1a75f');r(468,218,24,45,'#684834');r(473,220,14,42,'#997143');r(454,231,52,9,'#7c5734');r(460,213,40,5,'#efe2b6');
 for(const [x,y] of [[177,337],[740,130],[740,338]]){box(x,y,19,17,'#967048');r(x+2,y+2,15,5,'#e1bc77');}
 c.restore();
 // Bow ornament: original compass medallion, not a replica figurehead.
 poly([[853,221],[882,227],[899,240],[882,253],[853,259]],'#d2a35e','#624732',3);r(867,236,18,8,'#795039');r(874,230,4,20,'#795039');
}
