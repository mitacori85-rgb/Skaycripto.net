const assert=require("node:assert/strict");
const ganache=require("ganache");
const {ethers}=require("ethers");
const artifact=require("../../api/public/sky-artifact.json");
async function main(){
 const network=ganache.provider({chain:{chainId:11155111,hardfork:"shanghai"},logging:{quiet:true}});
 const wrong=ganache.provider({chain:{chainId:31337,hardfork:"shanghai"},logging:{quiet:true}});
 let passed=0;
 const test=async(name,fn)=>{await fn();passed++;console.log("PASS",name)};
 try{
  const p=new ethers.BrowserProvider(network);p.pollingInterval=100;const o=await p.getSigner(0),a=await p.getSigner(1),b=await p.getSigner(2),oa=await o.getAddress(),aa=await a.getAddress(),ba=await b.getAddress();
  const f=new ethers.ContractFactory(artifact.abi,artifact.bytecode,o),c=await f.deploy(oa);const receipt=await c.deploymentTransaction().wait();
  const U=10n**18n,T=1_000_000n*U;
  await test("deployment emits mint event",async()=>{assert.equal(c.interface.parseLog(receipt.logs[0]).args.from,ethers.ZeroAddress);assert.equal(c.interface.parseLog(receipt.logs[0]).args.value,T)});
  await test("name symbol decimals supply",async()=>{assert.equal(await c.name(),"Skaycripto SKY Test");assert.equal(await c.symbol(),"SKY");assert.equal(await c.decimals(),18n);assert.equal(await c.totalSupply(),T)});
  await test("full allocation",async()=>assert.equal(await c.balanceOf(oa),T));
  await test("transfer and zero event",async()=>{await(await c.transfer(aa,100n*U)).wait();const r=await(await c.transfer(aa,0)).wait();assert.equal(c.interface.parseLog(r.logs[0]).args.value,0n);assert.equal(await c.balanceOf(aa),100n*U)});
  await test("self transfer",async()=>{await(await c.transfer(oa,1n)).wait();assert.equal(await c.balanceOf(oa),T-100n*U)});
  await test("insufficient balance",async()=>assert.rejects(c.connect(a).transfer.staticCall(ba,101n*U)));
  await test("zero recipient forbidden",async()=>assert.rejects(c.transfer.staticCall(ethers.ZeroAddress,1n)));
  await test("approve and transferFrom",async()=>{await(await c.connect(a).approve(ba,10n*U)).wait();await(await c.connect(b).transferFrom(aa,ba,4n*U)).wait();assert.equal(await c.balanceOf(ba),4n*U);assert.equal(await c.allowance(aa,ba),6n*U)});
  await test("exceed allowance",async()=>assert.rejects(c.connect(b).transferFrom.staticCall(aa,ba,7n*U)));
  await test("revoke allowance",async()=>{await(await c.connect(a).approve(ba,0)).wait();await assert.rejects(c.connect(b).transferFrom.staticCall(aa,ba,1n));});
  await test("supply unchanged",async()=>{assert.equal(await c.totalSupply(),T);assert.equal(await c.balanceOf(oa)+await c.balanceOf(aa)+await c.balanceOf(ba),T)});
  await test("deployment outside Sepolia rejected",async()=>{const w=new ethers.BrowserProvider(wrong),wf=new ethers.ContractFactory(artifact.abi,artifact.bytecode,await w.getSigner(0));await assert.rejects(wf.deploy(oa))});
  await test("zero initial recipient rejected",async()=>assert.rejects(f.deploy(ethers.ZeroAddress)));
  console.log(passed+" tests passed; local EVM only; no public transaction.");
 }finally{await network.disconnect();await wrong.disconnect()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
