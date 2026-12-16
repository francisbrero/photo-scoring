import { useState, type ReactNode } from 'react';
import { ChevronDown, type LucideIcon } from 'lucide-react';

interface ExpandableProps {
  title: string;
  icon: LucideIcon;
  children: ReactNode;
}

export function Expandable({ title, icon: Icon, children }: ExpandableProps) {
  const [open, setOpen] = useState(false);
  return (
    <div className="border-t border-[var(--border-color)]">
      <button
        type="button"
        aria-expanded={open}
        className="flex w-full cursor-pointer items-center gap-2 py-3 text-sm font-medium hover:text-[var(--cloud-accent)]"
        onClick={() => setOpen(!open)}
      >
        <Icon size={16} aria-hidden />
        {title}
        <ChevronDown
          size={16}
          className={'ml-auto transition-transform ' + (open ? 'rotate-180' : '')}
          aria-hidden
        />
      </button>
      {open && (
        <div className="pb-3 text-sm leading-relaxed text-[var(--text-secondary)]">{children}</div>
      )}
    </div>
  );
}
