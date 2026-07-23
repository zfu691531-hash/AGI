import { normalizeApiError } from '../api/client';
import type { DreamResult, MemoryCreateInput, MemoryProposal, MemoryRecord, MemoryUpdateInput, NeuralSnapshot, OkfBundle, RecallResult } from './memoryTypes';
async function call<T>(path:string, init?:RequestInit):Promise<T>{const response=await fetch(path,{...init,headers:{'Content-Type':'application/json',...(init?.headers||{})}});if(!response.ok)throw new Error(await normalizeApiError(response));return ((await response.json()) as {data:T}).data;}
const base='/agi/memory/cognitive';
export const listMemories=(agentId?:string,status:'active'|'disabled'='active')=>{
 const params=new URLSearchParams({status});
 if(agentId)params.set('agent_id',agentId);
 return call<MemoryRecord[]>(`${base}?${params.toString()}`);
};
export const bootstrapMemories=(agentId?:string)=>call<MemoryRecord[]>(`${base}/bootstrap${agentId?`?agent_id=${encodeURIComponent(agentId)}`:''}`,{method:'POST'});
export const createMemory=(data:MemoryCreateInput)=>call<MemoryRecord>(base,{method:'POST',body:JSON.stringify(data)});
export const updateMemory=(id:string,data:MemoryUpdateInput)=>call<MemoryRecord>(`${base}/${encodeURIComponent(id)}`,{method:'PATCH',body:JSON.stringify(data)});
export const deleteMemory=(id:string)=>call<{deleted:boolean}>(`${base}/${encodeURIComponent(id)}`,{method:'DELETE'});
export const hardForgetMemory=(id:string)=>call<{forgotten:true;mode:'hard';receipt_id?:string;cleanup?:Record<string,unknown>}>(`${base}/${encodeURIComponent(id)}/hard`,{method:'DELETE'});
export const listProposals=(agentId?:string)=>call<MemoryProposal[]>(`${base}/proposals/pending${agentId?`?agent_id=${encodeURIComponent(agentId)}`:''}`);
export const decideProposal=(id:string,accept:boolean,edited?:string)=>call<MemoryRecord|{accepted:false}>(`${base}/proposals/${id}/decide`,{method:'POST',body:JSON.stringify({accept,edited_content:edited})});
export const setGrant=(agentId:string,category:string,enabled:boolean)=>call(`${base}/grants`,{method:'PUT',body:JSON.stringify({agent_id:agentId,category,enabled})});
export const getGrants=(agentId:string)=>call<string[]>(`${base}/grants/${encodeURIComponent(agentId)}`);
export const recallMemories=(query:string,agentId?:string,mode:'quick'|'deep'='quick')=>call<RecallResult>(`${base}/recall`,{method:'POST',body:JSON.stringify({query,agent_id:agentId||null,mode,limit:8})});
export const runDream=(agentId?:string)=>call<DreamResult>(`${base}/dreams`,{method:'POST',body:JSON.stringify({agent_id:agentId||null,limit:50})});
export const acceptDream=(runId:string,index:number)=>call(`${base}/dreams/${encodeURIComponent(runId)}/suggestions/${index}/accept`,{method:'POST'});
export const rejectDream=(runId:string,index:number)=>call(`${base}/dreams/${encodeURIComponent(runId)}/suggestions/${index}/reject`,{method:'POST'});
export const getOkf=(agentId?:string)=>call<OkfBundle>(`${base}/okf${agentId?`?agent_id=${encodeURIComponent(agentId)}`:''}`);
export const getNeuralSnapshot=(agentId?:string)=>call<NeuralSnapshot>(`${base}/neural/snapshot${agentId?`?agent_id=${encodeURIComponent(agentId)}`:''}`);
