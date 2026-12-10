import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import type { BracketPayload, BracketRoundItem, MatchItem } from '../types';
import { PlayerHoverCard } from './PlayerHoverCard';

interface VisualBracketProps {
  bracket: BracketPayload;
}

interface ConnectorLine {
  id: string;
  d: string;
  active: boolean;
}

const SECTION_META: Array<{ key: string; title: string }> = [
  { key: 'winners', title: 'Верхняя сетка' },
  { key: 'playoffs', title: 'Плей-офф' },
  { key: 'losers', title: 'Нижняя сетка' },
  { key: 'grand_final', title: 'Гранд-финал' },
];

function MatchCard({
  match,
  registerRef,
}: {
  match: MatchItem;
  registerRef?: (matchId: number, el: HTMLDivElement | null) => void;
}) {
  const isLive = match.status === 'in_progress';
  const isDone = match.status === 'completed';
  const p1Won = isDone && match.winner_id !== null && match.winner_id === match.participant1?.id;
  const p2Won = isDone && match.winner_id !== null && match.winner_id === match.participant2?.id;

  return (
    <div
      ref={(el) => registerRef?.(match.id, el)}
      className={`relative z-10 w-[260px] rounded-lg bg-[#111216] border overflow-hidden transition-colors shadow-[inset_0_1px_0_rgba(255,255,255,0.035)] ${
        isLive ? 'border-[#3B82F6]/70' : 'border-white/[0.08]'
      }`}
    >
      <div className="flex items-center justify-between px-3 py-1.5 border-b border-white/[0.06] bg-[#15171D] text-[10px] font-mono uppercase tracking-wider text-[#71717A]">
        <span className="tabular-nums font-medium">M{match.match_number}</span>
        <span
          className={
            isLive
              ? 'text-[#60A5FA] font-medium inline-flex items-center gap-1'
              : isDone
                ? 'text-[#4ADE80]'
                : 'text-[#52525B]'
          }
        >
          {isLive && <span className="w-1.5 h-1.5 rounded-full bg-[#3B82F6] animate-pulse" />}
          {match.is_paused ? 'Пауза' : match.status_label}
        </span>
      </div>

      <div
        className={`flex items-center justify-between gap-2 px-3 py-2 border-b border-white/[0.05] border-l-2 ${
          p1Won ? 'bg-[#22C55E]/[0.06] border-l-[#22C55E]' : 'border-l-transparent'
        }`}
      >
        <div className="min-w-0 flex-1">
          <PlayerHoverCard
            participant={match.participant1}
            isBye={match.is_bye}
            isWinner={p1Won}
          />
        </div>
        <span
          className={`font-mono tabular-nums text-xs font-semibold px-1.5 py-0.5 rounded min-w-[24px] text-center ${
            p1Won ? 'bg-[#22C55E]/15 text-[#4ADE80]' : 'bg-white/[0.05] text-[#A1A1AA]'
          }`}
        >
          {match.is_bye ? '—' : match.score_p1}
        </span>
      </div>

      <div
        className={`flex items-center justify-between gap-2 px-3 py-2 border-l-2 ${
          p2Won ? 'bg-[#22C55E]/[0.06] border-l-[#22C55E]' : 'border-l-transparent'
        }`}
      >
        <div className="min-w-0 flex-1">
          <PlayerHoverCard
            participant={match.participant2}
            isBye={match.is_bye}
            isWinner={p2Won}
          />
        </div>
        <span
          className={`font-mono tabular-nums text-xs font-semibold px-1.5 py-0.5 rounded min-w-[24px] text-center ${
            p2Won ? 'bg-[#22C55E]/15 text-[#4ADE80]' : 'bg-white/[0.05] text-[#A1A1AA]'
          }`}
        >
          {match.is_bye ? '—' : match.score_p2}
        </span>
      </div>
    </div>
  );
}

