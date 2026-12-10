import { useState } from 'react';
import { api } from '../api';
import type { BracketPayload, MatchItem, ParticipantItem } from '../types';
import { IconCheck, IconPause, IconPlay } from './Icons';

interface MatchManagerProps {
  bracket: BracketPayload;
  matchFormat?: 'bo1' | 'bo2' | 'bo3' | 'bo5';
  onChanged: () => Promise<void>;
  onError: (msg: string) => void;
  onSuccess?: (msg: string) => void;
}

function winsNeededForFormat(fmt?: string): number {
  switch (fmt) {
    case 'bo1':
      return 1;
    case 'bo5':
      return 3;
    case 'bo2':
    case 'bo3':
    default:
      return 2;
  }
}

function PlayerBadge({ participant }: { participant: ParticipantItem | null }) {
  if (!participant) {
    return <span className="text-sm text-[#6B7280] italic">Ожидание участника</span>;
  }
  return (
    <div className="flex items-center gap-2.5 min-w-0">
      <img
        src={participant.avatar_url}
        alt={participant.username}
        className="w-8 h-8 rounded-full object-cover shrink-0 bg-[#1E222B] border border-[#2A303C]"
      />
      <div className="min-w-0">
        <div className="text-sm font-medium text-[#F3F4F6] truncate">
          {participant.display_name}
        </div>
        <div className="text-xs text-[#8B92A0] truncate">@{participant.username}</div>
      </div>
    </div>
  );
}

