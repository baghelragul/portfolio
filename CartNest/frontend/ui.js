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
const catalog = ["Linen journal", "Studio tote", "Brass bookmark", "Ceramic mug", "Pocket notebook", "Canvas shopper", "Copper marker", "Tea cup", "Sketch pad", "Weekend bag", "Steel page clip", "Espresso cup", "Travel diary", "City carryall", "Oak bookmark", "Coffee tumbler", "Grid planner", "Market bag", "Leaf page clip", "Stoneware mug", "Recipe book", "Cotton tote", "Brass page clip", "Clay cup", "Daily planner", "Beach tote", "Silver marker", "Enamel mug", "Drawing book", "Book bag", "Wooden marker", "Tall latte mug"];
let cart, favorites=[], search='', sorting='original', savedOnly=false;
const steps=['Placed','Packed','Shipped','Delivered'];
function filterProducts(){
  const grid=el('products');
  let count=0;
  for(const item of grid.children){
    item.hidden=!item.dataset.name.toLowerCase().includes(search.toLowerCase().trim()) || (savedOnly&&!favorites.includes(+item.dataset.id));
    if(!item.hidden)count++;
  }
  el('count').textContent=count+' matches';
}
document.addEventListener('input',e=>{if(e.target.id==='query'){search=e.target.value;filterProducts()}});
document.addEventListener('change',e=>{if(e.target.id==='sort'){sorting=e.target.value;run(render)}});
function picture(p){
 const i=catalog.indexOf(p.name), color=['#1d6966','#bf552e','#9c6e24','#5452a9','#193c68','#ae3861','#19744d','#785436'][Math.floor(i/4)]||'#314970';
 const shape=[
 '<rect x="95" y="19" width="108" height="123" rx="6"/><path d="M110 20v120 M120 48h64 M120 56h45" stroke="white" stroke-width="2"/>',
 '<path d="M85 54h130l-10 89H95z"/><path d="M121 72V42a29 29 0 0 1 58 0V72" stroke-width="8" stroke="currentColor" fill="none"/><circle cx="150" cy="101" r="17" fill="white"/>',
 '<path d="M120 14h60v134l-30-21-30 21z"/><circle cx="150" cy="41" r="9" fill="white"/>',
 '<circle cx="204" cy="88" r="28" fill="none" stroke="currentColor" stroke-width="13"/><path d="M85 45h115v58q0 35-40 35h-35q-40 0-40-35z"/><ellipse cx="142" cy="45" rx="57" ry="10" fill="#fff9"/>'
 ];
 return '<svg aria-hidden="true" viewBox="0 0 300 165" fill="'+color+'" color="'+color+'"><ellipse cx="150" cy="145" rx="87" ry="7" fill="#14234218"/><g transform="rotate(-7 150 80)">'+(shape[i%4]||'<rect x="100" y="40" width="100" height="100"/>')+'</g></svg>';
}
const money=n=>'₹'+n.toLocaleString('en-IN');
async function submitForm(f,d){
  const payload={price:Number(d.price),stock:Number(d.stock)};
  if(d.name)payload.name=d.name;
  await api(f.dataset.id?'products/'+f.dataset.id:'products',f.dataset.id?'PATCH':'POST',payload);
}
async function change(action,id){
  if(action==='toggle'){savedOnly=!savedOnly;return}
  if(action==='save')return api('wishlist',favorites.includes(id)?'DELETE':'PUT',{product:id});
  if(action==='advance')return api('orders/'+id+'/advance','POST',{step:+el('next'+id).value});
  if(action==='archive')return api('products/'+id,'DELETE');
  if(action==='order')return api('orders','POST',{total:cart.total});
  const qty=cart.items.find(i=>i.id===id)?.qty||0;
  await api('cart','PUT',{product:id,qty:action==='add'?qty+1:qty-1});
}
async function render(){
  const products=await api('products'), orders=await api('orders');
  const admin=user.role==='admin';
  cart=await api('cart');
  favorites=await api('wishlist');
  if(sorting!=='original')products.sort((a,b)=>(a.price-b.price)*(sorting==='low'?1:-1));
  let html=admin?'<section><b>'+money(orders.reduce((s,o)=>s+o.total,0))+'</b> demo sales / '+orders.length+' orders / '+products.filter(p=>p.active&&p.stock<5).length+' low stock</section>':
    '<nav><a href="#cart">Cart ('+cart.items.reduce((a,i)=>a+i.qty,0)+')</a> <a href="#orders">Orders</a> '+btn(savedOnly?'Show all':'Wishlist ('+favorites.length+')','toggle')+'</nav>';
  html+='<section class="tools"><input id="query" aria-label="Search products" placeholder="Search products" value="'+esc(search)+'"><select id="sort" aria-label="Sort"><option value="original">Featured</option><option value="low">Price: low first</option><option value="high">Price: high first</option></select><span id="count"></span>'+btn('Refresh','refresh')+'</section>';
  if(admin)html+='<form>'+input('name','New product')+input('price','Price ₹','number')+input('stock','Stock','number')+'<button>Create product</button></form>';
  html+='<div class="grid" id="products">'+products.map(p=>`<article data-name="${esc(p.name).replaceAll('"','&quot;')}" data-id="${p.id}">${picture(p)}<small>NO. ${p.id} / ${p.active?p.stock+' available':'Archived'}</small><h2>${esc(p.name)}</h2><strong>${money(p.price)}</strong>
  ${admin?'<form data-id="'+p.id+'">'+input('price','Price ₹','number',p.price)+input('stock','Stock','number',p.stock)+'<button>Save & activate</button></form>'+(p.active?btn('Archive','archive',p.id):''):(p.stock?btn('Add to cart','add',p.id):'Sold out')+btn(favorites.includes(p.id)?'Saved':'Save','save',p.id)}</article>`).join('')+'</div>';
  if(!admin)html+='<h2 id="cart">Your cart</h2><section>'+cart.items.map(i=>`<p>${esc(i.name)} · ${money(i.price*i.qty)} ${btn('−','minus',i.id)} ${i.qty} ${btn('+','add',i.id)}</p>`).join('')+(cart.total?btn('Place demo order · '+money(cart.total),'order'):'Your cart is empty.')+'</section>';
  html+='<h2 id="orders">Orders</h2>'+ (orders.map(o=>`<section>#${o.id} <small>${steps[o.step]}</small> ${admin&&o.step<3?'<input type="hidden" id="next'+o.id+'" value="'+(o.step+1)+'">'+btn('Mark '+steps[o.step+1],'advance',o.id):''} · ${new Date(o.created*1000).toLocaleString()} · ${money(o.total)}<p>${o.items.map(i=>esc(i.name)+' × '+i.qty).join(', ')}</p></section>`).join('')||'No orders yet.');
  show(admin?'Inventory':'The collection',html);
  el('sort').value=sorting;filterProducts();
}
