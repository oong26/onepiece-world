// UI eligibility is advisory; the server revalidates all authority and scope.
export function handoverEligible(workspace,infos){
 return infos.filter(r=>workspace.allowed.includes(r.id)&&r.enabled!==false&&
  ['captain','tools','structured','isolation','cancellation'].every(k=>r[k]===true));
}
export function handoverPayload(scope,target,action,ticket){
 if(!['handover_preview','handover_confirm','handover_cancel'].includes(action)||
    !Number.isInteger(scope.epoch)||scope.epoch<1||!scope.source||!scope.id||!scope.repo||!scope.workspace||
    !target.runtime||typeof target.model!=='string')throw Error('Invalid handover scope or target');
 const request={action,workspace:scope.workspace,repo:scope.repo,id:scope.id,source:scope.source,
                epoch:scope.epoch,runtime:target.runtime,model:target.model};
 if(action!=='handover_preview'){
  if(!ticket)throw Error('Preview the handover before confirmation or cancellation');
  request.ticket=ticket;
  if(action==='handover_confirm')request.confirm=true;
 }
 return request;
}
