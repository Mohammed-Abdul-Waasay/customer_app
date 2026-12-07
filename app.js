"use strict";
const $ = selector => document.querySelector(selector);
const $$ = selector => [...document.querySelectorAll(selector)];
const esc = value => String(value).replace(/[&<>"']/g, char => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
const money = cents => new Intl.NumberFormat("en-AE", {style:"currency",currency:"AED"}).format(cents / 100);
const rangeText = (fish, factor, unit="") => `${fish[factor+"_min"]}–${fish[factor+"_max"]}${unit}`;
const defaults = {tank_min:20,tank_max:200,temp_min:20,temp_max:28,ph_min:6,ph_max:8.2,budget_min:0,budget_max:80,zone:"any"};
let state = null, view = "overview", busy = false, query = "", sort = "price_cents", method = "bfs", start = null, basketPosition = 0;
const viewTitles={overview:"Overview",shop:"Fish library",match:"Matchmaker",basket:"My basket",orders:"My requests",care:"Care schedule",lab:"CLO Lab"};
let discoveryGeneration = 0, matchGeneration = 0;

function notify(message, error=false) {
  $("#message").textContent = message;
  $("#message").classList.toggle("error",error);
}
function setBusy(value) {
  busy = value;
  document.body.classList.toggle("busy",value);
  $("main").setAttribute("aria-busy",String(value));
}
async function request(path, body) {
  const response = await fetch(path, body === undefined ? {cache:"no-store"} : {
    method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(body)
  });
  let data;
  try { data = await response.json(); }
  catch { throw new Error("The customer API did not return JSON. Check that the backend is running and /api requests reach the Python function."); }
  if (!response.ok) throw new Error(data.error || "This request could not be completed.");
  return data;
}
async function attempt(callback) {
  try { await callback(); }
  catch(error) { notify(error.message,true); }
}
function needsSummary() {
  const n=state.needs;
  return `${rangeText(n,"tank"," L")} · ${rangeText(n,"temp"," °C")} · pH ${rangeText(n,"ph")} · ${n.zone==="any"?"Any zone":n.zone+" zone"} · ${money(Math.round(n.budget_min*100))}–${money(Math.round(n.budget_max*100))} per fish`;
}
function fillNeeds() {
  for (const [key,value] of Object.entries(state.needs)) $("#needs-form").elements.namedItem(key).value=value;
}
function formNeeds() { return Object.fromEntries(new FormData($("#needs-form")).entries()); }
function updateBadge() { $("#basket-badge").textContent=state.basket.reduce((sum,item)=>sum+item.quantity,0); }
async function go(next) {
  if(!state || !Object.hasOwn(viewTitles,next)) return;
  view=next;
  $("#workspace-title").textContent=viewTitles[view];
  $$(".view").forEach(section=>section.hidden=section.id!=="view-"+view);
  $$("[data-view]").forEach(button=>button.classList.toggle("active",button.dataset.view===view));
  $$("nav [data-view]").forEach(button=>button.setAttribute("aria-current",button.dataset.view===view?"page":"false"));
  await render();
}
async function render() {
  updateBadge();
  const renderer={overview:renderOverview,shop:renderShop,match:renderMatch,basket:renderBasket,orders:renderOrders,care:renderCare,lab:renderLab}[view];
  await renderer();
}
async function action(actionName, values={}) {
  if(busy) return false;
  setBusy(true);
  try {
    state=await request("/api/action",{action:actionName,version:state.version,...values});
    fillNeeds();
    await render();
    return true;
  } finally { setBusy(false); }
}
function fishArt(fish) {
  const color=/^#[a-f0-9]{6}$/i.test(fish.color)?fish.color:"#74b7ac";
  const stripes=fish.id%3===0?'<path d="M110 46v51m20-58v64m20-61v58" stroke="#fff" stroke-width="5" opacity=".45"/>':fish.id%3===1?'<path d="M86 70h91" stroke="#fff" stroke-width="5" opacity=".55"/>':"";
  return `<svg viewBox="0 0 250 145" aria-hidden="true"><ellipse cx="128" cy="121" rx="64" ry="5" fill="#cbdcda" opacity=".4"/><path d="M81 70 35 38v64z" fill="${color}" opacity=".85"/><path d="M89 53q30-35 56-13l-14 20M106 90l23 27 18-28" fill="${color}" opacity=".7"/><path d="M69 70q56-63 131 0-75 63-131 0z" fill="${color}"/>${stripes}<circle cx="176" cy="62" r="5" fill="#183d45"/><circle cx="177" cy="60" r="1.5" fill="white"/><path d="m148 71-19 15 1-24z" fill="#fff" opacity=".25"/></svg>`;
}
function specs(fish) {
  return `<dl class="fish-specs"><div><dt>Tank range</dt><dd>${rangeText(fish,"tank"," L")}</dd></div><div><dt>Temperature</dt><dd>${rangeText(fish,"temp"," °C")}</dd></div><div><dt>Water pH</dt><dd>${rangeText(fish,"ph")}</dd></div><div><dt>Swimming zone</dt><dd>${esc(fish.zone)}</dd></div></dl>`;
}
function canAdd(fish) {
  return fish.stock > (state.basket.find(item=>item.id===fish.id)?.quantity || 0);
}
function renderOverview() {
  const available=state.catalogue.filter(f=>f.stock>0),care=state.care;
  const quantity=state.basket.reduce((sum,item)=>sum+item.quantity,0);
  const stats=[
    ["Species in shop",available.length,"available in the demo catalogue","shop"],
    ["Fish in my basket",quantity,`${money(state.basket_total_cents)} estimated total`,"basket"],
    ["My requests",state.orders.length,"saved in this customer session","orders"],
    ["Care progress",`${care.index} / ${care.tasks.length}`,`${care.cycles} full cycles completed`,"care"]
  ];
  $("#overview-stats").innerHTML=stats.map(([label,value,note,target])=>`<button class="stat-card" data-view="${target}"><span>${label}</span><strong>${value}</strong><small>${note}</small><span class="stat-arrow" aria-hidden="true">↗</span></button>`).join("");
  const max=Math.max(1,...available.map(f=>f.tank_min));
  $("#overview-bars").innerHTML=available.length?available.map(f=>`<div class="tank-bar"><button class="text-button" data-profile="${f.id}">${esc(f.name)}</button><span class="bar-track"><i style="width:${Math.max(4,f.tank_min/max*100)}%"></i></span><span>${rangeText(f,"tank"," L")}</span></div>`).join(""):'<p class="muted">No fish are currently in stock.</p>';
  $("#overview-care").innerHTML=`<p class="next-care">${esc(care.current)}</p><p class="fine">${care.index} of ${care.tasks.length} tasks completed this cycle</p><div class="care-progress" role="progressbar" aria-label="Care tasks completed this cycle" aria-valuemin="0" aria-valuemax="${care.tasks.length}" aria-valuenow="${care.index}"><span style="width:${care.index/care.tasks.length*100}%"></span></div><button class="button small" data-complete-care>Mark done</button>`;
  $("#overview-needs").textContent=needsSummary();
  const latest=state.orders.at(-1);
  $("#overview-request").innerHTML=latest?`<p class="latest-request">${esc(latest.id)} <span class="request-status">${esc(latest.status)}</span></p><p class="muted">${money(latest.total_cents)} estimated total · ${esc(new Date(latest.created_at).toLocaleDateString())}</p>`:'<p class="muted">No requests yet. Start with the fish library and build your basket.</p><button class="text-button" data-view="shop">Browse the fish library →</button>';
}
function fishCard(fish) {
  const available=canAdd(fish);
  return `<tr><td><button class="species-link" data-profile="${fish.id}"><span class="fish-avatar">${fishArt(fish)}</span><strong>${esc(fish.name)}</strong></button></td><td class="muted">#${fish.id}</td><td>${rangeText(fish,"tank"," L")}</td><td>${rangeText(fish,"temp"," °C")}</td><td>${rangeText(fish,"ph")}</td><td><span class="pill">${esc(fish.zone)}</span></td><td><strong>${money(fish.price_cents)}</strong></td><td>${fish.stock}</td><td><button class="button secondary small" data-add="${fish.id}" aria-label="Add ${esc(fish.name)} to basket" ${available?"":"disabled"}>${available?"Add to basket":"In basket"}</button></td></tr>`;
}
async function renderShop() {
  const generation=++discoveryGeneration;
  const data=await request("/api/discover",{needs:state.needs,query,sort});
  if(generation!==discoveryGeneration || view!=="shop") return;
  $("#result-count").textContent=`${data.fishes.length} matching ${data.fishes.length===1?"species":"species"}`;
  $("#active-needs").textContent=needsSummary();
  $("#fish-grid").innerHTML=data.fishes.length?data.fishes.map(fishCard).join(""):
    '<tr><td colspan="9"><div class="empty"><h2>No fish for these filters yet</h2><p>Try a wider range, choose Any zone, or clear your search.</p><button class="button secondary" data-reset>Reset requirements and search</button></div></td></tr>';
}
function openProfile(id) {
  const fish=state.catalogue.find(f=>f.id===id);
  if(!fish) return;
  $("#fish-detail").innerHTML=`<div class="detail-image">${fishArt(fish)}</div><p class="section-kicker">FISH PROFILE #${fish.id}</p><h2>${esc(fish.name)}</h2>${specs(fish)}<div class="total-row"><strong class="price">${money(fish.price_cents)}</strong><p class="muted">${fish.stock} available</p></div><p class="fine">This is a demonstration profile. Environmental ranges and prices are sample values.</p><button class="button full" data-add="${fish.id}" ${canAdd(fish)?"":"disabled"}>Add to basket</button>`;
  $("#fish-dialog").showModal();
}

async function renderMatch() {
  const generation=++matchGeneration;
  const data=await request("/api/match",{needs:state.needs,start,method});
  if(generation!==matchGeneration || view!=="match") return;
  start=data.start;
  $("#match-needs").textContent=needsSummary();
  $$("[data-method]").forEach(button=>button.classList.toggle("active",button.dataset.method===method));
  $("#match-start").innerHTML=data.fishes.map(f=>`<option value="${f.id}" ${f.id===start?"selected":""}>${esc(f.name)} (#${f.id})</option>`).join("");
  if(start===null) {
    $("#match-graph").innerHTML='<text x="340" y="210" text-anchor="middle" fill="#617880" font-size="17">No fish meet your current requirements</text>';
    $("#group-result").innerHTML='<p class="muted">Adjust your requirements to explore more options.</p>';
    $("#direct-table").innerHTML='<tr><td>No condition matches.</td></tr>';
    $("#visit-order").textContent="";
    return;
  }
  const positions=new Map(data.fishes.map((f,i)=>{
    const angle=2*Math.PI*i/data.fishes.length-Math.PI/2;
    return[f.id,[340+240*Math.cos(angle),205+145*Math.sin(angle)]];
  }));
  let svg=data.edges.map(([a,b])=>{
    const [ax,ay]=positions.get(a),[bx,by]=positions.get(b);
    return `<line class="graph-edge ${a===start||b===start?"active":""}" x1="${ax}" y1="${ay}" x2="${bx}" y2="${by}"/>`;
  }).join("");
  for(const fish of data.fishes) {
    const [x,y]=positions.get(fish.id),level=data.levels[fish.id];
    const fill=fish.id===start?"#153a45":level===1?"#147f73":level>1?"#b58b39":"#c7d8da";
    svg+=`<circle cx="${x}" cy="${y}" r="23" fill="${fill}"/><text x="${x}" y="${y+5}" fill="${level===undefined?"#153a45":"white"}" text-anchor="middle" font-size="14" font-weight="600">${fish.id}</text><text x="${x}" y="${y+39}" text-anchor="middle" fill="#46616a" font-size="12">${esc(fish.name)}</text>`;
  }
  $("#match-graph").innerHTML=svg;
  $("#visit-order").textContent=`${method.toUpperCase()} visit order: ${data.order.map(id=>"#"+id).join(", ")}. Gold nodes are indirect connections, not direct matches.`;
  const shared=data.shared;
  $("#group-result").innerHTML=data.group.map(f=>`<div class="group-item"><div><strong>${esc(f.name)}</strong><small>#${f.id} · ${money(f.price_cents)}</small></div><button class="button secondary small" data-add="${f.id}" ${canAdd(f)?"":"disabled"}>Add</button></div>`).join("")+
    `<div class="shared-box"><h3>Conditions shared by the whole group</h3><p>${rangeText(shared,"tank"," L")}</p><p>${rangeText(shared,"temp"," °C")} · pH ${rangeText(shared,"ph")}</p><p>${esc(shared.zones.join(", "))} swimming zone</p></div><p class="fine">This is a greedy shortlist in ${method.toUpperCase()} order, not a maximum-size group or a stocking-capacity calculation.</p>`;
  const direct=data.direct.map(id=>data.fishes.find(f=>f.id===id));
  $("#direct-table").innerHTML='<thead><tr><th>Species</th><th>Tank range</th><th>Temperature</th><th>pH range</th><th>Zone</th><th>Price</th></tr></thead><tbody>'+
    (direct.length?direct.map(f=>`<tr><td>${esc(f.name)}</td><td>${rangeText(f,"tank"," L")}</td><td>${rangeText(f,"temp"," °C")}</td><td>${rangeText(f,"ph")}</td><td>${esc(f.zone)}</td><td>${money(f.price_cents)}</td></tr>`).join(""):'<tr><td colspan="6">No direct matches for the starting fish.</td></tr>')+'</tbody>';
}
function sharedText(shared) {
  return `${rangeText(shared,"tank"," L")} · ${rangeText(shared,"temp"," °C")} · pH ${rangeText(shared,"ph")} · ${shared.zones.join(", ")} zone`;
}
function renderBasket() {
  basketPosition=Math.max(0,Math.min(basketPosition,state.basket.length-1));
  $("#basket-total").textContent=money(state.basket_total_cents);
  $("#submit-order").disabled=state.basket.length===0;
  $("#basket-items").innerHTML=state.basket.length?state.basket.map((f,i)=>`<article class="basket-row ${i===basketPosition?"selected":""}"><div class="basket-fish">${fishArt(f)}</div><div><h3>${esc(f.name)}</h3><p>#${f.id} · ${money(f.price_cents)} each · ${esc(f.zone)} zone</p><p>${rangeText(f,"temp"," °C")} · pH ${rangeText(f,"ph")}</p><div class="quantity"><button data-set="${f.id}" data-quantity="${f.quantity-1}" aria-label="Decrease ${esc(f.name)} quantity">−</button><span>${f.quantity}</span><button data-set="${f.id}" data-quantity="${f.quantity+1}" aria-label="Increase ${esc(f.name)} quantity" ${f.quantity>=f.stock?"disabled":""}>+</button><button class="remove" data-set="${f.id}" data-quantity="0">Remove</button></div></div><div class="basket-price">${money(f.line_total_cents)}</div></article>`).join(""):
    '<div class="empty"><h2>Your basket is ready for ideas</h2><p>Find a fish you like and add it to your selection.</p><button class="button" data-view="shop">Explore fish</button></div>';
  $("#basket-navigation").innerHTML=state.basket.length?`<button class="button secondary small" data-basket-step="-1" ${basketPosition===0?"disabled":""}>Previous fish</button><span>Selected ${basketPosition+1} of ${state.basket.length}</span><button class="button secondary small" data-basket-step="1" ${basketPosition===state.basket.length-1?"disabled":""}>Next fish</button>`:"";
  $("#basket-check").innerHTML=state.basket.length?(state.group_shared?
    `<h2>Your selection shares these conditions</h2><div class="shared-box"><p>${esc(sharedText(state.group_shared))}</p></div><p class="fine">Quantities, temperament and stocking capacity still need a separate assessment.</p>`:
    '<h2>This selection has no common condition match</h2><p class="muted">The fish do not all share your chosen tank, temperature and pH ranges and one swimming zone. Review Matchmaker if you intend to house them together. You may request fish for separate tanks.</p><button class="text-button" data-view="match">Review Matchmaker</button>'):
    '<h2>Check your whole selection</h2><p class="muted">Your shared condition ranges will appear here after you add fish.</p>';
}
function renderOrders() {
  $("#orders-list").innerHTML=state.orders.length?state.orders.slice().reverse().map(order=>`<article class="panel"><div class="order-header"><div><div class="order-id">${esc(order.id)}</div><div class="fine">${esc(new Date(order.created_at).toLocaleString())}</div></div><span class="request-status">${esc(order.status)}</span></div><div class="table-scroll"><table><thead><tr><th>Species</th><th>Quantity</th><th>Unit price</th><th>Subtotal</th></tr></thead><tbody>${order.items.map(item=>`<tr><td>${esc(item.name)}</td><td>${item.quantity}</td><td>${money(item.unit_price_cents)}</td><td>${money(item.line_total_cents)}</td></tr>`).join("")}</tbody></table></div><div class="order-total">Estimated total ${money(order.total_cents)}</div><p class="fine">Requested by ${esc(order.name)}. Contact: ${esc(order.phone)}. No payment collected.</p></article>`).join(""):
    '<div class="empty"><h2>Your requests will appear here</h2><p>Build a basket and submit a demo request to save your selection.</p><button class="button" data-view="shop">Explore the catalogue</button></div>';
}
function renderCare() {
  const care=state.care;
  $("#care-current").textContent=care.current;
  $("#care-cycles").textContent=`${care.index} of ${care.tasks.length} tasks completed this cycle. ${care.cycles} full cycles completed.`;
  $("#care-steps").innerHTML=care.tasks.map((task,i)=>`<li class="${i===care.index?"current":i<care.index?"complete":""}">${esc(task)}${i===care.index?' <span class="fine">(current)</span>':""}</li>`).join("");
}
async function renderLab() {
  const data=await request("/api/lab",{fish_id:Number($("#lab-id").value),key:$("#lab-key").value});
  if(view!=="lab")return;
  const rows=[["Linear search",data.linear,"O(n)","O(n)","O(k) results"],["Binary search",data.binary,"O(1)","O(log n)","O(1)"],["Bubble sort",data.bubble,"O(n)","O(n²)","O(1)"],["Insertion sort",data.insertion,"O(n)","O(n²)","O(1)"]];
  $("#comparison-table").innerHTML='<thead><tr><th>Method</th><th>Key comparisons</th><th>Best time</th><th>Worst time</th><th>Extra space</th></tr></thead><tbody>'+rows.map(row=>'<tr>'+row.map(cell=>`<td>${esc(cell)}</td>`).join("")+'</tr>').join("")+'</tbody>';
  $("#comparison-note").textContent=`Both searches use ID ${data.target} on all ${data.size} records (${data.found?"found":"not found"}). Both sorts use ${data.key.replaceAll("_"," ")} on identical copies. Preparing the ID array took ${data.preparation} insertion-sort comparisons, with O(n²) worst-case time. Copies add O(n) space. Counts measure logical key comparisons, not elapsed time. Linear search returns all matches.`;
  renderTree(data);
  $("#basket-links").innerHTML=data.basket_links.length?'<div class="node-links">'+data.basket_links.map(node=>`<div class="node-link"><b>Fish #${node.fish_id}</b>Previous: ${node.previous??"none"}<br>Next: ${node.next??"none"}</div>`).join("")+'</div>':'<p class="muted">Add fish to your basket to see its actual previous/next links.</p>';
  $("#care-links").innerHTML=data.care_links.map(row=>`<div class="care-link-row"><strong>${esc(row.task)}</strong><br>Next: ${esc(row.next)}</div>`).join("");
}
function renderTree(data) {
  const width=Math.max(680,data.tree.length*85),height=Math.max(210,...data.tree.map(node=>node.depth*85+130));
  const position=new Map(data.tree.map(node=>[node.price,[45+node.position*(width-90)/Math.max(1,data.tree.length-1),45+node.depth*85]]));
  let svg="";
  for(const node of data.tree)if(node.parent!==null){const [x,y]=position.get(node.price),[px,py]=position.get(node.parent);svg+=`<line x1="${x}" y1="${y}" x2="${px}" y2="${py}" stroke="#cad9da" stroke-width="2"/>`;}
  for(const node of data.tree){const [x,y]=position.get(node.price),visited=data.tree_visited.includes(node.price);svg+=`<circle cx="${x}" cy="${y}" r="26" fill="${visited?"#147f73":"#e4ecee"}"/><text x="${x}" y="${y+5}" text-anchor="middle" font-size="14" fill="${visited?"white":"#153a45"}">${node.price/100}</text><text x="${x}" y="${y+43}" text-anchor="middle" font-size="11" fill="#617880">${node.ids.map(id=>"#"+id).join(", ")}</text>`;}
  $("#price-tree").setAttribute("viewBox",`0 0 ${width} ${height}`);
  $("#price-tree").innerHTML=svg;
  $("#tree-note").textContent=`Prices shown in AED. Visited ${data.tree_visited.length} price nodes. The budget query returns ${data.budget_ids.length} catalogue records before stock and environmental filtering. Unbalanced BST insertion/search can take O(n) time. A range query averages O(log n + k) for a balanced shape, with O(n) worst case; tree construction is counted separately. Graph construction costs O(n + V²), and BFS/DFS traversal costs O(V + E).`;
}

$("#needs-form").addEventListener("submit",event=>{event.preventDefault();if(!state||busy)return;attempt(async()=>{if(await action("needs",{needs:formNeeds()}))notify("Your aquarium requirements are saved.");});});
async function resetNeeds() { query="";$("#query").value="";if(await action("needs",{needs:defaults}))notify("Requirements reset. Explore the sample catalogue."); }
$("#reset-needs").onclick=()=>attempt(resetNeeds);
$("#search-form").addEventListener("submit",event=>{event.preventDefault();if(!state||busy)return;query=$("#query").value.trim();attempt(renderShop);});
$("#sort").onchange=()=>{if(!state||busy)return;sort=$("#sort").value;attempt(renderShop);};
$("#match-start").onchange=()=>{if(!state||busy)return;start=Number($("#match-start").value);attempt(renderMatch);};
$("#order-form").addEventListener("submit",event=>{event.preventDefault();if(!state||busy)return;attempt(async()=>{
  if(await action("order",{name:$("#customer-name").value,phone:$("#customer-phone").value})){
    $("#customer-name").value=$("#customer-phone").value="";
    await go("orders");notify("Your demo request is saved and its stock is reserved. No payment was collected.");
  }
});});
$("#care-complete").onclick=()=>{if(state&&!busy)attempt(async()=>{if(await action("care_complete"))notify("Care progress saved. Your next task is ready.");});};
$("#lab-form").addEventListener("submit",event=>{event.preventDefault();if(state&&!busy)attempt(renderLab);});
$("#close-fish").onclick=()=>$("#fish-dialog").close();
document.addEventListener("click",event=>{
  const button=event.target.closest("[data-view],[data-add],[data-profile],[data-set],[data-method],[data-basket-step],[data-focus],[data-reset],[data-complete-care]");
  if(!button)return;event.preventDefault();if(!state||busy)return;
  const data=button.dataset;
  attempt(async()=>{
    if(data.view)await go(data.view);
    else if("completeCare" in data){if(await action("care_complete"))notify("Care progress saved. Your next task is ready.");}
    else if(data.focus){await go("shop");$("#needs-form").scrollIntoView({behavior:"smooth",block:"center"});$("#needs-form").elements.namedItem("tank_min").focus({preventScroll:true});}
    else if(data.profile)openProfile(Number(data.profile));
    else if(data.add){$("#fish-dialog").close();if(await action("basket_add",{fish_id:Number(data.add),quantity:1}))notify("Added to your basket. Your selection is saved.");}
    else if(data.set){if(await action("basket_set",{fish_id:Number(data.set),quantity:Number(data.quantity)}))notify("Basket updated.");}
    else if(data.method){method=data.method;await renderMatch();}
    else if(data.basketStep){const selected=state.basket[basketPosition],links=state.basket_links.find(node=>node.fish_id===selected?.id);if(links){const id=Number(data.basketStep)<0?links.previous:links.next,index=state.basket.findIndex(fish=>fish.id===id);if(index>=0)basketPosition=index}renderBasket();}
    else if("reset" in data)await resetNeeds();
  });
});
async function boot() {
  setBusy(true);
  try {
    state=await request("/api/state");fillNeeds();
    await go("overview");notify("Your customer workspace is ready. Your requirements, basket, requests and care progress stay saved.");
  } catch(error) { notify(error.message,true); }
  finally { setBusy(false); }
}
const ready=boot();
