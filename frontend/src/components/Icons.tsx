import type { SVGProps } from 'react';

type IconProps = SVGProps<SVGSVGElement>;

export function IconDiscord({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 24 24" fill="currentColor" className={className} {...rest}>
      <path d="M20.317 4.37a19.79 19.79 0 0 0-4.885-1.515.074.074 0 0 0-.079.037c-.21.375-.444.865-.608 1.25a18.27 18.27 0 0 0-5.487 0 12.64 12.64 0 0 0-.617-1.25.077.077 0 0 0-.079-.037A19.736 19.736 0 0 0 3.677 4.37a.07.07 0 0 0-.032.028C.533 9.046-.32 13.58.099 18.058a.082.082 0 0 0 .031.056 19.9 19.9 0 0 0 5.993 3.03.078.078 0 0 0 .084-.028c.462-.63.874-1.295 1.226-1.994a.076.076 0 0 0-.041-.106 13.107 13.107 0 0 1-1.872-.892.077.077 0 0 1-.008-.128 10.2 10.2 0 0 0 .372-.292.074.074 0 0 1 .077-.01c3.928 1.793 8.18 1.793 12.062 0a.074.074 0 0 1 .078.01c.12.098.246.198.373.292a.077.077 0 0 1-.006.127 12.299 12.299 0 0 1-1.873.892.077.077 0 0 0-.041.107c.36.698.772 1.362 1.225 1.993a.076.076 0 0 0 .084.028 19.839 19.839 0 0 0 6.002-3.03.077.077 0 0 0 .032-.054c.5-5.177-.838-9.674-3.549-13.66a.061.061 0 0 0-.031-.029ZM8.02 15.33c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.956-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.956 2.418-2.157 2.418Zm7.975 0c-1.183 0-2.157-1.085-2.157-2.419 0-1.333.955-2.419 2.157-2.419 1.21 0 2.176 1.096 2.157 2.42 0 1.333-.946 2.418-2.157 2.418Z" />
    </svg>
  );
}

export function IconBracket({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M2.5 4h4v4h-4" />
      <path d="M2.5 12h4v4h-4" />
      <path d="M6.5 6h4v8h-4" />
      <path d="M10.5 10h3" />
      <path d="M13.5 8h4v4h-4" />
    </svg>
  );
}

export function IconTrophy({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M6 3h8v5a4 4 0 0 1-8 0V3Z" />
      <path d="M6 5H3.5a1.5 1.5 0 0 0 0 3H6" />
      <path d="M14 5h2.5a1.5 1.5 0 0 1 0 3H14" />
      <path d="M10 12v4" />
      <path d="M6.5 17h7" />
    </svg>
  );
}

export function IconPlus({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" className={className} {...rest}>
      <path d="M10 4v12M4 10h12" />
    </svg>
  );
}

export function IconUsers({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <circle cx="7.5" cy="6.5" r="2.75" />
      <path d="M2.5 16.5c0-2.5 2.2-4.2 5-4.2s5 1.7 5 4.2" />
      <circle cx="14" cy="7" r="2" />
      <path d="M14 12.5c2 0 3.5 1.3 3.5 3.5" />
    </svg>
  );
}

export function IconCalendar({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <rect x="2.5" y="4" width="15" height="13.5" rx="2" />
      <path d="M6.5 2.5v3M13.5 2.5v3M2.5 8.5h15" />
    </svg>
  );
}

export function IconHash({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" className={className} {...rest}>
      <path d="M7.5 3.5 6 16.5M14 3.5l-1.5 13M3.5 7.5h13M3 12.5h13" />
    </svg>
  );
}

export function IconPlay({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className={className} {...rest}>
      <path d="M6 4.5 15.5 10 6 15.5V4.5Z" />
    </svg>
  );
}

export function IconPause({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="currentColor" className={className} {...rest}>
      <rect x="5" y="4" width="3.5" height="12" rx="1" />
      <rect x="11.5" y="4" width="3.5" height="12" rx="1" />
    </svg>
  );
}

export function IconCheck({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="m4.5 10.5 3.5 3.5 7.5-8" />
    </svg>
  );
}

export function IconClose({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" className={className} {...rest}>
      <path d="M5 5l10 10M15 5 5 15" />
    </svg>
  );
}

export function IconCopy({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <rect x="7" y="7" width="10" height="10" rx="1.8" />
      <path d="M13 7V4.8A1.8 1.8 0 0 0 11.2 3H4.8A1.8 1.8 0 0 0 3 4.8v6.4A1.8 1.8 0 0 0 4.8 13H7" />
    </svg>
  );
}

export function IconExternal({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M11 3.5h5.5V9" />
      <path d="M9.5 10.5 16.5 3.5" />
      <path d="M15.5 12v3.2a1.3 1.3 0 0 1-1.3 1.3H4.8a1.3 1.3 0 0 1-1.3-1.3V5.8A1.3 1.3 0 0 1 4.8 4.5H8" />
    </svg>
  );
}

export function IconTrash({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M3.5 5.5h13" />
      <path d="M7.5 5.5V3.8c0-.4.4-.8.8-.8h3.4c.4 0 .8.4.8.8v1.7" />
      <path d="M5.5 5.5 6.3 16a1.4 1.4 0 0 0 1.4 1.3h4.6a1.4 1.4 0 0 0 1.4-1.3l.8-10.5" />
    </svg>
  );
}

export function IconLogout({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M8 3.5H4.8A1.3 1.3 0 0 0 3.5 4.8v10.4a1.3 1.3 0 0 0 1.3 1.3H8" />
      <path d="M12.5 13.5 16 10l-3.5-3.5" />
      <path d="M16 10H7.5" />
    </svg>
  );
}

export function IconSheet({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <rect x="3" y="3" width="14" height="14" rx="2" />
      <path d="M3 7.5h14M3 12h14M8.5 7.5V17" />
    </svg>
  );
}

export function IconRefresh({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M16.5 10a6.5 6.5 0 1 1-1.6-4.3" />
      <path d="M16.5 3.5v3.2h-3.2" />
    </svg>
  );
}

export function IconSend({ className = 'w-4 h-4', ...rest }: IconProps) {
  return (
    <svg viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" className={className} {...rest}>
      <path d="M17 3 9.2 10.8" />
      <path d="m17 3-5 14-2.8-6.2L3 8l14-5Z" />
    </svg>
  );
}
