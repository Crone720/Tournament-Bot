import { useCallback, useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { api } from '../api';
import { IconBracket, IconRefresh, IconTrophy } from '../components/Icons';
import { VisualBracket } from '../components/VisualBracket';
import type { PublicBracketResponse } from '../types';

export function PublicBracketPage() {
  const [params] = useSearchParams();
  const idParam = params.get('id') || '';

  const [data, setData] = useState<PublicBracketResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [lastUpdated, setLastUpdated] = useState<Date | null>(null);

  const load = useCallback(
    async (silent = false) => {
      if (!idParam) {
        setError('Не указан параметр ?id= в ссылке.');
        setLoading(false);
        return;
      }
      if (!silent) setLoading(true);
      try {
        const res = await api.getPublicBracket(idParam);
        setData(res);
        setError(null);
        setLastUpdated(new Date());
      } catch (e) {
        setError(e instanceof Error ? e.message : 'Не удалось загрузить турнир');
      } finally {
        setLoading(false);
      }
    },
    [idParam]
  );

  useEffect(() => {
    void load(false);
  }, [load]);

  useEffect(() => {
    if (!data?.is_live) return;
    const timer = window.setInterval(() => {
      void load(true);
    }, 3000);
    return () => window.clearInterval(timer);
  }, [data?.is_live, load]);

  return (
    <div className="min-h-screen bg-[#09090B] text-[#F4F4F5] flex flex-col">
      <header className="border-b border-white/[0.06] bg-[#09090B]/85 backdrop-blur-md sticky top-0 z-30">
        <div className="max-w-[1480px] mx-auto px-6 h-14 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <Link
              to="/"
              className="w-7 h-7 rounded-md bg-white/[0.06] hover:bg-white/[0.1] border border-white/[0.1] flex items-center justify-center text-[#F4F4F5] shrink-0 transition-colors"
            >
              <IconBracket className="w-3.5 h-3.5" />
            </Link>
            <div className="min-w-0 flex items-center gap-2.5">
              <h1 className="text-sm font-semibold tracking-[-0.01em] text-[#FAFAFA] truncate">
                {data?.tournament.name || 'Турнирная сетка'}
              </h1>
              {data && (
                <div className="hidden md:flex items-center gap-1.5 text-[11px] font-mono text-[#71717A]">
                  <span>·</span>
                  <span>{data.tournament.public_code}</span>
                  <span>·</span>
                  <span>{data.tournament.bracket_type_label}</span>
                  <span>·</span>
                  <span>{data.tournament.match_format_label}</span>
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            {data?.is_live && (
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-[#22C55E]/30 bg-[#22C55E]/10 text-[11px] font-mono font-medium text-[#4ADE80]">
                <span className="w-1.5 h-1.5 rounded-full bg-[#22C55E] animate-pulse" />
                LIVE
              </div>
            )}
            {data?.tournament.status === 'completed' && (
              <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border border-white/[0.1] bg-white/[0.04] text-[11px] font-medium text-[#D4D4D8]">
                Итоговая сетка
              </div>
            )}
            {lastUpdated && (
              <span className="hidden sm:inline text-[11px] font-mono text-[#52525B] tabular-nums">
                {lastUpdated.toLocaleTimeString('ru-RU')}
              </span>
            )}
            <button
              type="button"
              onClick={() => void load(true)}
              className="p-1.5 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.08] text-[#A1A1AA] hover:text-[#F4F4F5] transition-colors cursor-pointer"
              title="Обновить"
            >
              <IconRefresh className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </header>

      <main className="flex-1 max-w-[1480px] w-full mx-auto px-6 py-7 space-y-6">
        {loading && (
          <div className="surface-card rounded-xl p-12 text-center text-sm text-[#71717A]">
            Загрузка турнирной сетки...
          </div>
        )}

        {!loading && error && (
          <div className="rounded-xl border border-[#F43F5E]/30 bg-[#F43F5E]/10 p-5 text-sm text-[#FDA4AF]">
            {error}
          </div>
        )}

        {!loading && data && (
          <>

            {data.bracket.winners.length > 0 && (
              <section className="surface-card rounded-xl p-5 space-y-3.5">
                <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.1em] text-[#A1A1AA]">
                  <IconTrophy className="w-3.5 h-3.5 text-[#EAB308]" />
                  Победители турнира
                </div>
                <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                  {data.bracket.winners.map((w) => (
                    <div
                      key={w.place}
                      className="flex items-center gap-3 rounded-lg bg-[#16181D] border border-white/[0.07] px-4 py-3"
                    >
                      <div
                        className={`w-7 h-7 rounded-full flex items-center justify-center text-xs font-mono font-semibold tabular-nums shrink-0 border ${
                          w.place === 1
                            ? 'bg-[#EAB308]/15 border-[#EAB308]/40 text-[#FDE047]'
                            : w.place === 2
                              ? 'bg-white/[0.08] border-white/[0.2] text-[#E4E4E7]'
                              : 'bg-[#D97706]/15 border-[#D97706]/35 text-[#FDBA74]'
                        }`}
                      >
                        {w.place}
                      </div>
                      <img
                        src={w.participant.avatar_url}
                        alt={w.participant.username}
                        className="w-9 h-9 rounded-full object-cover shrink-0 bg-[#1E2128] border border-white/[0.08]"
                      />
                      <div className="min-w-0">
                        <div className="text-sm font-semibold text-[#FAFAFA] truncate">
                          {w.participant.display_name}
                        </div>
                        <div className="text-xs text-[#71717A] truncate">
                          @{w.participant.username}
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            )}

            <div className="surface-card rounded-xl p-5 bg-dot-grid space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#71717A]">
                <span>Наведите на участника или команду, чтобы увидеть профиль и состав.</span>
                <span className="font-mono">{data.tournament.status_label}</span>
              </div>
              <VisualBracket bracket={data.bracket} />
            </div>
          </>
        )}
      </main>
    </div>
  );
}
