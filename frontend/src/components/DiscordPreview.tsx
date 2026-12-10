import type { WinnerPlacement } from '../types';

export interface DiscordPreviewProps {
  name: string;
  description: string;
  prizePool: string;
  tournamentType: 'solo' | 'group';
  teamSize: number;
  matchFormat: string;
  bracketType: string;
  winnersCount: number;
  statusLabel?: string;
  status?: string;
  regCount?: number;
  topImageUrl?: string | null;
  bottomImageUrl?: string | null;
  thumbnailUrl?: string | null;
  embedColor?: string;
  registrationEndLabel?: string;
  startAtLabel?: string;
  winners?: WinnerPlacement[];
}

const BRACKET_LABELS: Record<string, string> = {
  single_elimination: 'Single Elimination',
  double_elimination: 'Double Elimination',
  group_playoffs: 'Group + Playoffs',
};

function safeHttpUrl(url?: string | null): string | null {
  if (!url) return null;
  const trimmed = url.trim();
  return /^https?:\/\//i.test(trimmed) ? trimmed : null;
}

export function DiscordPreview(props: DiscordPreviewProps) {
  const accent = /^#[0-9a-fA-F]{6}$/.test(props.embedColor || '')
    ? props.embedColor
    : '#2F3136';

  const topImg = safeHttpUrl(props.topImageUrl);
  const thumbImg = safeHttpUrl(props.thumbnailUrl);
  const bottomImg = safeHttpUrl(props.bottomImageUrl);

  const normalizedPrize = (props.prizePool || '—').replace(/\\n/g, '\n').trim();
  const isMultilinePrize = normalizedPrize.includes('\n');
  const typeLabel =
    props.tournamentType === 'group'
      ? `Group (командный) (${props.teamSize} игр.)`
      : 'Solo (индивидуальный)';
  const unit = props.tournamentType === 'group' ? 'команд' : 'участников';
  const joinDisabled = props.status !== undefined && props.status !== 'registration_open';

  return (
    <div className="rounded-lg bg-[#313338] border border-[#1E1F22] p-4 font-sans text-[#DBDEE1] select-none">

      <div className="flex items-start gap-3">
        <div className="w-10 h-10 rounded-full bg-[#5865F2] flex items-center justify-center shrink-0 text-white font-semibold text-xs">
          TB
        </div>

        <div className="min-w-0 flex-1">
          <div className="flex items-center gap-1.5 mb-1.5">
            <span className="text-[15px] font-medium text-[#F2F3F5] leading-none">
              ProviderBot_1
            </span>
            <span className="inline-flex items-center px-1.5 py-[2px] rounded-[3px] bg-[#5865F2] text-white text-[10px] font-semibold tracking-wide leading-none">
              APP
            </span>
            <span className="text-[12px] text-[#949BA4] ml-0.5">Сегодня, 18:00</span>
          </div>

          <div
            className="rounded-lg bg-[#2B2D31] border border-[#3F4147]/70 overflow-hidden max-w-[540px]"
            style={{ borderLeftWidth: '4px', borderLeftColor: accent }}
          >
            <div className="p-4 space-y-3">

              {topImg && (
                <div className="rounded-md overflow-hidden bg-[#1E1F22]">
                  <img
                    src={topImg}
                    alt="Top banner"
                    className="w-full max-h-48 object-cover block"
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).style.display = 'none';
                    }}
                  />
                </div>
              )}

              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0 flex-1">
                  <h3 className="text-[20px] font-bold text-[#F2F3F5] leading-snug break-words">
                    {props.name || 'Название турнира'}
                  </h3>
                  <p className="text-[14px] text-[#DBDEE1] mt-1 whitespace-pre-wrap break-words leading-[1.375]">
                    {props.description || 'Описание турнира появится здесь.'}
                  </p>
                </div>
                {thumbImg && (
                  <img
                    src={thumbImg}
                    alt="Thumbnail"
                    className="w-20 h-20 rounded-md object-cover shrink-0 bg-[#1E1F22]"
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).style.display = 'none';
                    }}
                  />
                )}
              </div>

              <div className="h-px bg-[#3F4147]" />

              <div className="text-[14px] leading-[1.45] text-[#DBDEE1] space-y-0.5">
                {isMultilinePrize ? (
                  <div>
                    <strong className="font-semibold text-[#F2F3F5]">Призовой фонд:</strong>
                    <div className="whitespace-pre-wrap">{normalizedPrize}</div>
                  </div>
                ) : (
                  <div>
                    <strong className="font-semibold text-[#F2F3F5]">Призовой фонд:</strong>{' '}
                    {normalizedPrize}
                  </div>
                )}
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Тип турнира:</strong> {typeLabel}
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Формат матчей:</strong>{' '}
                  {(props.matchFormat || 'bo3').toUpperCase()}
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Тип сетки:</strong>{' '}
                  {BRACKET_LABELS[props.bracketType] || props.bracketType}
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Призовых мест:</strong>{' '}
                  {props.winnersCount || 1}
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Окончание регистрации:</strong>{' '}
                  <span className="bg-[#383A40] px-1 py-0.5 rounded text-[13px]">
                    {props.registrationEndLabel || 'Не указано'}
                  </span>
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Начало турнира:</strong>{' '}
                  <span className="bg-[#383A40] px-1 py-0.5 rounded text-[13px]">
                    {props.startAtLabel || 'Не указано'}
                  </span>
                </div>
                <div>
                  <strong className="font-semibold text-[#F2F3F5]">Статус:</strong>{' '}
                  {props.statusLabel || 'Черновик'}
                </div>
              </div>

              {props.winners && props.winners.length > 0 && (
                <>
                  <div className="h-px bg-[#3F4147]" />
                  <div className="space-y-1">
                    <div className="text-[15px] font-semibold text-[#F2F3F5]">Победители</div>
                    {props.winners.map((w) => (
                      <div key={w.place} className="text-[14px]">
                        <strong className="font-semibold text-[#F2F3F5]">{w.place} место</strong> —{' '}
                        <span className="bg-[#5865F2]/25 text-[#C9CDFB] px-1 rounded font-medium">
                          @{w.participant.username}
                        </span>
                      </div>
                    ))}
                  </div>
                </>
              )}

              {bottomImg && (
                <div className="rounded-md overflow-hidden bg-[#1E1F22]">
                  <img
                    src={bottomImg}
                    alt="Bottom banner"
                    className="w-full max-h-48 object-cover block"
                    onError={(e) => {
                      (e.currentTarget as HTMLImageElement).style.display = 'none';
                    }}
                  />
                </div>
              )}

              <div className="h-px bg-[#3F4147]" />

              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={joinDisabled}
                  className={`px-4 py-1.5 rounded-[3px] text-[14px] font-medium transition-colors ${
                    joinDisabled
                      ? 'bg-[#5865F2]/50 text-white/60 cursor-not-allowed'
                      : 'bg-[#5865F2] text-white'
                  }`}
                >
                  Участвовать
                </button>
                <button
                  type="button"
                  className="px-4 py-1.5 rounded-[3px] bg-[#4E5058] text-white text-[14px] font-medium"
                >
                  Правила
                </button>
                <button
                  type="button"
                  className="px-4 py-1.5 rounded-[3px] bg-[#4E5058] text-white text-[14px] font-medium"
                >
                  Сетка
                </button>
              </div>

              <div className="text-[12px] text-[#949BA4] pt-0.5">
                Зарегистрировано ({unit}): {props.regCount ?? 0}
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
