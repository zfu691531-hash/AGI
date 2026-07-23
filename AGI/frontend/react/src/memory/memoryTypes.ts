export type MemoryScope = 'sophie_global' | 'agent_private';
export type MemoryStatus = 'active' | 'disabled' | 'superseded' | 'deleted';
export interface MemoryRecord {
  memory_id:string;
  user_id:string;
  scope:MemoryScope;
  agent_id?:string|null;
  level:number;
  memory_type:string;
  title:string;
  content:string;
  status:MemoryStatus;
  importance:number;
  confidence:number;
  source_session_id?:string|null;
  source_message_id?:string|null;
  revision:number;
  created_at?:string|null;
  updated_at?:string|null;
  index_state:Record<string,string>;
}
export interface MemoryCreateInput {
  scope?:MemoryScope;
  agent_id?:string|null;
  level?:number;
  memory_type?:string;
  title?:string;
  content:string;
  importance?:number;
  confidence?:number;
  source_session_id?:string|null;
  source_message_id?:string|null;
}
export interface MemoryUpdateInput {
  title?:string;
  content?:string;
  memory_type?:string;
  level?:number;
  status?:'active'|'disabled';
  importance?:number;
}
export interface MemoryProposal { proposal_id:string; agent_id?:string|null; proposed_content:string; proposed_title:string; proposed_type:string; proposed_level:number; confidence:number; status:string; }
export interface QueryAnchor { intent?:string; entities?:string[]; relations?:string[]; time?:string|null; goal?:string; memory_types?:string[]; scope?:string; multi_hop?:boolean; [key:string]:unknown; }
export interface RecallCandidateTrace { memory_id:string; rrf_score?:number; source_ranks?:Record<string,number>; matched_anchors?:string[]; jury_votes?:Record<string,{approve?:boolean; verdict?:string; reason?:string; [key:string]:unknown}>; accepted?:boolean; rejection_reasons?:string[]; }
export interface MemoryTrace { mode:string; status?:string; considered_count?:number; recalled:Array<{memory_id:string;revision:number;scope:string;type:string;level:number;used_in_prompt:boolean}>; graph_hops?:number; graph_links?:Array<Record<string,string>>; granted_categories?:string[]; query_anchor?:QueryAnchor; anchor?:QueryAnchor; fusion?:{method?:string;k?:number;sources?:Record<string,number>}; rrf?:{method?:string;k?:number;sources?:Record<string,number>}; candidates?:RecallCandidateTrace[]; rejections?:RecallCandidateTrace[]; }
export interface RecallResult { items:MemoryRecord[]; trace:MemoryTrace; }
export interface OkfBundle { format:string; scope:string; index:string; entries:Array<{path:string;content:string}>; }
export interface NeuralEngramState { memory_id:string; signals:Record<string,number>; regions:Record<string,number>; activation_count:number; consolidation_state:string; }
export interface NeuralSynapse { synapse_id:string; source:string; target:string; relation_type:string; polarity:number; weight:number; coactivation_count:number; plasticity_state:string; }
export interface NeuralSnapshot { regions:Record<string,number>; engrams:NeuralEngramState[]; synapses:NeuralSynapse[]; }
export interface DreamResult { run_id:string; status:string; input_count:number; suggestions:Array<Record<string,unknown>>; neural?:{ regions?:Record<string,number>; replayed_count?:number; corticalized_memory_ids?:string[]; downscaled_synapses?:number; established_synapses?:unknown[]; feedback_count?:number; outcome_feedback_count?:number; dream_plan?:{clusters?:unknown[];edges?:unknown[];trace?:{cluster_count?:number;proposed_edge_count?:number;prevented_all_pairs?:number;policy?:string}}; [key:string]:unknown }; }
