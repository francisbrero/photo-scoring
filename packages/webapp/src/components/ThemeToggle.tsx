import { Moon, Sun } from 'lucide-react';
import type { Theme } from '../hooks/useTheme';

export function ThemeToggle({ theme, onToggle }: { theme: Theme; onToggle: () => void }) {
  const label = 'Switch to ' + (theme === 'dark' ? 'light' : 'dark') + ' theme';
  return (
    <button
      type="button"
      onClick={onToggle}
      className="cursor-pointer rounded-lg p-2 hover:bg-[var(--bg-tertiary)]"
      aria-label={label}
      title={label}
    >
      {theme === 'dark' ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}