export function MatchManager({
  bracket,
  matchFormat = 'bo3',
  onChanged,
  onError,
  onSuccess,
}: MatchManagerProps) {
  const [busyId, setBusyId] = useState<number | null>(null);
  const [draftScores, setDraftScores] = useState<Record<number, [number, number]>>({});
  const winsNeeded = winsNeededForFormat(matchFormat);

  const allMatches: Array<{ roundName: string; match: MatchItem }> = [];
  for (const r of bracket.rounds) {
    for (const m of r.matches) {
      if (!m.is_bye) {
        allMatches.push({ roundName: r.name, match: m });
      }
    }
  }

  if (allMatches.length === 0) {
    return (
      <div className="rounded-lg border border-[#232833] bg-[#12151A] p-8 text-center text-sm text-[#8B92A0]">
        Матчи ещё не созданы. Запустите турнир, чтобы сформировать сетку.
      </div>
    );
  }

  const getScore = (m: MatchItem): [number, number] =>
    draftScores[m.id] ?? [m.score_p1, m.score_p2];

  const handleStepScore = async (m: MatchItem, slot: 1 | 2, delta: number) => {
    const [s1, s2] = getScore(m);
    const next1 = slot === 1 ? Math.max(0, s1 + delta) : s1;
    const next2 = slot === 2 ? Math.max(0, s2 + delta) : s2;
    setDraftScores((prev) => ({ ...prev, [m.id]: [next1, next2] }));

    if (m.status !== 'completed') {
      setBusyId(m.id);
      try {
        await api.updateMatchScore(m.id, next1, next2, false);
        await onChanged();
      } catch (e) {
        onError(e instanceof Error ? e.message : 'Ошибка обновления счёта');
      } finally {
        setBusyId(null);
      }
    }
  };

  const handleConfirmVictory = async (m: MatchItem, winnerSlot?: 1 | 2) => {
    let [s1, s2] = getScore(m);
    if (winnerSlot === 1) {
      s1 = Math.max(s1, s2 + 1, winsNeeded);
    } else if (winnerSlot === 2) {
      s2 = Math.max(s2, s1 + 1, winsNeeded);
    }
    if (s1 === s2) {
      onError('Укажите разный счёт для определения победителя матча.');
      return;
    }
    setBusyId(m.id);
    try {
      await api.updateMatchScore(m.id, s1, s2, true);
      setDraftScores((prev) => {
        const copy = { ...prev };
        delete copy[m.id];
        return copy;
      });
      await onChanged();
      onSuccess?.(`Матч #M${m.match_number} завершён со счётом ${s1}:${s2}.`);
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Ошибка подтверждения результата');
    } finally {
      setBusyId(null);
    }
  };

  const handleStart = async (m: MatchItem) => {
    setBusyId(m.id);
    try {
      await api.startMatch(m.id);
      await onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Ошибка запуска матча');
    } finally {
      setBusyId(null);
    }
  };

  const handlePause = async (m: MatchItem) => {
    setBusyId(m.id);
    try {
      await api.pauseMatch(m.id, !m.is_paused);
      await onChanged();
    } catch (e) {
      onError(e instanceof Error ? e.message : 'Ошибка паузы');
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-3">
      <div className="text-xs text-[#71717A] flex flex-wrap items-center justify-between gap-2 px-1">
        <span>
          Кнопки <strong className="text-[#D4D4D8]">+ / −</strong> сразу обновляют live-счёт в сетке
          без завершения матча.
        </span>
        <span className="font-mono uppercase text-[11px] text-[#A1A1AA]">
          Формат {matchFormat.toUpperCase()} · до {winsNeeded}{' '}
          {winsNeeded === 1 ? 'победы' : 'побед'}
        </span>
      </div>
      {allMatches.map(({ roundName, match }) => {
        const [s1, s2] = getScore(match);
        const ready = Boolean(match.participant1 && match.participant2);
        const isBusy = busyId === match.id;
        const isDone = match.status === 'completed';

        return (
          <div key={match.id} className="surface-card rounded-xl p-4 space-y-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <span className="font-mono font-semibold text-[#FAFAFA] tabular-nums">
                  M{match.match_number}
                </span>
                <span className="text-white/15">/</span>
                <span className="text-[#A1A1AA]">{roundName}</span>
              </div>
              <span
                className={`text-[11px] font-mono px-2.5 py-0.5 rounded-full border ${
                  match.status === 'in_progress'
                    ? 'border-[#3B82F6]/40 bg-[#3B82F6]/10 text-[#93C5FD]'
                    : isDone
                      ? 'border-[#22C55E]/35 bg-[#22C55E]/10 text-[#4ADE80]'
                      : 'border-white/[0.08] bg-white/[0.04] text-[#A1A1AA]'
                }`}
              >
                {match.is_paused ? 'На паузе' : match.status_label}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-[1fr_auto_1fr] items-center gap-3">

              <div className="flex items-center justify-between gap-3 rounded-lg bg-[#0C0D10] border border-white/[0.07] px-3.5 py-2.5">
                <PlayerBadge participant={match.participant1} />
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={!ready || isBusy}
                    onClick={() => handleStepScore(match, 1, -1)}
                    className="w-7 h-7 rounded-md bg-white/[0.06] hover:bg-white/[0.12] disabled:opacity-35 text-sm text-[#E4E4E7] transition-colors cursor-pointer"
                  >
                    −
                  </button>
                  <span className="w-7 text-center font-mono tabular-nums text-base font-semibold text-[#FAFAFA]">
                    {s1}
                  </span>
                  <button
                    type="button"
                    disabled={!ready || isBusy}
                    onClick={() => handleStepScore(match, 1, 1)}
                    className="w-7 h-7 rounded-md bg-white/[0.06] hover:bg-white/[0.12] disabled:opacity-35 text-sm text-[#E4E4E7] transition-colors cursor-pointer"
                  >
                    +
                  </button>
                </div>
              </div>

              <div className="text-center text-[11px] font-mono text-[#52525B]">VS</div>

              <div className="flex items-center justify-between gap-3 rounded-lg bg-[#0C0D10] border border-white/[0.07] px-3.5 py-2.5">
                <PlayerBadge participant={match.participant2} />
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    disabled={!ready || isBusy}
                    onClick={() => handleStepScore(match, 2, -1)}
                    className="w-7 h-7 rounded-md bg-white/[0.06] hover:bg-white/[0.12] disabled:opacity-35 text-sm text-[#E4E4E7] transition-colors cursor-pointer"
                  >
                    −
                  </button>
                  <span className="w-7 text-center font-mono tabular-nums text-base font-semibold text-[#FAFAFA]">
                    {s2}
                  </span>
                  <button
                    type="button"
                    disabled={!ready || isBusy}
                    onClick={() => handleStepScore(match, 2, 1)}
                    className="w-7 h-7 rounded-md bg-white/[0.06] hover:bg-white/[0.12] disabled:opacity-35 text-sm text-[#E4E4E7] transition-colors cursor-pointer"
                  >
                    +
                  </button>
                </div>
              </div>
            </div>

            {ready && (
              <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-white/[0.06]">
                <div className="flex flex-wrap items-center gap-2">
                  {match.status === 'scheduled' && (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handleStart(match)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white/[0.07] hover:bg-white/[0.12] border border-white/[0.1] text-xs font-medium text-[#FAFAFA] transition-colors cursor-pointer"
                    >
                      <IconPlay className="w-3.5 h-3.5" />
                      Начать матч
                    </button>
                  )}
                  {!isDone && (
                    <button
                      type="button"
                      disabled={isBusy}
                      onClick={() => handlePause(match)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-transparent hover:bg-white/[0.05] border border-white/[0.08] text-xs font-medium text-[#A1A1AA] transition-colors cursor-pointer"
                    >
                      <IconPause className="w-3.5 h-3.5" />
                      {match.is_paused ? 'Снять паузу' : 'Пауза'}
                    </button>
                  )}
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  {!isDone ? (
                    <>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleConfirmVictory(match, 1)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 disabled:opacity-50 text-xs font-medium text-[#4ADE80] transition-colors cursor-pointer"
                      >
                        <IconCheck className="w-3.5 h-3.5" />
                        Победа: {match.participant1?.display_name}
                      </button>
                      <button
                        type="button"
                        disabled={isBusy}
                        onClick={() => handleConfirmVictory(match, 2)}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 disabled:opacity-50 text-xs font-medium text-[#4ADE80] transition-colors cursor-pointer"
                      >
                        <IconCheck className="w-3.5 h-3.5" />
                        Победа: {match.participant2?.display_name}
                      </button>
                      {s1 !== s2 && Math.max(s1, s2) >= winsNeeded && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleConfirmVictory(match)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] disabled:opacity-50 text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
                        >
                          <IconCheck className="w-3.5 h-3.5" />
                          {isBusy ? 'Сохранение...' : `Завершить матч (${s1}:${s2})`}
                        </button>
                      )}
                    </>
                  ) : (
                    <>
                      <span className="text-xs font-mono text-[#4ADE80]">
                        Победитель:{' '}
                        {match.winner_id === match.participant1?.id
                          ? match.participant1?.display_name
                          : match.participant2?.display_name}
                      </span>
                      {(s1 !== match.score_p1 || s2 !== match.score_p2) && s1 !== s2 && (
                        <button
                          type="button"
                          disabled={isBusy}
                          onClick={() => handleConfirmVictory(match)}
                          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] disabled:opacity-50 text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
                        >
                          <IconCheck className="w-3.5 h-3.5" />
                          {isBusy ? 'Обновление...' : `Обновить счёт (${s1}:${s2})`}
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
