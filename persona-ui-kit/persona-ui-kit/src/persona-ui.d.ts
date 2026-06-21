export interface PersonaMetrics {
  [label: string]: number;
}

export interface PersonaProfile {
  id: string;
  name: string;
  englishName?: string;
  segment: string;
  age?: number | string;
  occupation?: string;
  city?: string;
  quote?: string;
  bio?: string;
  color?: string;
  avatar?: string;
  tags?: string[];
  metrics?: PersonaMetrics;
  goals?: string[];
  pains?: string[];
  needs?: string[];
  channels?: string[];
  scenario?: string;
}

export declare const DEFAULT_PERSONAS: PersonaProfile[];

export declare class PersonaBoard extends HTMLElement {
  data: PersonaProfile[];
}

export declare class PersonaCard extends HTMLElement {
  data: PersonaProfile;
}

declare global {
  interface HTMLElementTagNameMap {
    "persona-board": PersonaBoard;
    "persona-card": PersonaCard;
  }
}
