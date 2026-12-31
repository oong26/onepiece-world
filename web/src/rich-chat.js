// Safe DOM-only renderer for the Markdown subset and Claude terminal tables.
export function renderRich(node,text,links){
 const make=(tag,parent,value)=>{const e=document.createElement(tag);if(value!==undefined)e.textContent=value;parent.append(e);return e;};
 const inline=(parent,value)=>{let pos=0;for(const m of value.matchAll(/\*\*([^*]+)\*\*|`([^`]+)`/g)){links(parent,value.slice(pos,m.index));if(m[1])links(make('strong',parent),m[1]);else links(make('code',parent),m[0]);pos=m.index+m[0].length;}links(parent,value.slice(pos));};
 const lines=text.split('\n');let list=null;
 for(let i=0;i<lines.length;i++){
  const s=lines[i].trim();if(!s){list=null;continue;}
  if(/^```/.test(s)){const code=[];while(++i<lines.length&&!/^```/.test(lines[i].trim()))code.push(lines[i]);make('code',make('pre',node),code.join('\n'));list=null;continue;}
  if(/^┌/.test(s)||(/^\|/.test(s)&&/^\|?\s*:?-{3}/.test(lines[i+1]?.trim()||''))){const rows=[];let row=null;const ascii=s.startsWith('┌');if(!ascii)i--;while(++i<lines.length){const l=lines[i].trim();if(/^└/.test(l))break;if(/^├/.test(l)){row=null;continue;}if(/^\|?\s*:?-{3}/.test(l))continue;if(!(ascii?l.startsWith('│'):l.startsWith('|'))){i--;break;}const cells=l.slice(1,l.endsWith(ascii?'│':'|')?-1:undefined).split(ascii?'│':'|').map(x=>x.trim());if(ascii&&row&&row.length===cells.length)cells.forEach((v,j)=>row[j]+=' '+v);else{row=cells;rows.push(row);}}const table=make('table',make('div',node));table.parentNode.className='rich-table';rows.forEach((r,n)=>{const tr=make('tr',table);r.forEach(c=>inline(make(n?'td':'th',tr),c));});list=null;continue;}
  const bullet=s.match(/^([-*•]|\d+\.)\s+(.*)$/);if(bullet){const tag=/\d/.test(bullet[1])?'ol':'ul';if(!list||list.tagName.toLowerCase()!==tag)list=make(tag,node);inline(make('li',list),bullet[2]);continue;}list=null;
  const h=s.match(/^(#{1,6})\s+(.*)$/);if(h){inline(make('h'+Math.min(6,h[1].length+2),node),h[2]);continue;}
  const p=make('p',node);inline(p,s);
 }
}
