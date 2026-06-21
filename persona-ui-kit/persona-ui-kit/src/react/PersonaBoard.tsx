import React, { CSSProperties, useEffect, useRef } from "react";
import "../persona-ui.js";
import type { PersonaProfile } from "../persona-ui";

type PersonaBoardElement = HTMLElement & { data: PersonaProfile[] };

export interface PersonaBoardProps {
  data: PersonaProfile[];
  title?: string;
  subtitle?: string;
  density?: "compact" | "comfortable";
  className?: string;
  style?: CSSProperties;
  onSelect?: (persona: PersonaProfile) => void;
}

export function PersonaBoard({
  data,
  title = "用户画像库",
  subtitle = "把研究结论变成可浏览、可筛选、可复用的组件",
  density = "comfortable",
  className,
  style,
  onSelect
}: PersonaBoardProps) {
  const ref = useRef<PersonaBoardElement | null>(null);

  useEffect(() => {
    if (ref.current) ref.current.data = data;
  }, [data]);

  useEffect(() => {
    const node = ref.current;
    if (!node || !onSelect) return;
    const handler = (event: Event) => onSelect((event as CustomEvent<PersonaProfile>).detail);
    node.addEventListener("persona-select", handler);
    return () => node.removeEventListener("persona-select", handler);
  }, [onSelect]);

  return React.createElement("persona-board", {
    ref,
    title,
    subtitle,
    density,
    class: className,
    style
  });
}

export type { PersonaProfile };
