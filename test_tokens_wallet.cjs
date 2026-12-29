const assert=require("node:assert/strict");
const fs=require("node:fs"),vm=require("node:vm");
const source=fs.readFileSync("api/public/tokens.js","utf8");
const addr="0x"+"ab".repeat(20),contract="0x"+"cd".repeat(20),tx="0x"+"ef".repeat(32);
const spec={sky:"SKYTest",genesis:"SkaycriptoGenesis"};
function run(kind,opt={}){
 const nodes=new Map(),calls=[],handlers={};
 let chain=opt.chain||"0xaa36a7";
 const get=id=>{if(!nodes.has(id))nodes.set(id,{hidden:true,disabled:true,addEventListener:(_,fn)=>handlers[id]=fn});return nodes.get(id)};
 const p={isMetaMask:true,on:()=>{},request:async req=>{
    calls.push(req);
    if(req.method==="eth_requestAccounts"||req.method==="eth_accounts")return[addr];
    if(req.method==="eth_chainId")return chain;
    if(req.method==="eth_sendTransaction"){if(opt.reject)throw {code:4001};return tx;}
    if(req.method==="eth_getTransactionReceipt")return{status:"0x1",contractAddress:contract,transactionHash:tx};
    throw Error(req.method);
 }};
 const context={document:{getElementById:get},window:{ethereum:p},fetch:async()=>({ok:true,json:async()=>({chainId:11155111,contractName:spec[kind],bytecode:"0x6000"})}),setTimeout,Error,console};
 vm.createContext(context);vm.runInContext(source,context);
 return {get,calls,context,setChain:v=>chain=v};
}
async function main(){
 for(const kind of Object.keys(spec)){
  const t=run(kind);await vm.runInContext("choose()",t.context);
  assert.equal(t.calls.filter(x=>x.method==="eth_sendTransaction").length,0);
  await vm.runInContext("deploy("+JSON.stringify(kind)+")",t.context);
  const call=t.calls.find(x=>x.method==="eth_sendTransaction");assert.ok(call);
  assert.equal(call.params[0].value,"0x0");
  assert.equal(call.params[0].chainId,"0xaa36a7");
  assert.equal(call.params[0].from,addr);
  assert.ok(!("to" in call.params[0]));
  assert.equal(t.get("tx-"+kind).hidden,false);
  assert.match(t.get("address-"+kind).textContent,/Contrato: 0x/);
  await vm.runInContext("deploy("+JSON.stringify(kind)+")",t.context);
  assert.equal(t.calls.filter(x=>x.method==="eth_sendTransaction").length,1);
  console.log("PASS mocked wallet creation and duplicate guard:",kind);
 }
 const w=run("sky",{chain:"0x1"});await vm.runInContext("choose();",w.context);await vm.runInContext('deploy("sky")',w.context);assert.ok(!w.calls.some(x=>x.method==="eth_sendTransaction"));console.log("PASS mainnet blocked");
 const c=run("genesis");await vm.runInContext("choose()",c.context);c.setChain("0x1");await vm.runInContext('deploy("genesis")',c.context);assert.ok(!c.calls.some(x=>x.method==="eth_sendTransaction"));console.log("PASS network changed before send blocked");
 const r=run("sky",{reject:true});await vm.runInContext("choose()",r.context);await vm.runInContext('deploy("sky")',r.context);assert.match(r.get("status-sky").textContent,/Cancelaste/);assert.equal(r.get("deploy-sky").disabled,false);console.log("PASS rejection handled");
 console.log("5 wallet mock cases passed; no public broadcasts.");
}
main().catch(e=>{console.error(e);process.exitCode=1});
