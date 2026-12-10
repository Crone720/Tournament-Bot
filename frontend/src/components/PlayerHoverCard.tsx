import { useLayoutEffect, useRef, useState } from 'react';
import { createPortal } from 'react-dom';
import type { ParticipantItem } from '../types';

interface PlayerHoverCardProps {
  participant: ParticipantItem | null;
  isBye?: boolean;
  isWinner?: boolean;
  compact?: boolean;
}

export function PlayerHoverCard({
  participant,
  isBye = false,
  isWinner = false,
  compact = false,
}: PlayerHoverCardProps) {
  const [hovered, setHovered] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number; placeBelow: boolean } | null>(null);
  const triggerRef = useRef<HTMLDivElement | null>(null);

  useLayoutEffect(() => {
    if (!hovered || !triggerRef.current) {
      setPos(null);
      return;
    }
    const update = () => {
      if (!triggerRef.current) return;
      const rect = triggerRef.current.getBoundingClientRect();
      const placeBelow = rect.top < 240;
      const left = Math.min(Math.max(12, rect.left), window.innerWidth - 270);
      const top = placeBelow ? rect.bottom + 8 : rect.top - 8;
      setPos({ left, top, placeBelow });
    };
    update();
    window.addEventListener('scroll', update, true);
    window.addEventListener('resize', update);
    return () => {
      window.removeEventListener('scroll', update, true);
      window.removeEventListener('resize', update);
    };
  }, [hovered]);

  if (!participant) {
    return (
      <span className="text-xs text-[#52525B] italic">
        {isBye ? 'BYE' : 'Ожидание...'}
      </span>
    );
  }

  return (
    <div
      ref={triggerRef}
      className="relative inline-flex items-center gap-2 min-w-0 max-w-full"
      onMouseEnter={() => setHovered(true)}
      onMouseLeave={() => setHovered(false)}
    >
      {!compact && (
        <img
          src={participant.avatar_url}
          alt={participant.username}
          className="w-5 h-5 rounded-full object-cover shrink-0 bg-[#1D2027] ring-1 ring-white/10"
        />
      )}
      <span
        className={`truncate text-sm cursor-default transition-colors ${
          isWinner ? 'text-[#FAFAFA] font-semibold' : 'text-[#D4D4D8]'
        }`}
      >
        {participant.display_name}
      </span>

      {hovered &&
        pos &&
        createPortal(
          <div
            className="fixed z-[9999] pointer-events-none"
            style={{
              left: pos.left,
              top: pos.top,
              transform: pos.placeBelow ? 'none' : 'translateY(-100%)',
            }}
          >
            <div className="rounded-lg bg-[#14161C]/95 backdrop-blur-md border border-white/[0.14] shadow-2xl px-3 py-2.5 min-w-[235px] max-w-[290px]">
              {participant.is_team && participant.members.length > 0 ? (
                <div className="space-y-2">
                  <div className="flex items-center gap-2 pb-1.5 border-b border-white/[0.08]">
                    <img
                      src={participant.avatar_url}
                      alt={participant.display_name}
                      className="w-6 h-6 rounded-full object-cover shrink-0 bg-[#1D2027] ring-1 ring-white/10"
                    />
                    <span className="text-xs font-semibold text-[#FAFAFA] truncate">
                      {participant.display_name}
                    </span>
                  </div>
                  <div className="space-y-1.5">
                    {participant.members.map((m) => (
                      <div key={m.user_id} className="flex items-center gap-2.5">
                        <img
                          src={m.avatar_url}
                          alt={m.username}
                          className="w-6 h-6 rounded-full object-cover shrink-0 bg-[#1D2027] ring-1 ring-white/10"
                        />
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center gap-1.5">
                            <span className="text-xs font-medium text-[#F4F4F5] truncate">
                              {m.game_nick}
                            </span>
                            {m.role_tag && (
                              <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-[#3B82F6]/15 border border-[#3B82F6]/30 text-[#93C5FD] shrink-0">
                                {m.role_tag}
                              </span>
                            )}
                            {m.is_substitute && (
                              <span className="text-[10px] px-1 py-0.2 rounded bg-[#F59E0B]/15 text-[#FCD34D] shrink-0">
                                Запас
                              </span>
                            )}
                          </div>
                          <div className="text-[11px] text-[#71717A] truncate">
                            @{m.username}
                            {m.is_captain ? ' · Капитан' : ''}
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="flex items-center gap-2.5">
                  <img
                    src={participant.avatar_url}
                    alt={participant.username}
                    className="w-8 h-8 rounded-full object-cover shrink-0 bg-[#1D2027] ring-1 ring-white/10"
                  />
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-[#FAFAFA] truncate">
                      {participant.display_name}
                    </div>
                    <div className="text-[11px] text-[#71717A] truncate">
                      @{participant.username}
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>,
          document.body
        )}
    </div>
  );
}
