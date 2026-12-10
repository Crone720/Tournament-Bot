import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { IconBracket, IconDiscord, IconExternal } from '../components/Icons';

export function LandingPage() {
  const navigate = useNavigate();
  const [checking, setChecking] = useState(true);
  const [isAuthed, setIsAuthed] = useState(false);
  const [bracketId, setBracketId] = useState('');

  useEffect(() => {
    api
      .me()
      .then(() => setIsAuthed(true))
      .catch(() => setIsAuthed(false))
      .finally(() => setChecking(false));
  }, []);

  const handleOpenBracket = (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = bracketId.trim();
    if (!cleaned) return;
    navigate(`/see?id=${encodeURIComponent(cleaned)}`);
  };

  return (
    <div className="min-h-screen bg-[#09090B] text-[#F4F4F5] flex flex-col">

      <header className="border-b border-white/[0.06] bg-[#09090B]/80 backdrop-blur-md sticky top-0 z-20">
        <div className="max-w-6xl mx-auto px-6 h-14 flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-md bg-white/[0.06] border border-white/[0.1] flex items-center justify-center text-[#F4F4F5]">
              <IconBracket className="w-3.5 h-3.5" />
            </div>
            <span className="text-[13px] font-semibold tracking-[-0.01em] text-[#F4F4F5]">
              TournamentBot
            </span>
          </div>

          {!checking &&
            (isAuthed ? (
              <button
                type="button"
                onClick={() => navigate('/dashboard')}
                className="px-3.5 py-1.5 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
              >
                Открыть Dashboard
              </button>
            ) : (
              <a
                href={api.loginUrl}
                className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-md bg-[#5865F2] hover:bg-[#4752C4] text-xs font-medium text-white transition-colors"
              >
                <IconDiscord className="w-3.5 h-3.5" />
                Войти через Discord
              </a>
            ))}
        </div>
      </header>

      <main className="flex-1 flex items-center">
        <div className="max-w-6xl mx-auto px-6 py-16 lg:py-20 w-full grid grid-cols-1 lg:grid-cols-[1.15fr_0.85fr] gap-12 lg:gap-16 items-center">

          <div className="space-y-8">
            <div className="space-y-4">
              <div className="inline-flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.12em] text-[#71717A]">
                <span className="w-1.5 h-1.5 rounded-full bg-[#22C55E]" />
                Discord Esports Operations
              </div>
              <h1 className="text-3xl sm:text-[42px] font-semibold tracking-[-0.03em] text-[#FAFAFA] leading-[1.1]">
                Управление турнирами и live-сетками без лишнего шума
              </h1>
              <p className="text-[15px] text-[#A1A1AA] leading-relaxed max-w-xl">
                Создавайте турниры с точным предпросмотром Discord, модерируйте составы команд,
                ведите счёт по картам и открывайте публичную сетку в реальном времени.
              </p>
            </div>

            <div className="flex flex-col sm:flex-row sm:items-center gap-3">
              {isAuthed ? (
                <button
                  type="button"
                  onClick={() => navigate('/dashboard')}
                  className="inline-flex items-center justify-center gap-2 px-5 py-2.5 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] text-sm font-semibold text-[#09090B] transition-colors cursor-pointer"
                >
                  Перейти в Dashboard
                </button>
              ) : (
                <a
                  href={api.loginUrl}
                  className="inline-flex items-center justify-center gap-2.5 px-5 py-2.5 rounded-md bg-[#5865F2] hover:bg-[#4752C4] text-sm font-medium text-white transition-colors"
                >
                  <IconDiscord className="w-4 h-4" />
                  Войти через Discord
                </a>
              )}

              <form onSubmit={handleOpenBracket} className="flex items-center gap-2 flex-1 max-w-sm">
                <input
                  type="text"
                  value={bracketId}
                  onChange={(e) => setBracketId(e.target.value)}
                  placeholder="Код или ID сетки (TRN-...)"
                  className="input-dark flex-1 px-3 py-2.5 rounded-md text-sm font-mono"
                />
                <button
                  type="submit"
                  className="inline-flex items-center gap-1.5 px-3.5 py-2.5 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.09] text-sm font-medium text-[#E4E4E7] transition-colors cursor-pointer shrink-0"
                >
                  <IconExternal className="w-3.5 h-3.5 text-[#A1A1AA]" />
                  Открыть
                </button>
              </form>
            </div>

            <div className="pt-6 border-t border-white/[0.07] grid grid-cols-1 sm:grid-cols-3 gap-6">
              <div className="space-y-1">
                <div className="text-[11px] font-mono text-[#71717A]">01 / DISCORD V2</div>
                <div className="text-[13px] font-medium text-[#E4E4E7]">Предпросмотр 1 в 1</div>
                <p className="text-xs text-[#71717A] leading-relaxed">
                  Живой рендер карточки турнира и публикация прямо в выбранный канал.
                </p>
              </div>
              <div className="space-y-1">
                <div className="text-[11px] font-mono text-[#71717A]">02 / LIVE BRACKET</div>
                <div className="text-[13px] font-medium text-[#E4E4E7]">Синхронные матчи</div>
                <p className="text-xs text-[#71717A] leading-relaxed">
                  Single, Double и Group + Playoffs с автообновлением публичной страницы.
                </p>
              </div>
              <div className="space-y-1">
                <div className="text-[11px] font-mono text-[#71717A]">03 / ROSTERS & SHEETS</div>
                <div className="text-[13px] font-medium text-[#E4E4E7]">Контроль составов</div>
                <p className="text-xs text-[#71717A] leading-relaxed">
                  Поигроковая модерация, роли, замены и автосинхронизация с Google Sheets.
                </p>
              </div>
            </div>
          </div>

          <div className="hidden lg:block">
            <div className="surface-card rounded-xl overflow-hidden bg-dot-grid">
              <div className="px-4 py-3 border-b border-white/[0.06] bg-[#111216]/90 flex items-center justify-between">
                <div className="flex items-center gap-2 text-xs">
                  <span className="font-mono text-[#71717A]">TRN-LIVE</span>
                  <span className="text-white/15">/</span>
                  <span className="font-medium text-[#E4E4E7]">Grand Final · BO3</span>
                </div>
                <span className="inline-flex items-center gap-1.5 text-[11px] font-mono text-[#4ADE80]">
                  <span className="w-1.5 h-1.5 rounded-full bg-[#22C55E] animate-pulse" />
                  LIVE
                </span>
              </div>

              <div className="p-6 space-y-4">

                <div className="rounded-lg bg-[#111216] border border-white/[0.08] overflow-hidden">
                  <div className="px-3 py-1.5 border-b border-white/[0.05] flex items-center justify-between text-[11px] font-mono text-[#71717A]">
                    <span>M07 · UPPER FINAL</span>
                    <span className="text-[#4ADE80]">COMPLETED</span>
                  </div>
                  <div className="divide-y divide-white/[0.05]">
                    <div className="px-3 py-2.5 flex items-center justify-between bg-[#22C55E]/[0.05]">
                      <div className="flex items-center gap-2.5">
                        <div className="w-6 h-6 rounded-full bg-white/[0.08] border border-white/[0.1] flex items-center justify-center text-[10px] font-mono text-[#E4E4E7]">
                          MK
                        </div>
                        <span className="text-[13px] font-semibold text-[#FAFAFA]">MonsterKill</span>
                      </div>
                      <span className="font-mono text-xs font-semibold px-2 py-0.5 rounded bg-[#22C55E]/15 text-[#4ADE80] tabular-nums">
                        2
                      </span>
                    </div>
                    <div className="px-3 py-2.5 flex items-center justify-between">
                      <div className="flex items-center gap-2.5">
                        <div className="w-6 h-6 rounded-full bg-white/[0.04] border border-white/[0.07] flex items-center justify-center text-[10px] font-mono text-[#71717A]">
                          VX
                        </div>
                        <span className="text-[13px] text-[#A1A1AA]">Vortex Five</span>
                      </div>
                      <span className="font-mono text-xs px-2 py-0.5 rounded bg-white/[0.04] text-[#71717A] tabular-nums">
                        1
                      </span>
                    </div>
                  </div>
                </div>

                <div className="rounded-lg bg-[#111216] border border-white/[0.07] p-3.5 space-y-2.5">
                  <div className="flex items-center justify-between text-[11px] font-mono text-[#71717A]">
                    <span>ROSTER PREVIEW</span>
                    <span>5 MAIN · 1 SUB</span>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {[
                      ['kuro', 'Carry'],
                      ['raze', 'Mid'],
                      ['nyx', 'Offlane'],
                      ['mira', 'Support 4'],
                      ['sol', 'Support 5'],
                    ].map(([nick, role]) => (
                      <div
                        key={nick}
                        className="inline-flex items-center gap-1.5 px-2 py-1 rounded bg-[#16181D] border border-white/[0.07] text-[11px]"
                      >
                        <span className="text-[#E4E4E7] font-medium">{nick}</span>
                        <span className="text-[#71717A] font-mono text-[10px]">{role}</span>
                      </div>
                    ))}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </main>
    </div>
  );
}
