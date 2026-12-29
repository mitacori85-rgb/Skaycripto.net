const assert=require("node:assert/strict");
const fs=require("node:fs");
const path=require("node:path");
const ganache=require("ganache");
const {ethers}=require("ethers");
const art=require("../../api/public/genesis-artifact.json");
async function main(){
 const evm=ganache.provider({chain:{chainId:11155111,hardfork:"shanghai"},logging:{quiet:true}});
 const wrong=ganache.provider({chain:{chainId:1,hardfork:"shanghai"},logging:{quiet:true}});
 let passed=0;
 const test=async(name,fn)=>{await fn();console.log("PASS",name);passed++};
 try{
  const p=new ethers.BrowserProvider(evm);
  p.pollingInterval=100;
  const a=await p.getSigner(0),b=await p.getSigner(1),c=await p.getSigner(2);
  const aa=await a.getAddress(),ba=await b.getAddress(),ca=await c.getAddress();
  const f=new ethers.ContractFactory(art.abi,art.bytecode,a),n=await f.deploy(aa),r=await n.deploymentTransaction().wait();
  await test("one mint: id 1",async()=>{assert.equal(r.logs.length,1);const l=n.interface.parseLog(r.logs[0]);assert.equal(l.args.from,ethers.ZeroAddress);assert.equal(l.args.to,aa);assert.equal(l.args.tokenId,1n)});
  await test("identity and ownership",async()=>{assert.equal(await n.name(),"Skaycripto Genesis Test");assert.equal(await n.symbol(),"SKAYNFT");assert.equal(await n.ownerOf(1),aa);assert.equal(await n.balanceOf(aa),1n)});
  await test("ERC721 + metadata interfaces",async()=>{assert.equal(await n.supportsInterface("0x80ac58cd"),true);assert.equal(await n.supportsInterface("0x5b5e139f"),true)});
  await test("metadata and embedded svg exactly match",async()=>{const uri=await n.tokenURI(1);assert.ok(uri.startsWith("data:application/json;base64,"));const m=JSON.parse(Buffer.from(uri.split(",")[1],"base64").toString());assert.equal(m.name,"Skaycripto Genesis #001");assert.match(m.description,/no financial value/);assert.ok(m.image.startsWith("data:image/svg+xml;base64,"));assert.equal(Buffer.from(m.image.split(",")[1],"base64").toString(),fs.readFileSync(path.join(__dirname,"../../api/public/genesis.svg"),"utf8"))});
  await test("missing token rejected",async()=>{await assert.rejects(n.ownerOf(2));await assert.rejects(n.tokenURI(0));await assert.rejects(n.tokenURI(2))});
  await test("no public mint or metadata mutation",async()=>{assert.deepEqual(art.abi.filter(x=>x.type==="function"&&/mint|burn|setTokenURI|upgrade/i.test(x.name)),[])});
  await test("unauthorized transfer rejected",async()=>assert.rejects(n.connect(b).transferFrom.staticCall(aa,ba,1)));
  await test("zero recipient transfer rejected",async()=>assert.rejects(n.transferFrom.staticCall(aa,ethers.ZeroAddress,1)));
  await test("transfer by owner",async()=>{await(await n.transferFrom(aa,ba,1)).wait();assert.equal(await n.ownerOf(1),ba);assert.equal(await n.balanceOf(aa),0n);assert.equal(await n.balanceOf(ba),1n)});
  await test("approval and safe transfer",async()=>{await(await n.connect(b).approve(ca,1)).wait();assert.equal(await n.getApproved(1),ca);await(await n.connect(c)["safeTransferFrom(address,address,uint256)"](ba,ca,1)).wait();assert.equal(await n.ownerOf(1),ca);assert.equal(await n.getApproved(1),ethers.ZeroAddress)});
  await test("metadata is immutable after transfer",async()=>{assert.ok((await n.tokenURI(1)).startsWith("data:application/json;base64,"));await assert.rejects(n.ownerOf(2))});
  await test("mainnet chain ID rejected locally",async()=>{const w=new ethers.BrowserProvider(wrong),wf=new ethers.ContractFactory(art.abi,art.bytecode,await w.getSigner(0));await assert.rejects(wf.deploy(aa))});
  await test("zero initial recipient rejected",async()=>assert.rejects(f.deploy(ethers.ZeroAddress)));
  console.log(passed+" NFT tests passed; local EVM only; no public transaction.");
 }finally{await evm.disconnect();await wrong.disconnect()}
}
main().catch(e=>{console.error(e.message);process.exitCode=1});
