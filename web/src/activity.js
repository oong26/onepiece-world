// Derive visible activity exclusively from live Core metadata.
// One avatar per crew member, with the most urgent conversation represented.
const rank={blocked:6,working:5,done:4,idle:3,unknown:2,'scope mismatch':1,'directory changed':1,closed:0};
export const activityLabels={blocked:'Needs you',working:'Working',done:'Done',idle:'Idle',unknown:'Unknown','scope mismatch':'Unavailable','directory changed':'Unavailable',closed:'Closed',unassigned:'Unassigned'};
export function crewActivity(records,worker,unavailable=false){
 const all=(records||[]).filter(r=>r.worker===worker);
 if(unavailable)return {status:'unknown',count:0,record:null};
 const sorted=[...all].sort((a,b)=>(rank[b.status]??1)-(rank[a.status]??1)||Number(b.active)-Number(a.active)||b.created-a.created);
 return {status:sorted[0]?.status||'unassigned',count:all.filter(x=>['working','blocked','idle','done'].includes(x.status)).length,record:sorted[0]||null};
}
export function needsAttention(rooms){
 return Object.values(rooms||{}).flat().filter(r=>r.status==='blocked').sort((a,b)=>a.workspace.localeCompare(b.workspace)||a.worker-b.worker||a.address.localeCompare(b.address));
}
