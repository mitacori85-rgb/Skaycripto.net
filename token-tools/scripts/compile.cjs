const fs = require("node:fs");
const path = require("node:path");
const solc = require("solc");
const root = path.resolve(__dirname,"..");
const sources = Object.fromEntries(["SKYTest","SkaycriptoGenesis"].map(name=>{
  const file="contracts/"+name+".sol";
  return [file,{content:fs.readFileSync(path.join(root,file),"utf8")}];
}));
const input={language:"Solidity",sources,settings:{optimizer:{enabled:true,runs:200},evmVersion:"shanghai",outputSelection:{"*":{"*":["abi","evm.bytecode.object","evm.deployedBytecode.object"]}}}};
const output=JSON.parse(solc.compile(JSON.stringify(input),{import:(name)=>{
  if(!name.startsWith("@openzeppelin/contracts/"))return {error:"Unexpected import: "+name};
  return {contents:fs.readFileSync(path.join(root,"node_modules",name),"utf8")};
}}));
for(const issue of output.errors||[])console.error(issue.formattedMessage);
if((output.errors||[]).some(e=>e.severity==="error"))process.exit(1);
for(const [name,file] of [["SKYTest","sky"],["SkaycriptoGenesis","genesis"]]){
  const c=output.contracts["contracts/"+name+".sol"][name];
  const artifact={contractName:name,chainId:11155111,compiler:solc.version(),abi:c.abi,bytecode:"0x"+c.evm.bytecode.object};
  fs.writeFileSync(path.join(root,"../api/public",file+"-artifact.json"),JSON.stringify(artifact)+"\n");
  console.log(name, "runtime bytes:", c.evm.deployedBytecode.object.length/2);
}
