"use client";

import { Check, Pencil } from "lucide-react";
import { useState } from "react";

/** The project name as a heading; the pencil turns it into a text box. Enter or blur saves, Escape cancels. */
export function ProjectTitle({ name, onRename }: { name: string; onRename(name: string): void }) {
  const [draft, setDraft] = useState<string | null>(null);

  if (draft !== null) {
    const save = () => {
      onRename(draft);
      setDraft(null);
    };
    return (
      <form className="flex items-center gap-2" onSubmit={(e) => { e.preventDefault(); save(); }}>
        <input autoFocus value={draft} onChange={(e) => setDraft(e.target.value)} onBlur={save} maxLength={80}
          onKeyDown={(e) => e.key === "Escape" && setDraft(null)} aria-label="Project name"
          className="min-w-0 flex-1 rounded-lg border border-lime/50 bg-white/5 px-2 py-1 text-2xl font-semibold tracking-tight text-white outline-none" />
        <button type="submit" aria-label="Save name" className="cursor-pointer rounded-lg bg-lime p-2 text-black">
          <Check className="size-4" />
        </button>
      </form>
    );
  }

  return (
    <div className="group flex min-w-0 items-center gap-2">
      <h1 className="truncate text-2xl font-semibold tracking-tight text-white">{name}</h1>
      <button type="button" onClick={() => setDraft(name)} aria-label="Rename project" title="Rename"
        className="shrink-0 cursor-pointer rounded-lg p-1.5 text-muted opacity-60 transition hover:bg-white/10 hover:text-white group-hover:opacity-100">
        <Pencil className="size-4" />
      </button>
    </div>
  );
}
