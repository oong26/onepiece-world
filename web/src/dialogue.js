// Terminal screen is not a structured provider response. Never invent a reply.
export function cleanScreen(raw){
 return String(raw||'').replace(/\x1b\[[0-?]*[ -/]*[@-~]/g,'').replace(/\x1b\][^\x07\x1b]*(?:\x07|\x1b\\|$)/g,'').replace(/\r/g,'').trim();
}
export function chromeLine(line){
 const x=line.trim();
 return !x||/^[─━═_╭╮╰╯│┌┐└┘╱╲╴╵╶╷\-\s]+$/.test(x)||/^\[hc\] incomplete:/.test(x)||/^(?:[▸▻▶⏵»›❯>]+)?\s*(?:auto mode on|shift\+tab|[?] for shortcuts|\d+% context left|bypass permissions|accept edits|plan mode)/i.test(x);
}
export function latestExcerpt(raw, allBlocks=false){
 const lines=cleanScreen(raw).split('\n');
 let blocks=[],block=null;
 for(const line of lines){
  if(/^\s*[•●]\s+/.test(line)&&!/^\s*[•●]\s+(?:Worked for|Cooked for|Running|Thinking|Tool call)/i.test(line)){if(block?.length)blocks.push(block.join('\n').trim());block=[line.replace(/^\s*[•●]\s+/,'')];continue;}
  if(block){
   if(/^\s*(Worked for|Cooked for|Task:|Role:|Instructions:|[›❯>]|─{3,}|╭|╰)/.test(line)){blocks.push(block.join('\n').trim());block=null;}
   else if(!chromeLine(line))block.push(line.trim());
  }
 }
 if(block?.length)blocks.push(block.join('\n').trim());
 if(blocks.length)return {text:allBlocks?blocks.join('\n\n'):blocks.at(-1),kind:'agent excerpt'};
 return {text:lines.filter(x=>!chromeLine(x)).join('\n'),kind:'terminal excerpt'};
}
export function newScreen(before,after){
 const old=cleanScreen(before),next=cleanScreen(after);
 if(old===next)return '';
 // Match the longest suffix of old lines with the prefix of the new rolling screen.
 const a=old.split('\n'),b=next.split('\n');
 for(let n=Math.min(a.length,b.length);n>0;n--){
  if(a.slice(-n).join('\n')===b.slice(0,n).join('\n'))return b.slice(n).join('\n');
 }
 // TUI redrew in place; don't claim that old lines are a new response.
 return null;
}
export function errorMessage(body,status){
 const value=body?.error??body?.message??body;
 return typeof value==='string'&&value?value: value&&typeof value==='object'?JSON.stringify(value):'HTTP '+status;
}

export function turnDelta(before,after,prompt){
 const old=cleanScreen(before),next=cleanScreen(after);
 if(old===next)return '';
 const marker='Task: '+String(prompt||'').split('\n')[0].trim();
 if(marker.length>6){
  const rows=next.split('\n'),prior=old.split('\n');
  const has=line=>line.trim()===marker;
  if(rows.filter(has).length>prior.filter(has).length){
   const index=rows.findLastIndex(has);
   return rows.slice(index+1).join('\n');
  }
 }
 return newScreen(old,next);
}


// Older releases stored a line-oriented transcript, not message objects.
// Preserve only its explicitly marked owner/agent excerpts, mark migrated
// entries as legacy (no inferred timestamps), retain original in diagnostics.
export function legacyMessages(raw){
 const out=[];let entry=null;
 for(const line of String(raw||'').split('\n')){
  const match=line.match(/^(Owner|Agent excerpt): (.*)$/);
  if(match){if(entry&&entry.text.trim())out.push(entry);entry={role:match[1]==='Owner'?'owner':'agent',text:match[2],at:null,legacy:true};}
  else if(/^Agent: |^Error: /.test(line)){if(entry&&entry.text.trim())out.push(entry);entry=null;}
  else if(entry)entry.text+='\n'+line;
 }
 if(entry&&entry.text.trim())out.push(entry);
 return out.map(m=>({...m,text:m.text.trim()})).slice(-200);
}

// Recover Claude assistant turns from screen captures, not provider transcripts.
export function claudeTurns(raw){
 const out=[];let current=null,tools=[];
 const flush=()=>{if(!current)return;const text=current.lines.join('\n').trim();if(text){const id=text.split('\n')[0].trim();const old=out.findIndex(x=>x.id===id);const item={id,text,tools:current.tools,at:current.at||null};if(old<0)out.push(item);else if(text.length>=out[old].text.length)out[old]=item;}current=null;};
 for(const line of cleanScreen(raw).split('\n')){
  const s=line.trim();
  if(/[▐▛▜▝▝].*Claude Code|^❯|^※ recap:/.test(s)){flush();tools=[];continue;}
  const done=s.match(/^[✻✽✶✳].*?done\s+(.+)$/);if(done){if(current)current.at=done[1];flush();continue;}
  if(/^(?:Searched for|Called crew|Read \d+|Ran \d+|Searching for).*?(?:ctrl\+o|times|files?)/i.test(s)){tools.push(s);continue;}
  if(/^⏺\s+/.test(s)){flush();current={lines:[s.replace(/^⏺\s+/, '')],tools};tools=[];continue;}
  if(current&&!/^\[hc\]|^▸▸/.test(s))current.lines.push(line.replace(/^  /,''));
 }
 flush();return out;
}
