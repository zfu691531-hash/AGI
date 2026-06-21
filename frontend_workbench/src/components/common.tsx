import type { ReactNode } from "react";

export function JsonBlock({ value }: { value: unknown }) {
  return <pre className="json-block">{JSON.stringify(value, null, 2)}</pre>;
}

export function StatusPill({ value }: { value: string }) {
  return <span className={`pill pill-${value}`}>{value}</span>;
}

export function MemoryWritebackDetails({ value, label = "memory writeback" }: { value: unknown; label?: string }) {
  if (value == null) return null;
  return (
    <details className="evidence-details">
      <summary>{label}</summary>
      <JsonBlock value={value} />
    </details>
  );
}

export function Panel({ title, icon, children }: { title: string; icon: ReactNode; children: ReactNode }) {
  return (
    <section className="panel">
      <div className="panel-title">
        {icon}
        <h2>{title}</h2>
      </div>
      {children}
    </section>
  );
}
