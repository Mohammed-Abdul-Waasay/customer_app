// Execute the real frontend against a real, isolated Python server with a small DOM.
// This verifies behavior and rendering paths, not browser layout or screenshots.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const os = require('node:os');
const vm = require('node:vm');
const {spawn} = require('node:child_process');
const {randomUUID} = require('node:crypto');

const database=path.join(os.tmpdir(),`tidewise-customer-test-${randomUUID()}.txt`);
const helper=`
import sys
from pathlib import Path
from server import LocalServer, Handler
from shop import Store
class TestHandler(Handler):
    store=Store(Path(sys.argv[1]))
    def log_message(self,*args): pass
server=LocalServer(('127.0.0.1',0),TestHandler)
print(server.server_port,flush=True)
server.serve_forever()
`;
const child=spawn(process.env.PYTHON || 'python',['-u','-c',helper,database],{cwd:__dirname,windowsHide:true,stdio:['ignore','pipe','pipe']});
let stderr='';
child.stderr.on('data',data=>stderr+=String(data));
const portPromise=new Promise((resolve,reject)=>{
  let output='';
  const timer=setTimeout(()=>reject(new Error('Test server did not become ready: '+stderr)),10000);
  child.on('error',error=>{clearTimeout(timer);reject(error)});
  child.stdout.on('data',data=>{output+=String(data);if(output.includes('\n')){clearTimeout(timer);resolve(Number(output.split('\n')[0]))}});
  child.on('exit',code=>{clearTimeout(timer);if(!output.includes('\n'))reject(new Error(`Test server exited ${code}: ${stderr}`))});
});

