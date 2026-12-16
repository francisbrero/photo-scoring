import type { ReactNode } from 'react';
import { Aperture, LogOut, Settings2 } from 'lucide-react';
import { Link, NavLink, useLocation, useNavigate } from 'react-router-dom';
import { useAuth } from '../contexts/AuthContext';
import type { Theme } from '../hooks/useTheme';
import { ThemeToggle } from './ThemeToggle';

type LayoutProps = { children: ReactNode; theme: Theme; onThemeToggle: () => void };

export function Layout({ children, theme, onThemeToggle }: LayoutProps) {
  const { user, loading, credits, signOut } = useAuth();
  const home = useLocation().pathname === '/cloud';
  const navigate = useNavigate();
  const links = user
    ? [
        ['/dashboard', 'Dashboard'],
        ['/upload', 'Upload'],
        ['/triage', 'Triage'],
        ['/downloads', 'Downloads'],
      ]
    : [
        ['/cloud', 'Cloud'],
        ['/pricing', 'Pricing'],
        ['/about', 'About'],
        ['/downloads', 'Downloads'],
      ];

  return (
    <div className="min-h-screen bg-[var(--bg-primary)] text-[var(--text-primary)]">
      <header className="sticky top-0 z-40 border-b border-[var(--border-color)] bg-[var(--bg-secondary)]">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-x-4 gap-y-2 px-4 py-3">
          <a
            href="/"
            title="Private workspace"
            className="flex items-center gap-2 text-lg font-semibold tracking-tight"
          >
            <Aperture size={28} className="text-[var(--cloud-accent)]" />
            PhotoScore
          </a>
          <nav
            aria-label="Cloud"
            className="order-last flex w-full items-center justify-between gap-1 overflow-x-auto text-sm md:order-none md:w-auto md:gap-3"
          >
            {links.map(([href, title]) => (
              <NavLink
                key={href}
                to={href}
                className={({ isActive }) =>
                  'rounded-lg px-2 py-2 transition-colors ' +
                  (isActive
                    ? 'bg-[var(--bg-tertiary)] text-[var(--cloud-accent)]'
                    : 'text-[var(--text-secondary)] hover:text-[var(--text-primary)]')
                }
              >
                {title}
              </NavLink>
            ))}
          </nav>
          <div className="flex items-center gap-1 text-sm sm:gap-3">
            <ThemeToggle theme={theme} onToggle={onThemeToggle} />
            {!loading &&
              (user ? (
                <>
                  <NavLink
                    to="/settings"
                    aria-label="Settings"
                    title="Account settings"
                    className="flex items-center gap-2 rounded-lg p-2 hover:bg-[var(--bg-tertiary)]"
                  >
                    <Settings2 size={19} />
                    {credits !== null && (
                      <span className="hidden sm:inline">
                        {credits} {credits === 1 ? 'credit' : 'credits'}
                      </span>
                    )}
                  </NavLink>
                  <button
                    type="button"
                    className="cursor-pointer rounded-lg p-2 hover:bg-[var(--bg-tertiary)]"
                    onClick={async () => {
                      await signOut();
                      navigate('/cloud');
                    }}
                    aria-label="Sign out"
                    title="Sign out"
                  >
                    <LogOut size={18} />
                  </button>
                </>
              ) : (
                <>
                  <Link to="/login" className="rounded-lg px-2 py-2 hover:bg-[var(--bg-tertiary)]">
                    Sign in
                  </Link>
                  <Link
                    to="/signup"
                    className="rounded-lg bg-[#b6a0ff] px-2 py-2 font-semibold text-[#171124] hover:bg-[#c9b9ff] sm:px-4"
                  >
                    Sign up
                  </Link>
                </>
              ))}
          </div>
        </div>
      </header>
      {home ? children : <main className="mx-auto max-w-7xl px-4 py-6">{children}</main>}
    </div>
  );
}