function EliminationTree({ title, rounds }: { title: string; rounds: BracketRoundItem[] }) {
  const roundsKey = rounds
    .map(
      (r) =>
        `${r.id}:${r.matches
          .map(
            (m) =>
              `${m.id}-${m.status}-${m.winner_id ?? 0}-${m.score_p1}-${m.score_p2}-${m.is_paused ? 1 : 0}-${m.participant1?.id ?? 0}-${m.participant2?.id ?? 0}`
          )
          .join(',')}`
    )
    .join('|');
  const sorted = useMemo(
    () => [...rounds].sort((a, b) => a.round_number - b.round_number),

    [roundsKey]
  );

  const viewportRef = useRef<HTMLDivElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const cardRefs = useRef<Map<number, HTMLDivElement>>(new Map());
  const lastSigRef = useRef<string>('');
  const [lines, setLines] = useState<ConnectorLine[]>([]);
  const [svgSize, setSvgSize] = useState<{ w: number; h: number }>({ w: 0, h: 0 });

  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState<{ x: number; y: number }>({ x: 0, y: 0 });
  const [dragging, setDragging] = useState(false);
  const dragStartRef = useRef<{ x: number; y: number; panX: number; panY: number } | null>(null);
  const zoomRef = useRef(zoom);
  zoomRef.current = zoom;

  const clampZoom = (z: number) => Math.min(1.8, Math.max(0.35, Number(z.toFixed(2))));

  const registerRef = useCallback((matchId: number, el: HTMLDivElement | null) => {
    if (el) {
      cardRefs.current.set(matchId, el);
    } else {
      cardRefs.current.delete(matchId);
    }
  }, []);

  const recomputeLines = useCallback(() => {
    const container = containerRef.current;
    if (!container) return;

    const z = zoomRef.current || 1;
    const cRect = container.getBoundingClientRect();
    const newLines: ConnectorLine[] = [];

    const matchIdsInTree = new Set<number>();
    const allMatches: MatchItem[] = [];
    for (const r of sorted) {
      for (const m of r.matches) {
        matchIdsInTree.add(m.id);
        allMatches.push(m);
      }
    }

    for (const m of allMatches) {
      if (!m.next_winner_match_id || !matchIdsInTree.has(m.next_winner_match_id)) {
        continue;
      }
      const fromEl = cardRefs.current.get(m.id);
      const toEl = cardRefs.current.get(m.next_winner_match_id);
      if (!fromEl || !toEl) continue;

      const fRect = fromEl.getBoundingClientRect();
      const tRect = toEl.getBoundingClientRect();

      const x1 = (fRect.right - cRect.left) / z;
      const y1 = (fRect.top - cRect.top + fRect.height / 2) / z;
      const x2 = (tRect.left - cRect.left) / z;
      const y2 = (tRect.top - cRect.top + tRect.height / 2) / z;
      const midX = x1 + (x2 - x1) / 2;

      const d = `M ${x1} ${y1} H ${midX} V ${y2} H ${x2}`;
      newLines.push({
        id: `${m.id}->${m.next_winner_match_id}`,
        d,
        active: m.status === 'completed' && m.winner_id !== null,
      });
    }

    const w = container.scrollWidth;
    const h = container.scrollHeight;
    const sig = `${w}x${h}|${newLines.map((l) => `${l.id}:${l.d}:${l.active}`).join(';')}`;
    if (sig === lastSigRef.current) return;
    lastSigRef.current = sig;

    setSvgSize({ w, h });
    setLines(newLines);
  }, [sorted]);

  useLayoutEffect(() => {
    recomputeLines();
  }, [recomputeLines]);

  useEffect(() => {
    const container = containerRef.current;
    if (!container) return;
    const ro = new ResizeObserver(() => recomputeLines());
    ro.observe(container);
    window.addEventListener('resize', recomputeLines);
    return () => {
      ro.disconnect();
      window.removeEventListener('resize', recomputeLines);
    };
  }, [recomputeLines]);

  useEffect(() => {
    const vp = viewportRef.current;
    if (!vp) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const rect = vp.getBoundingClientRect();
      const mouseX = e.clientX - rect.left;
      const mouseY = e.clientY - rect.top;

      setZoom((prevZoom) => {
        const factor = e.deltaY < 0 ? 1.1 : 0.91;
        const nextZoom = clampZoom(prevZoom * factor);
        if (nextZoom === prevZoom) return prevZoom;
        const ratio = nextZoom / prevZoom;
        setPan((prevPan) => ({
          x: mouseX - (mouseX - prevPan.x) * ratio,
          y: mouseY - (mouseY - prevPan.y) * ratio,
        }));
        return nextZoom;
      });
    };
    vp.addEventListener('wheel', onWheel, { passive: false });
    return () => vp.removeEventListener('wheel', onWheel);
  }, []);

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    if (e.button !== 0) return;
    if ((e.target as HTMLElement).closest('button')) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(true);
    dragStartRef.current = { x: e.clientX, y: e.clientY, panX: pan.x, panY: pan.y };
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging || !dragStartRef.current) return;
    const dx = e.clientX - dragStartRef.current.x;
    const dy = e.clientY - dragStartRef.current.y;
    setPan({ x: dragStartRef.current.panX + dx, y: dragStartRef.current.panY + dy });
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
    setDragging(false);
    dragStartRef.current = null;
  };

  const handleResetView = () => {
    setZoom(1);
    setPan({ x: 0, y: 0 });
  };

  if (sorted.length === 0) return null;

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A]">
          {title}
        </div>
        <div className="inline-flex items-center gap-1 rounded-md bg-[#111216] border border-white/[0.08] p-0.5 text-[11px] font-mono">
          <button
            type="button"
            onClick={() => setZoom((z) => clampZoom(z - 0.15))}
            className="px-2 py-1 rounded hover:bg-white/[0.07] text-[#D4D4D8] cursor-pointer"
            title="Отдалить"
          >
            −
          </button>
          <span className="px-1.5 text-[#A1A1AA] tabular-nums min-w-[44px] text-center">
            {Math.round(zoom * 100)}%
          </span>
          <button
            type="button"
            onClick={() => setZoom((z) => clampZoom(z + 0.15))}
            className="px-2 py-1 rounded hover:bg-white/[0.07] text-[#D4D4D8] cursor-pointer"
            title="Приблизить"
          >
            +
          </button>
          <button
            type="button"
            onClick={handleResetView}
            className="px-2 py-1 rounded hover:bg-white/[0.07] text-[#A1A1AA] hover:text-[#FAFAFA] border-l border-white/[0.07] ml-0.5 cursor-pointer"
            title="Сбросить масштаб и позицию"
          >
            Сброс
          </button>
        </div>
      </div>

      <div
        ref={viewportRef}
        onPointerDown={handlePointerDown}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
        className={`relative overflow-hidden rounded-xl border border-white/[0.07] bg-[#0B0C0F] bg-dot-grid min-h-[420px] h-[62vh] max-h-[760px] select-none touch-none ${
          dragging ? 'cursor-grabbing' : 'cursor-grab'
        }`}
      >
        <div className="absolute bottom-3 left-3 z-20 pointer-events-none px-2.5 py-1 rounded-md bg-[#111216]/90 border border-white/[0.07] text-[10px] font-mono text-[#71717A]">
          Зажмите и тяните для перемещения · Колесо мыши — масштаб
        </div>

        <div
          style={{
            transform: `translate3d(${pan.x}px, ${pan.y}px, 0) scale(${zoom})`,
            transformOrigin: '0 0',
          }}
          className="inline-block p-6 will-change-transform"
        >
          <div ref={containerRef} className="relative inline-flex items-stretch gap-14 py-2">

            {lines.length > 0 && (
              <svg
                width={svgSize.w}
                height={svgSize.h}
                className="absolute inset-0 pointer-events-none z-0 overflow-visible"
              >
                {lines.map((ln) => (
                  <path
                    key={ln.id}
                    d={ln.d}
                    fill="none"
                    stroke={ln.active ? '#22C55E' : 'rgba(255,255,255,0.14)'}
                    strokeWidth={ln.active ? 1.75 : 1.25}
                    strokeLinejoin="round"
                    strokeOpacity={ln.active ? 0.7 : 1}
                  />
                ))}
              </svg>
            )}

            {sorted.map((round) => (
              <div key={round.id} className="flex flex-col shrink-0 z-10">
                <div className="text-[11px] font-mono uppercase tracking-wider text-[#A1A1AA] mb-3 px-1">
                  {round.name}
                </div>
                <div className="flex-1 flex flex-col justify-around gap-5">
                  {round.matches.map((m) => (
                    <MatchCard key={m.id} match={m} registerRef={registerRef} />
                  ))}
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
}

export function VisualBracket({ bracket }: VisualBracketProps) {
  const [expandedGroups, setExpandedGroups] = useState<Record<number, boolean>>({});

  if (!bracket.has_bracket || bracket.rounds.length === 0) {
    return (
      <div className="rounded-xl border border-white/[0.07] bg-[#111216] p-8 text-center">
        <p className="text-sm text-[#71717A]">
          Турнирная сетка ещё не сформирована. Она появится автоматически после старта турнира.
        </p>
      </div>
    );
  }

  const groupRounds = bracket.rounds.filter((r) => r.section === 'group');

  return (
    <div className="space-y-8">

      {SECTION_META.map(({ key, title }) => {
        const secRounds = bracket.rounds.filter((r) => r.section === key);
        if (secRounds.length === 0) return null;
        return <EliminationTree key={key} title={title} rounds={secRounds} />;
      })}

      {groupRounds.length > 0 && (
        <div className="space-y-4">
          <div className="text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A]">
            Групповой этап ({groupRounds.length} групп)
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {groupRounds.map((gr) => {
              const members = bracket.participants
                .filter((p) => p.group_label === gr.group_label)
                .sort((a, b) => b.points - a.points || b.wins - a.wins || a.losses - b.losses);
              const showMatches = expandedGroups[gr.id] ?? gr.matches.length <= 6;

              return (
                <div
                  key={gr.id}
                  className="rounded-xl border border-white/[0.07] bg-[#111216] overflow-hidden"
                >
                  <div className="px-4 py-2.5 border-b border-white/[0.06] bg-[#14161B] flex items-center justify-between">
                    <span className="text-xs font-semibold text-[#FAFAFA]">{gr.name}</span>
                    <button
                      type="button"
                      onClick={() =>
                        setExpandedGroups((prev) => ({ ...prev, [gr.id]: !showMatches }))
                      }
                      className="text-[11px] font-mono text-[#71717A] hover:text-[#E4E4E7] cursor-pointer"
                    >
                      {showMatches ? 'Скрыть матчи' : `Матчи (${gr.matches.length})`}
                    </button>
                  </div>
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="text-left text-[10px] font-mono uppercase tracking-wider text-[#52525B] border-b border-white/[0.05]">
                        <th className="py-2 px-4 w-10">#</th>
                        <th className="py-2 px-2">Участник / Команда</th>
                        <th className="py-2 px-3 text-right">В</th>
                        <th className="py-2 px-3 text-right">П</th>
                        <th className="py-2 px-4 text-right">Очки</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-white/[0.04]">
                      {members.map((p, idx) => (
                        <tr
                          key={p.id}
                          className={idx < 2 ? 'bg-[#22C55E]/[0.03]' : ''}
                        >
                          <td className="py-2 px-4 font-mono tabular-nums text-xs text-[#71717A]">
                            {idx + 1}
                          </td>
                          <td className="py-2 px-2">
                            <PlayerHoverCard participant={p} isWinner={idx < 2} />
                          </td>
                          <td className="py-2 px-3 text-right font-mono tabular-nums text-xs text-[#4ADE80]">
                            {p.wins}
                          </td>
                          <td className="py-2 px-3 text-right font-mono tabular-nums text-xs text-[#FDA4AF]">
                            {p.losses}
                          </td>
                          <td className="py-2 px-4 text-right font-mono tabular-nums text-xs font-semibold text-[#FAFAFA]">
                            {p.points}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {showMatches && (
                    <div className="p-3 bg-[#0C0D10] border-t border-white/[0.06] flex flex-wrap gap-2.5">
                      {gr.matches.map((m) => (
                        <MatchCard key={m.id} match={m} />
                      ))}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      )}
    </div>
  );
}