const elements=new Map();
function element(selector){
  if(!elements.has(selector)){
    let value=selector==='#lab-id'?'104':selector==='#lab-key'?'price_cents':'';
    const classes=new Set(), item={id:selector.replace(/^#/,''),innerHTML:'',textContent:'',hidden:false,disabled:false,
      dataset:{},style:{},attributes:{},listeners:{},open:false,
      classList:{toggle(name,force){const enabled=force===undefined?!classes.has(name):force;if(enabled)classes.add(name);else classes.delete(name);return enabled}},
      setAttribute(name,value){this.attributes[name]=String(value)},addEventListener(type,handler){this.listeners[type]=handler},
      showModal(){this.open=true},close(){this.open=false},scrollIntoView(){},focus(){}};
    Object.defineProperty(item,'value',{get:()=>value,set:next=>value=String(next)});
    elements.set(selector,item);
  }
  return elements.get(selector);
}
const views=['overview','shop','match','basket','orders','care','lab'];
element('#needs-form').elements={namedItem:name=>element('needs:'+name)};
const document={body:element('body'),listeners:{},querySelector:element,
  querySelectorAll(selector){
    if(selector==='.view')return views.map(view=>element('#view-'+view));
    if(selector==='[data-view]' || selector==='nav [data-view]')return views.map(view=>{const node=element('nav:'+view);node.dataset.view=view;return node});
    if(selector==='[data-method]')return ['bfs','dfs'].map(method=>{const node=element('method:'+method);node.dataset.method=method;return node});
    return [];
  },addEventListener(type,handler){this.listeners[type]=handler}};

async function main(){
  const port=await portPromise,base=`http://127.0.0.1:${port}`;
  let cookie='';
  const apiFetch=async(resource,options={})=>{
    const response=await fetch(base+resource,{...options,headers:{...options.headers,...(cookie?{Cookie:cookie}:{})}});
    const header=response.headers.get('set-cookie');if(header)cookie=header.split(';')[0];
    return response;
  };
  const context=vm.createContext({document,fetch:apiFetch,Intl,console,
    FormData:class{constructor(){this.entries=()=>Object.entries({tank_min:element('needs:tank_min').value,tank_max:element('needs:tank_max').value,
      temp_min:element('needs:temp_min').value,temp_max:element('needs:temp_max').value,ph_min:element('needs:ph_min').value,
      ph_max:element('needs:ph_max').value,budget_min:element('needs:budget_min').value,budget_max:element('needs:budget_max').value,zone:element('needs:zone').value})}}});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'app.js'),'utf8'),context);
  const run=code=>vm.runInContext(code,context);
  async function waitFor(predicate){for(let i=0;i<300;i++){if(predicate())return;await new Promise(resolve=>setTimeout(resolve,10))}throw Error('Timed out waiting for frontend action')}
  await run('ready');
  assert.equal(run('state.catalogue.length'),12);
  assert.equal(element('#view-overview').hidden,false);
  assert.equal(element('#workspace-title').textContent,'Overview');
  assert.match(element('#overview-stats').innerHTML,/Species in shop/);
  assert.match(element('#overview-bars').innerHTML,/Neon Tetra/);
  assert.match(element('#overview-care').innerHTML,/Mark done/);
  assert.equal(element('nav:overview').attributes['aria-current'],'page');
  await run('go("shop")');
  assert.match(element('#fish-grid').innerHTML,/Neon Tetra/);
  assert.match(element('#fish-grid').innerHTML,/<tr><td><button class="species-link"/);
  assert.equal(element('#workspace-title').textContent,'Fish library');
  assert.equal(element('#view-shop').hidden,false);
  await run('go("match")');
  assert.match(element('#match-graph').innerHTML,/<circle/);
  assert.match(element('#group-result').innerHTML,/Conditions shared by the whole group/);
  await run('method="dfs";renderMatch()');
  assert.match(element('#visit-order').textContent,/DFS visit order/);
  await run('go("lab")');
  assert.match(element('#comparison-table').innerHTML,/Linear search/);
  assert.match(element('#price-tree').innerHTML,/<circle/);
  await run('go("shop");action("needs",{needs:{...defaults,budget_max:20,zone:"top"}})');
  assert.equal(element('#result-count').textContent,'3 matching species');
  assert.doesNotMatch(element('#fish-grid').innerHTML,/Neon Tetra/);
  await run('action("needs",{needs:defaults})');
  run('openProfile(104)');assert.equal(element('#fish-dialog').open,true);run('document.querySelector("#fish-dialog").close()');
  await run('action("basket_add",{fish_id:104,quantity:1})');
  await run('action("basket_add",{fish_id:107,quantity:1})');
  assert.equal(run('state.group_shared'),null);
  await run('go("basket")');
  assert.match(element('#basket-check').innerHTML,/no common condition match/);
  assert.match(element('#basket-navigation').innerHTML,/Next fish/);
  await run('action("basket_set",{fish_id:107,quantity:0})');
  await run('action("basket_set",{fish_id:104,quantity:2})');
  assert.equal(run('state.basket_total_cents'),2000);
  assert.notEqual(run('state.group_shared'),null);
  const beforeVersion=run('state.version');
  context.fetch=async(resource,options)=>resource==='/api/action'?{ok:false,json:async()=>({error:'Simulated save failure'})}:apiFetch(resource,options);
  await run('attempt(()=>action("basket_set",{fish_id:104,quantity:3}))');
  assert.equal(run('state.version'),beforeVersion);
  assert.equal(run('state.basket[0].quantity'),2);
  assert.match(element('#message').textContent,/Simulated save failure/);
  context.fetch=apiFetch;
  element('#customer-name').value='Demo Customer';element('#customer-phone').value='0500000000';
  element('#order-form').listeners.submit({preventDefault(){}});
  await waitFor(()=>run('view==="orders"&&!busy'));
  assert.equal(run('state.orders.length'),1);
  assert.equal(run('state.basket.length'),0);
  assert.equal(run('state.catalogue.find(f=>f.id===104).stock'),22);
  assert.match(element('#orders-list').innerHTML,/Request received/);
  await run('go("care")');
  for(let i=0;i<4;i++)await run('action("care_complete")');
  assert.equal(run('state.care.cycles'),1);
  assert.equal(run('state.care.index'),0);
  await run('boot()');
  assert.equal(run('state.orders.length'),1);
  assert.equal(run('state.care.cycles'),1);
  assert.equal(element('#view-overview').hidden,false);
  assert.match(element('#overview-request').innerHTML,/Request received/);
  assert.match(element('#overview-care').innerHTML,/0 of 4 tasks/);
  document.listeners.click({preventDefault(){},target:{closest:()=>({dataset:{completeCare:''}})}});
  await waitFor(()=>run('state.care.index===1&&!busy'));
  assert.match(element('#overview-care').innerHTML,/1 of 4 tasks/);
  await run('action("basket_add",{fish_id:101,quantity:2})');
  assert.match(element('#overview-stats').innerHTML,/Fish in my basket<\/span><strong>2<\/strong>/);
  await run('go("lab");action("basket_add",{fish_id:101,quantity:1})');
  assert.match(element('#basket-links').innerHTML,/Fish #101/);
  assert.match(element('#care-links').innerHTML,/Next:/);
  console.log('Customer UI checks passed against a real isolated server: overview, navigation, fish table, budget, profiles, matching, basket, failed save, order, reload, care and CLO diagrams.');
}
main().catch(error=>{console.error(error);process.exitCode=1}).finally(async()=>{
  child.kill();
  if(child.exitCode===null)await new Promise(resolve=>{child.once('exit',resolve);setTimeout(resolve,2000)});
  assert.equal(path.dirname(database),os.tmpdir());
  assert.ok(path.basename(database).startsWith('tidewise-customer-test-'));
  if(fs.existsSync(database))fs.unlinkSync(database);
});
