// Pure label layout: higher priority is placed first; labels that cannot fit stay hidden.
const overlaps=(a,b,g=2)=>a.x<b.x+b.w+g&&a.x+a.w+g>b.x&&a.y<b.y+b.h+g&&a.y+a.h+g>b.y;
export function placeLabels(items,bounds){
 const boxes=[],placed=[];
 for(const item of [...items].sort((a,b)=>b.priority-a.priority)){
  const {w}=item,h=16,side=w/2+14;
  for(const [dx,dy] of [[0,0],[0,-17],[0,-34],[-side,10],[side,10],[0,46],[-side,-10],[side,-10]]){
   const box={x:item.x+dx-w/2,y:item.y+dy-12,w,h};
   if(box.x<bounds.x||box.y<bounds.y||box.x+w>bounds.x+bounds.w||box.y+h>bounds.y+bounds.h||boxes.some(b=>overlaps(box,b)))continue;
   boxes.push(box);placed.push({...item,box});break;
  }
 }
 return placed;
}
