const el=id=>document.getElementById(id);
const esc=value=>String(value).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;');
let user, area='';
async function api(path,method='GET',data){
  const r=await fetch('/api/'+path,{method,headers:{'Content-Type':'application/json',Authorization:'Bearer '+(user?.token||'')},body:JSON.stringify(data)});
  const result=await r.json();
  if(!r.ok) throw Error(result.error);
  return result;
}
const btn=(text,action,id=0)=>`<button data-action="${action}" data-id="${id}">${text}</button>`;
const input=(name,label,type='text',value='')=>`<label>${label}<input name="${name}" type="${type}" value="${esc(value)}" required></label>`;
function show(title,html){
  el('auth').hidden=true;
  el('account').innerHTML=esc(user.name)+' / '+user.role+' '+btn('Sign out','logout');
  el('page').innerHTML='<h1>'+title+'</h1>'+html;
}
async function run(fn){
  el('msg').textContent='';
  try{await fn()}catch(e){el('msg').textContent=e.message;window.scrollTo(0,0)}
}
document.addEventListener('submit',e=>{
  e.preventDefault();
  const f=e.target, data=Object.fromEntries(new FormData(f));
  run(async()=>{
    if(f.id==='auth'){
      user=await api(e.submitter.value,'POST',data);
      f.reset();
    }else await submitForm(f,data);
    await render();
  });
});
document.addEventListener('click',e=>{
  const {action,id}=e.target.dataset;
  if(!action)return;
  if(action==='logout')return location.reload();
  run(async()=>{if(action!=='refresh')await change(action,Number(id)); await render()});
});
let state='';
document.addEventListener('change',event=>{
  if(event.target.id==='state'){state=event.target.value;run(render)}
});
function deadline(d){
  if(!['Open','Requested','Approved'].includes(d.state))return '';
  const minutes=Math.max(0,Math.ceil((d.deadline*1000-Date.now())/60000));
  return '<small class="'+(minutes<=60?'urgent':'')+'">'+Math.floor(minutes/60)+'h '+minutes%60+'m left</small>';
}
async function submitForm(f,d){
  if(f.id==='search'){area=d.area;return}
  await api('donations','POST',{...d,portions:Number(d.portions),deadline:Date.parse(d.deadline)/1000});
  area='';
}
async function change(action,id){
  if(action==='clear'){area='';return}
  await api('donations/'+id+'/'+action,'POST',{});
}
async function render(){
  const all=await api('donations?area='+encodeURIComponent(area));
  const list=all.filter(d=>!state||d.state===state);
  const role=user.role;
  let html='<section><b>'+all.filter(d=>d.state==='Collected').reduce((n,d)=>n+d.portions,0)+'</b> portions collected in this area / '+all.filter(d=>d.state==='Open').length+' open listings</section>';
  if(role==='admin'){
    const stats=await api('dashboard');
    const total=stats.counts.reduce((s,r)=>s+r.portions,0);
    html+='<section><h2>Portions by status · all areas</h2>'+stats.counts.map(r=>'<p>'+r.state+' · '+r.portions+'</p><progress aria-label="'+r.state+'" max="'+total+'" value="'+r.portions+'"></progress>').join('')+'</section>';
    html+='<section>'+stats.users.map(s=>esc(s.role)+' · '+s.total).join(' / ')+'</section><div class="grid">'+stats.counts.map(s=>`<article><small>${s.state}</small><h2>${s.portions} portions</h2>${s.listings} listings</article>`).join('')+'</div>';
  }
  if(role==='donor')html+='<form>'+input('food','Food description')+input('area','Locality, city')+input('portions','Portions','number')+input('deadline','Pickup before (local time)','datetime-local')+'<button>List donation</button></form>';
  html+='<label>Pickup status<select id="state"><option value="">All statuses</option>'+['Open','Requested','Approved','Collected','Expired','Cancelled'].map(t=>'<option '+(state===t?'selected':'')+'>'+t+'</option>').join('')+'</select></label>';
  html+='<form id="search"><label>Area or city<input name="area" placeholder="Navrangpura" value="'+esc(area)+'"></label><button>Search</button></form>'+btn('All areas','clear')+btn('Refresh','refresh');
  html+='<div class="grid">'+list.map(d=>{
    let actions=[];
    if(role==='ngo')actions=({Open:['request'],Requested:['release'],Approved:['collect']})[d.state]||[];
    if(role==='donor'&&d.state==='Requested')actions=['approve','reject'];
    if(role!=='ngo'&&['Open','Requested','Approved'].includes(d.state))actions.push('cancel');
    return `<article>${deadline(d)} <small>${d.state} / #${d.id}</small><h2>${esc(d.food)}</h2><strong>${d.portions} portions</strong><p>${esc(d.area)}<br>By ${new Date(d.deadline*1000).toLocaleString()}</p><p>Donor · ${esc(d.donor_name)}<br>NGO · ${esc(d.ngo_name||'Unassigned')}</p>${actions.map(a=>btn(({request:'Request pickup',collect:'Confirm collection'})[a]||a,a,d.id)).join('')}</article>`;
  }).join('')+'</div>';
  show(({admin:'Community dashboard',ngo:'Find a pickup',donor:'Your donations'})[role],html.replace('<div class="grid"></div>','')+(list.length?'':'No matching donations. Try another area or refresh.'));
}
