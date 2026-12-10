import { useCallback, useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api } from '../api';
import { DiscordPreview } from '../components/DiscordPreview';
import { GuildSettingsPanel } from '../components/GuildSettingsPanel';
import {
  IconBracket,
  IconCalendar,
  IconCheck,
  IconClose,
  IconCopy,
  IconExternal,
  IconHash,
  IconLogout,
  IconPlay,
  IconPlus,
  IconRefresh,
  IconSend,
  IconSheet,
  IconTrash,
  IconUsers,
} from '../components/Icons';
import { MatchManager } from '../components/MatchManager';
import { VisualBracket } from '../components/VisualBracket';
import type {
  ChannelItem,
  GuildItem,
  TournamentDetailResponse,
  TournamentSummary,
  UserProfile,
} from '../types';

type TabKey = 'overview' | 'registrations' | 'matches' | 'bracket';

interface FormState {
  name: string;
  description: string;
  rules: string;
  prize_pool: string;
  tournament_type: 'solo' | 'group';
  team_size: number;
  substitutes_count: number;
  match_format: 'bo1' | 'bo2' | 'bo3' | 'bo5';
  bracket_type: 'single_elimination' | 'double_elimination' | 'group_playoffs';
  winners_count: number;
  top_image_url: string;
  bottom_image_url: string;
  thumbnail_url: string;
  embed_color: string;
  google_spreadsheet_url: string;
}

const EMPTY_FORM: FormState = {
  name: '',
  description: '',
  rules: '',
  prize_pool: '',
  tournament_type: 'solo',
  team_size: 5,
  substitutes_count: 0,
  match_format: 'bo3',
  bracket_type: 'single_elimination',
  winners_count: 1,
  top_image_url: '',
  bottom_image_url: '',
  thumbnail_url: '',
  embed_color: '#2F3136',
  google_spreadsheet_url: '',
};

const REJECTABLE_FIELD_OPTIONS: Array<{ key: string; label: string; teamOnly?: boolean }> = [
  { key: 'team_name', label: 'Название команды', teamOnly: true },
  { key: 'avatar_url', label: 'Аватар команды', teamOnly: true },
  { key: 'full_name', label: 'Имя' },
  { key: 'game_nick', label: 'Игровой ник' },
  { key: 'rank_mmr', label: 'Ранг / MMR / ELO' },
  { key: 'profile_url', label: 'Ссылка на профиль' },
];

const TIMEZONES = [
  'UTC+3',
  'Europe/Moscow',
  'UTC',
  'UTC+2',
  'Europe/Kyiv',
  'UTC+5',
  'Asia/Almaty',
  'UTC+1',
  'UTC-5',
];

function statusDotColor(status: string): string {
  switch (status) {
    case 'in_progress':
      return 'bg-[#22C55E]';
    case 'registration_open':
      return 'bg-[#3B82F6]';
    case 'registration_scheduled':
    case 'ready':
      return 'bg-[#F59E0B]';
    case 'completed':
      return 'bg-[#A1A1AA]';
    case 'cancelled':
      return 'bg-[#F43F5E]';
    default:
      return 'bg-[#52525B]';
  }
}

function toDatetimeLocalFormat(isoOrLocal: string): string {
  if (!isoOrLocal || !isoOrLocal.includes('T')) return isoOrLocal;
  const [datePart, timePart] = isoOrLocal.split('T');
  const [y, m, d] = datePart.split('-');
  return `${d}.${m}.${y} ${timePart.slice(0, 5)}`;
}

function formatPreviewTime(val: string, tz: string): string {
  if (!val) return 'Не указано';
  if (val.includes('T')) {
    return `${toDatetimeLocalFormat(val)} ${tz}`;
  }
  return `${val} ${tz}`;
}

export function DashboardPage() {
  const navigate = useNavigate();
  const [user, setUser] = useState<UserProfile | null>(null);
  const [guilds, setGuilds] = useState<GuildItem[]>([]);
  const [saEmail, setSaEmail] = useState<string | null>(null);
  const [selectedGuildId, setSelectedGuildId] = useState<string>('');
  const [channels, setChannels] = useState<ChannelItem[]>([]);
  const [tournaments, setTournaments] = useState<TournamentSummary[]>([]);

  const [mode, setMode] = useState<'view' | 'create' | 'guild_settings'>('view');
  const [selectedTournamentId, setSelectedTournamentId] = useState<number | null>(null);
  const [detail, setDetail] = useState<TournamentDetailResponse | null>(null);
  const [activeTab, setActiveTab] = useState<TabKey>('overview');

  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [pubRegEnd, setPubRegEnd] = useState('');
  const [pubStartAt, setPubStartAt] = useState('');
  const [pubTimezone, setPubTimezone] = useState('UTC+3');
  const [pubChannelId, setPubChannelId] = useState('');

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [toast, setToast] = useState<{ kind: 'ok' | 'err'; text: string } | null>(null);
  const [rejectRegId, setRejectRegId] = useState<number | null>(null);
  const [rejectFieldKey, setRejectFieldKey] = useState<string>('team_name');
  const [rejectReason, setRejectReason] = useState<string>('');
  const [guildMenuOpen, setGuildMenuOpen] = useState(false);

  const notify = useCallback((kind: 'ok' | 'err', text: string) => {
    setToast({ kind, text });
    window.setTimeout(() => setToast(null), 4500);
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const me = await api.me();
        setUser(me);
        const gRes = await api.listGuilds();
        setGuilds(gRes.guilds);
        setSaEmail(gRes.service_account_email);
        if (gRes.guilds.length > 0) {
          setSelectedGuildId(gRes.guilds[0].id);
        }
      } catch {
        navigate('/');
      } finally {
        setLoading(false);
      }
    })();
  }, [navigate]);

  const loadGuildData = useCallback(
    async (gid: string) => {
      if (!gid) return;
      try {
        const [tRes, cRes, sRes] = await Promise.all([
          api.listTournaments(gid),
          api.listChannels(gid),
          api.getGuildSettings(gid),
        ]);
        setTournaments(tRes.tournaments);
        setChannels(cRes.channels);
        setPubTimezone(sRes.settings.default_timezone || 'UTC+3');
        if (sRes.settings.effective_sa_email) {
          setSaEmail(sRes.settings.effective_sa_email);
        }
        if (cRes.channels.length > 0) {
          setPubChannelId((prev) => prev || cRes.channels[0].id);
        }
        if (tRes.tournaments.length > 0) {
          setSelectedTournamentId((prev) =>
            prev && tRes.tournaments.some((t) => t.id === prev) ? prev : tRes.tournaments[0].id
          );
          setMode('view');
        } else {
          setSelectedTournamentId(null);
          setDetail(null);
          setMode('create');
          setForm(EMPTY_FORM);
        }
      } catch (e) {
        notify('err', e instanceof Error ? e.message : 'Ошибка загрузки сервера');
      }
    },
    [notify]
  );

  useEffect(() => {
    if (selectedGuildId) {
      void loadGuildData(selectedGuildId);
    }
  }, [selectedGuildId, loadGuildData]);

  const loadTournamentDetail = useCallback(
    async (tid: number) => {
      try {
        const d = await api.getTournament(tid);
        setDetail(d);
        const t = d.tournament;
        setForm({
          name: t.name,
          description: t.description,
          rules: t.rules,
          prize_pool: t.prize_pool,
          tournament_type: t.tournament_type,
          team_size: t.team_size,
          substitutes_count: t.substitutes_count ?? 0,
          match_format: t.match_format,
          bracket_type: t.bracket_type,
          winners_count: t.winners_count,
          top_image_url: t.top_image_url || '',
          bottom_image_url: t.bottom_image_url || '',
          thumbnail_url: t.thumbnail_url || '',
          embed_color: t.embed_color || '#2F3136',
          google_spreadsheet_url: t.google_spreadsheet_id
            ? `https://docs.google.com/spreadsheets/d/${t.google_spreadsheet_id}/edit`
            : '',
        });
        if (t.published_channel_id) {
          setPubChannelId(t.published_channel_id);
        }
      } catch (e) {
        notify('err', e instanceof Error ? e.message : 'Ошибка загрузки турнира');
      }
    },
    [notify]
  );

  useEffect(() => {
    if (mode === 'view' && selectedTournamentId !== null) {
      void loadTournamentDetail(selectedTournamentId);
    }
  }, [mode, selectedTournamentId, loadTournamentDetail]);

  const handleSaveForm = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedGuildId) return;
    setSaving(true);
    try {
      const payload = {
        ...form,
        team_size: form.tournament_type === 'group' ? Number(form.team_size) : 1,
        substitutes_count:
          form.tournament_type === 'group' ? Number(form.substitutes_count) || 0 : 0,
        winners_count: Number(form.winners_count),
        top_image_url: form.top_image_url.trim() || null,
        bottom_image_url: form.bottom_image_url.trim() || null,
        thumbnail_url: form.thumbnail_url.trim() || null,
        google_spreadsheet_url: form.google_spreadsheet_url.trim() || null,
      };
      if (mode === 'create') {
        const res = await api.createTournament(selectedGuildId, payload);
        notify('ok', `Турнир «${res.tournament.name}» создан.`);
        await loadGuildData(selectedGuildId);
        setSelectedTournamentId(res.tournament.id);
        setMode('view');
        setActiveTab('overview');
      } else if (selectedTournamentId !== null) {
        await api.updateTournament(selectedTournamentId, payload);
        notify('ok', 'Изменения сохранены и обновлены в Discord.');
        await loadTournamentDetail(selectedTournamentId);
        await loadGuildData(selectedGuildId);
      }
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка сохранения');
    } finally {
      setSaving(false);
    }
  };

  const handlePublish = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedTournamentId) return;
    if (!pubRegEnd || !pubStartAt || !pubChannelId) {
      notify('err', 'Выберите дату окончания регистрации, дату начала и канал Discord.');
      return;
    }
    setSaving(true);
    try {
      await api.publishTournament(selectedTournamentId, {
        registration_end: toDatetimeLocalFormat(pubRegEnd),
        start_at: toDatetimeLocalFormat(pubStartAt),
        timezone: pubTimezone,
        channel_id: pubChannelId,
      });
      notify('ok', 'Набор открыт и опубликован в выбранный Discord-канал.');
      await loadTournamentDetail(selectedTournamentId);
      await loadGuildData(selectedGuildId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка публикации');
    } finally {
      setSaving(false);
    }
  };

  const handleStatusAction = async (action: string) => {
    if (!selectedTournamentId) return;
    setSaving(true);
    try {
      await api.changeStatus(selectedTournamentId, action);
      notify('ok', 'Статус турнира обновлён.');
      await loadTournamentDetail(selectedTournamentId);
      await loadGuildData(selectedGuildId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка смены статуса');
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async () => {
    if (!selectedTournamentId) return;
    if (!window.confirm('Удалить этот турнир безвозвратно?')) return;
    setSaving(true);
    try {
      await api.deleteTournament(selectedTournamentId);
      notify('ok', 'Турнир удалён.');
      setSelectedTournamentId(null);
      setDetail(null);
      await loadGuildData(selectedGuildId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка удаления');
    } finally {
      setSaving(false);
    }
  };

  const handleReviewReg = async (regId: number, status: string) => {
    if (!selectedTournamentId) return;
    try {
      await api.reviewRegistration(selectedTournamentId, regId, status);
      await loadTournamentDetail(selectedTournamentId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка обработки заявки');
    }
  };

  const handleReviewMember = async (teamId: number, memberId: number, status: string) => {
    if (!selectedTournamentId) return;
    try {
      await api.reviewTeamMember(selectedTournamentId, teamId, memberId, status);
      await loadTournamentDetail(selectedTournamentId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка модерации игрока');
    }
  };

  const handleRejectField = async (regId: number) => {
    if (!selectedTournamentId) return;
    try {
      const res = await api.rejectRegistrationField(
        selectedTournamentId,
        regId,
        rejectFieldKey,
        rejectReason
      );
      setRejectRegId(null);
      setRejectReason('');
      notify(
        'ok',
        res.dm_sent
          ? `Пункт «${res.field_label}» отклонён. Капитану отправлено ЛС с кнопкой «Исправить».`
          : `Пункт «${res.field_label}» отклонён (не удалось доставить ЛС — возможно, ЛС закрыты).`
      );
      await loadTournamentDetail(selectedTournamentId);
    } catch (e) {
      notify('err', e instanceof Error ? e.message : 'Ошибка отклонения пункта');
    }
  };

  const handleCopy = (text: string, label: string) => {
    void navigator.clipboard.writeText(text);
    notify('ok', `${label} скопировано.`);
  };

  const handleLogout = async () => {
    await api.logout();
    navigate('/');
  };

  if (loading) {
    return (
      <div className="min-h-screen bg-[#09090B] flex items-center justify-center text-xs font-mono text-[#71717A]">
        Загрузка панели управления...
      </div>
    );
  }

  const activeGuild = guilds.find((g) => g.id === selectedGuildId);
  const publicBracketUrl = detail
    ? `${window.location.origin}/see?id=${detail.tournament.id}`
    : '';

  return (
    <div className="min-h-screen bg-[#09090B] text-[#F4F4F5] flex flex-col lg:flex-row">

      <aside className="w-full lg:w-[264px] border-b lg:border-b-0 lg:border-r border-white/[0.06] bg-[#0D0E12] flex flex-col shrink-0">

        <div className="h-14 px-4 border-b border-white/[0.06] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-md bg-white/[0.06] border border-white/[0.1] flex items-center justify-center text-[#F4F4F5]">
              <IconBracket className="w-3.5 h-3.5" />
            </div>
            <span className="text-[13px] font-semibold tracking-[-0.01em] text-[#FAFAFA]">
              TournamentBot
            </span>
          </div>
          <button
            type="button"
            onClick={handleLogout}
            title="Выйти"
            className="p-1.5 rounded-md hover:bg-white/[0.06] text-[#71717A] hover:text-[#F4F4F5] transition-colors cursor-pointer"
          >
            <IconLogout className="w-3.5 h-3.5" />
          </button>
        </div>

        <div className="p-3 border-b border-white/[0.06] space-y-2">
          <div className="text-[10px] font-mono uppercase tracking-[0.12em] text-[#52525B] px-1">
            Сервер Discord
          </div>
          {guilds.length === 0 ? (
            <div className="text-xs text-[#71717A] px-2 py-2 leading-relaxed">
              Нет доступных серверов с установленным ботом.
            </div>
          ) : (
            <div className="relative">
              <button
                type="button"
                onClick={() => setGuildMenuOpen((o) => !o)}
                className="w-full flex items-center gap-2.5 px-2.5 py-2 rounded-lg bg-[#14161B] hover:bg-[#1A1D24] border border-white/[0.09] text-left transition-colors cursor-pointer"
              >
                {activeGuild?.icon_url ? (
                  <img
                    src={activeGuild.icon_url}
                    alt={activeGuild.name}
                    className="w-6 h-6 rounded-full object-cover shrink-0 ring-1 ring-white/15"
                  />
                ) : (
                  <div className="w-6 h-6 rounded-full bg-white/[0.08] flex items-center justify-center text-[11px] font-semibold text-[#FAFAFA] shrink-0">
                    {(activeGuild?.name || 'S').slice(0, 1).toUpperCase()}
                  </div>
                )}
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-semibold text-[#FAFAFA] truncate">
                    {activeGuild?.name || 'Выберите сервер'}
                  </div>
                  <div className="text-[10px] font-mono text-[#71717A]">
                    Турниров: {activeGuild?.tournament_count ?? 0}
                  </div>
                </div>
                <svg
                  className={`w-3.5 h-3.5 text-[#71717A] shrink-0 transition-transform ${
                    guildMenuOpen ? 'rotate-180' : ''
                  }`}
                  viewBox="0 0 16 16"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth="1.6"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                >
                  <path d="M4 6l4 4 4-4" />
                </svg>
              </button>

              {guildMenuOpen && (
                <>
                  <div
                    className="fixed inset-0 z-30"
                    onClick={() => setGuildMenuOpen(false)}
                  />
                  <div className="absolute left-0 right-0 mt-1.5 z-40 rounded-lg bg-[#14161C] border border-white/[0.12] shadow-2xl p-1 max-h-60 overflow-y-auto space-y-0.5">
                    {guilds.map((g) => {
                      const active = selectedGuildId === g.id;
                      return (
                        <button
                          key={g.id}
                          type="button"
                          onClick={() => {
                            setSelectedGuildId(g.id);
                            setGuildMenuOpen(false);
                          }}
                          className={`w-full flex items-center gap-2.5 px-2.5 py-2 rounded-md text-left transition-colors cursor-pointer ${
                            active
                              ? 'bg-white/[0.09] text-[#FAFAFA]'
                              : 'hover:bg-white/[0.04] text-[#A1A1AA]'
                          }`}
                        >
                          {g.icon_url ? (
                            <img
                              src={g.icon_url}
                              alt={g.name}
                              className="w-5 h-5 rounded-full object-cover shrink-0 ring-1 ring-white/10"
                            />
                          ) : (
                            <div className="w-5 h-5 rounded-full bg-white/[0.08] flex items-center justify-center text-[10px] font-semibold shrink-0">
                              {g.name.slice(0, 1).toUpperCase()}
                            </div>
                          )}
                          <span className="text-xs font-medium truncate flex-1">{g.name}</span>
                          <span className="text-[10px] font-mono text-[#52525B] tabular-nums">
                            {g.tournament_count}
                          </span>
                          {active && <IconCheck className="w-3.5 h-3.5 text-[#FAFAFA] shrink-0" />}
                        </button>
                      );
                    })}
                  </div>
                </>
              )}
            </div>
          )}

          {guilds.length > 0 && (
            <button
              type="button"
              onClick={() => setMode('guild_settings')}
              className={`w-full px-2.5 py-1.5 rounded-md text-xs font-medium text-left border transition-colors cursor-pointer ${
                mode === 'guild_settings'
                  ? 'bg-white/[0.08] border-white/[0.15] text-[#FAFAFA]'
                  : 'bg-transparent border-white/[0.06] text-[#A1A1AA] hover:text-[#F4F4F5] hover:bg-white/[0.03]'
              }`}
            >
              Настройки сервера и Sheets
            </button>
          )}
        </div>

        <div className="p-3 flex-1 overflow-y-auto space-y-2">
          <div className="flex items-center justify-between px-2">
            <span className="text-[10px] font-mono uppercase tracking-[0.12em] text-[#52525B]">
              Турниры
            </span>
            <button
              type="button"
              disabled={!selectedGuildId}
              onClick={() => {
                setMode('create');
                setSelectedTournamentId(null);
                setDetail(null);
                setForm(EMPTY_FORM);
                setActiveTab('overview');
              }}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#F4F4F5] hover:bg-[#E4E4E7] disabled:opacity-40 text-[11px] font-semibold text-[#09090B] transition-colors cursor-pointer"
            >
              <IconPlus className="w-3 h-3" />
              Новый
            </button>
          </div>

          <div className="space-y-0.5">
            {tournaments.map((t) => {
              const active = mode === 'view' && selectedTournamentId === t.id;
              return (
                <button
                  key={t.id}
                  type="button"
                  onClick={() => {
                    setMode('view');
                    setSelectedTournamentId(t.id);
                  }}
                  className={`w-full px-2.5 py-2 rounded-md text-left transition-colors cursor-pointer ${
                    active
                      ? 'bg-white/[0.07] text-[#FAFAFA]'
                      : 'hover:bg-white/[0.035] text-[#A1A1AA]'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${statusDotColor(t.status)}`} />
                    <span className="text-xs font-medium truncate flex-1">{t.name}</span>
                    <span className="text-[11px] font-mono text-[#52525B] tabular-nums">
                      {t.reg_count}
                    </span>
                  </div>
                  <div className="pl-3.5 mt-0.5 text-[11px] text-[#71717A] truncate">
                    {t.status_label}
                  </div>
                </button>
              );
            })}
          </div>
        </div>

        {user && (
          <div className="p-3 border-t border-white/[0.06] flex items-center gap-2.5">
            <img
              src={user.avatar_url}
              alt={user.username}
              className="w-7 h-7 rounded-full object-cover bg-[#16181D] ring-1 ring-white/10"
            />
            <div className="min-w-0 flex-1">
              <div className="text-xs font-medium text-[#E4E4E7] truncate">
                {user.global_name || user.username}
              </div>
              <div className="text-[11px] text-[#71717A] truncate">@{user.username}</div>
            </div>
          </div>
        )}
      </aside>

      <main className="flex-1 min-w-0 flex flex-col">

        {toast && (
          <div
            className={`fixed bottom-5 right-5 z-50 px-4 py-2.5 rounded-lg border text-xs font-medium shadow-2xl backdrop-blur-md ${
              toast.kind === 'ok'
                ? 'bg-[#0E1E16]/95 border-[#22C55E]/35 text-[#86EFAC]'
                : 'bg-[#221014]/95 border-[#F43F5E]/35 text-[#FDA4AF]'
            }`}
          >
            {toast.text}
          </div>
        )}

        <header className="sticky top-0 z-20 border-b border-white/[0.06] bg-[#09090B]/85 backdrop-blur-md">
          <div className="px-6 h-14 flex items-center justify-between gap-4">
            <div className="flex items-center gap-2.5 min-w-0">
              {activeGuild && (
                <>
                  <span className="hidden sm:inline text-xs text-[#71717A] truncate max-w-[160px]">
                    {activeGuild.name}
                  </span>
                  <span className="hidden sm:inline text-white/15">/</span>
                </>
              )}
              <h1 className="text-sm font-semibold tracking-[-0.01em] text-[#FAFAFA] truncate">
                {mode === 'create'
                  ? 'Новый турнир'
                  : mode === 'guild_settings'
                    ? 'Настройки сервера'
                    : detail?.tournament.name || 'Выберите турнир'}
              </h1>
              {mode === 'view' && detail && (
                <span className="hidden md:inline-flex items-center gap-1.5 px-2 py-0.5 rounded bg-white/[0.05] border border-white/[0.08] text-[11px] font-mono text-[#A1A1AA]">
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${statusDotColor(detail.tournament.status)}`}
                  />
                  {detail.tournament.public_code}
                </span>
              )}
            </div>

            {mode === 'view' && detail && (
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={() => handleCopy(publicBracketUrl, 'Ссылка на сетку')}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.08] text-xs text-[#D4D4D8] transition-colors cursor-pointer"
                >
                  <IconCopy className="w-3.5 h-3.5 text-[#71717A]" />
                  <span className="hidden sm:inline">Ссылка</span>
                </button>
                <a
                  href={`/see?id=${detail.tournament.id}`}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.08] text-xs text-[#D4D4D8] transition-colors"
                >
                  <IconExternal className="w-3.5 h-3.5 text-[#71717A]" />
                  <span className="hidden sm:inline">Live-сетка</span>
                </a>
                <button
                  type="button"
                  onClick={() =>
                    selectedTournamentId && void loadTournamentDetail(selectedTournamentId)
                  }
                  className="p-1.5 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.08] text-[#A1A1AA] hover:text-[#F4F4F5] transition-colors cursor-pointer"
                  title="Обновить"
                >
                  <IconRefresh className="w-3.5 h-3.5" />
                </button>
              </div>
            )}
          </div>

          {mode === 'view' && detail && (
            <div className="px-6 flex items-center gap-1 overflow-x-auto border-t border-white/[0.04]">
              {(
                [
                  ['overview', 'Редактор и публикация'],
                  ['registrations', `Заявки (${detail.registrations.length})`],
                  ['matches', 'Матчи'],
                  ['bracket', 'Сетка'],
                ] as Array<[TabKey, string]>
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setActiveTab(key)}
                  className={`px-3 py-2.5 text-xs font-medium border-b-2 transition-colors whitespace-nowrap cursor-pointer ${
                    activeTab === key
                      ? 'border-[#F4F4F5] text-[#FAFAFA]'
                      : 'border-transparent text-[#71717A] hover:text-[#D4D4D8]'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          )}
        </header>

        <div className="p-6 flex-1 overflow-y-auto">
          {mode === 'guild_settings' && selectedGuildId && (
            <GuildSettingsPanel
              guildId={selectedGuildId}
              channels={channels}
              onSaved={(gs) => {
                setPubTimezone(gs.default_timezone || 'UTC+3');
                if (gs.effective_sa_email) setSaEmail(gs.effective_sa_email);
              }}
              onNotify={notify}
            />
          )}

          {(mode === 'create' || (mode === 'view' && activeTab === 'overview')) &&
            selectedGuildId && (
              <div className="grid grid-cols-1 xl:grid-cols-[1.15fr_0.85fr] gap-6 items-start">

                <div className="space-y-6">
                  <form
                    onSubmit={handleSaveForm}
                    className="surface-card rounded-xl p-5 space-y-5"
                  >
                    <div className="flex items-center justify-between border-b border-white/[0.06] pb-3">
                      <span className="text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A]">
                        {mode === 'create' ? 'Параметры нового турнира' : 'Редактирование турнира'}
                      </span>
                      {detail && (
                        <span className="text-[11px] text-[#71717A]">
                          {detail.tournament.status_label}
                        </span>
                      )}
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
                      <label className="block space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">Название турнира</span>
                        <input
                          required
                          value={form.name}
                          onChange={(e) => setForm({ ...form, name: e.target.value })}
                          placeholder="Winter Championship 2026"
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <label className="block space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">Описание</span>
                        <textarea
                          required
                          rows={3}
                          value={form.description}
                          onChange={(e) => setForm({ ...form, description: e.target.value })}
                          placeholder="Краткое описание формата и условий..."
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <label className="block space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">
                          Призовой фонд{' '}
                          <span className="text-[#52525B] font-normal">(поддерживает \n)</span>
                        </span>
                        <textarea
                          required
                          rows={2}
                          value={form.prize_pool}
                          onChange={(e) => setForm({ ...form, prize_pool: e.target.value })}
                          placeholder={'1 место — 5000₽\n2 место — 2500₽'}
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <label className="block space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">Правила</span>
                        <textarea
                          required
                          rows={3}
                          value={form.rules}
                          onChange={(e) => setForm({ ...form, rules: e.target.value })}
                          placeholder="Основные правила поведения и проведения матчей..."
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <div className="space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">Тип турнира</span>
                        <div className="grid grid-cols-2 gap-1.5 p-1 rounded-lg bg-[#0C0D10] border border-white/[0.07]">
                          {(
                            [
                              ['solo', 'Solo · Индивидуальный'],
                              ['group', 'Group · Командный'],
                            ] as const
                          ).map(([val, lbl]) => (
                            <button
                              key={val}
                              type="button"
                              onClick={() => setForm({ ...form, tournament_type: val })}
                              className={`py-1.5 px-3 rounded-md text-xs font-medium transition-colors cursor-pointer ${
                                form.tournament_type === val
                                  ? 'bg-[#1D2027] text-[#FAFAFA] border border-white/[0.1]'
                                  : 'text-[#71717A] hover:text-[#D4D4D8] border border-transparent'
                              }`}
                            >
                              {lbl}
                            </button>
                          ))}
                        </div>
                      </div>

                      {form.tournament_type === 'group' && (
                        <>
                          <label className="block space-y-1.5">
                            <span className="text-xs font-medium text-[#A1A1AA]">
                              Игроков в основе
                            </span>
                            <input
                              type="number"
                              min={2}
                              max={20}
                              value={form.team_size}
                              onChange={(e) =>
                                setForm({ ...form, team_size: Number(e.target.value) || 2 })
                              }
                              className="input-dark w-full px-3 py-2 rounded-md text-sm tabular-nums"
                            />
                          </label>
                          <label className="block space-y-1.5">
                            <span className="text-xs font-medium text-[#A1A1AA]">
                              Запасных (0–10)
                            </span>
                            <input
                              type="number"
                              min={0}
                              max={10}
                              value={form.substitutes_count}
                              onChange={(e) =>
                                setForm({
                                  ...form,
                                  substitutes_count: Math.max(
                                    0,
                                    Math.min(10, Number(e.target.value) || 0)
                                  ),
                                })
                              }
                              className="input-dark w-full px-3 py-2 rounded-md text-sm tabular-nums"
                            />
                          </label>
                        </>
                      )}

                      <div className="space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">Формат матчей</span>
                        <div className="grid grid-cols-4 gap-1 p-1 rounded-lg bg-[#0C0D10] border border-white/[0.07]">
                          {(['bo1', 'bo2', 'bo3', 'bo5'] as const).map((fmt) => (
                            <button
                              key={fmt}
                              type="button"
                              onClick={() => setForm({ ...form, match_format: fmt })}
                              className={`py-1.5 rounded-md text-xs font-mono font-medium uppercase transition-colors cursor-pointer ${
                                form.match_format === fmt
                                  ? 'bg-[#1D2027] text-[#FAFAFA] border border-white/[0.1]'
                                  : 'text-[#71717A] hover:text-[#D4D4D8] border border-transparent'
                              }`}
                            >
                              {fmt}
                            </button>
                          ))}
                        </div>
                      </div>

                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">Тип сетки</span>
                        <select
                          value={form.bracket_type}
                          onChange={(e) =>
                            setForm({
                              ...form,
                              bracket_type: e.target.value as FormState['bracket_type'],
                            })
                          }
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        >
                          <option value="single_elimination">Single Elimination</option>
                          <option value="double_elimination">Double Elimination</option>
                          <option value="group_playoffs">Group + Playoffs</option>
                        </select>
                      </label>

                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">
                          Призовых мест (1–16)
                        </span>
                        <input
                          type="number"
                          min={1}
                          max={16}
                          value={form.winners_count}
                          onChange={(e) =>
                            setForm({ ...form, winners_count: Number(e.target.value) || 1 })
                          }
                          className="input-dark w-full px-3 py-2 rounded-md text-sm tabular-nums"
                        />
                      </label>

                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">
                          Цвет акцента (HEX)
                        </span>
                        <div className="flex items-center gap-2">
                          <input
                            type="color"
                            value={
                              /^#[0-9a-fA-F]{6}$/.test(form.embed_color)
                                ? form.embed_color
                                : '#2F3136'
                            }
                            onChange={(e) => setForm({ ...form, embed_color: e.target.value })}
                            className="w-9 h-9 rounded-md bg-[#0C0D10] border border-white/[0.09] cursor-pointer p-0.5 shrink-0"
                          />
                          <input
                            value={form.embed_color}
                            onChange={(e) => setForm({ ...form, embed_color: e.target.value })}
                            className="input-dark flex-1 px-3 py-2 rounded-md text-sm font-mono"
                          />
                        </div>
                      </label>

                      <label className="block space-y-1.5 sm:col-span-2">
                        <span className="text-xs font-medium text-[#A1A1AA]">
                          URL изображения сверху
                        </span>
                        <input
                          value={form.top_image_url}
                          onChange={(e) => setForm({ ...form, top_image_url: e.target.value })}
                          placeholder="https://..."
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">URL Thumbnail</span>
                        <input
                          value={form.thumbnail_url}
                          onChange={(e) => setForm({ ...form, thumbnail_url: e.target.value })}
                          placeholder="https://..."
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <label className="block space-y-1.5">
                        <span className="text-xs font-medium text-[#A1A1AA]">
                          URL изображения снизу
                        </span>
                        <input
                          value={form.bottom_image_url}
                          onChange={(e) => setForm({ ...form, bottom_image_url: e.target.value })}
                          placeholder="https://..."
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </label>

                      <div className="sm:col-span-2 rounded-lg border border-white/[0.07] bg-[#0C0D10] p-3.5 space-y-2.5">
                        <div className="flex items-center gap-2 text-xs font-medium text-[#E4E4E7]">
                          <IconSheet className="w-3.5 h-3.5 text-[#71717A]" />
                          Google Таблица турнира (необязательно)
                        </div>
                        {saEmail && (
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#71717A]">
                            <span>
                              Редактор:{' '}
                              <code className="text-[#D4D4D8] bg-white/[0.04] px-1.5 py-0.5 rounded">
                                {saEmail}
                              </code>
                            </span>
                            <button
                              type="button"
                              onClick={() => handleCopy(saEmail, 'Почта Service Account')}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white/[0.06] hover:bg-white/[0.1] text-[#E4E4E7] transition-colors cursor-pointer"
                            >
                              <IconCopy className="w-3 h-3" />
                              Копировать
                            </button>
                          </div>
                        )}
                        <input
                          value={form.google_spreadsheet_url}
                          onChange={(e) =>
                            setForm({ ...form, google_spreadsheet_url: e.target.value })
                          }
                          placeholder="https://docs.google.com/spreadsheets/d/.../edit"
                          className="input-dark w-full px-3 py-2 rounded-md text-sm"
                        />
                      </div>
                    </div>

                    <div className="flex items-center justify-end gap-2 pt-3 border-t border-white/[0.06]">
                      <button
                        type="submit"
                        disabled={saving}
                        className="px-4 py-2 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] disabled:opacity-50 text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
                      >
                        {saving
                          ? 'Сохранение...'
                          : mode === 'create'
                            ? 'Создать турнир'
                            : 'Сохранить изменения'}
                      </button>
                    </div>
                  </form>

                  {mode === 'view' && detail && (
                    <form
                      onSubmit={handlePublish}
                      className="surface-card rounded-xl p-5 space-y-4"
                    >
                      <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A] border-b border-white/[0.06] pb-3">
                        <IconCalendar className="w-3.5 h-3.5" />
                        Публикация и управление статусом
                      </div>

                      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
                        <label className="block space-y-1.5">
                          <span className="text-xs font-medium text-[#A1A1AA]">
                            Окончание приёма заявок
                          </span>
                          <input
                            type="datetime-local"
                            value={pubRegEnd}
                            onChange={(e) => setPubRegEnd(e.target.value)}
                            className="input-dark w-full px-3 py-2 rounded-md text-sm"
                          />
                        </label>

                        <label className="block space-y-1.5">
                          <span className="text-xs font-medium text-[#A1A1AA]">
                            Дата начала турнира
                          </span>
                          <input
                            type="datetime-local"
                            value={pubStartAt}
                            onChange={(e) => setPubStartAt(e.target.value)}
                            className="input-dark w-full px-3 py-2 rounded-md text-sm"
                          />
                        </label>

                        <label className="block space-y-1.5">
                          <span className="text-xs font-medium text-[#A1A1AA]">Часовой пояс</span>
                          <select
                            value={pubTimezone}
                            onChange={(e) => setPubTimezone(e.target.value)}
                            className="input-dark w-full px-3 py-2 rounded-md text-sm"
                          >
                            {TIMEZONES.map((tz) => (
                              <option key={tz} value={tz}>
                                {tz}
                              </option>
                            ))}
                          </select>
                        </label>

                        <label className="block space-y-1.5">
                          <span className="text-xs font-medium text-[#A1A1AA] inline-flex items-center gap-1">
                            <IconHash className="w-3.5 h-3.5 text-[#71717A]" />
                            Канал для публикации
                          </span>
                          <select
                            value={pubChannelId}
                            onChange={(e) => setPubChannelId(e.target.value)}
                            className="input-dark w-full px-3 py-2 rounded-md text-sm"
                          >
                            {channels.map((ch) => (
                              <option key={ch.id} value={ch.id}>
                                #{ch.name}
                              </option>
                            ))}
                          </select>
                        </label>
                      </div>

                      <div className="flex flex-wrap items-center justify-between gap-2 pt-3 border-t border-white/[0.06]">
                        <button
                          type="submit"
                          disabled={saving}
                          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-[#5865F2] hover:bg-[#4752C4] text-xs font-medium text-white transition-colors cursor-pointer"
                        >
                          <IconSend className="w-3.5 h-3.5" />
                          Опубликовать в Discord
                        </button>

                        <div className="flex flex-wrap items-center gap-2">
                          {detail.tournament.status === 'registration_open' && (
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() => void handleStatusAction('close_registration')}
                              className="px-3 py-2 rounded-md bg-[#16181D] hover:bg-[#1E2128] border border-white/[0.08] text-xs text-[#D4D4D8] transition-colors cursor-pointer"
                            >
                              Закрыть приём
                            </button>
                          )}
                          {['registration_open', 'registration_closed', 'ready'].includes(
                            detail.tournament.status
                          ) && (
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() => void handleStatusAction('start')}
                              className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
                            >
                              <IconPlay className="w-3.5 h-3.5" />
                              Начать турнир
                            </button>
                          )}
                          {detail.tournament.status === 'in_progress' && (
                            <button
                              type="button"
                              disabled={saving}
                              onClick={() => void handleStatusAction('complete')}
                              className="px-3 py-2 rounded-md bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 text-xs font-medium text-[#4ADE80] transition-colors cursor-pointer"
                            >
                              Завершить
                            </button>
                          )}
                          <button
                            type="button"
                            disabled={saving}
                            onClick={() => void handleDelete()}
                            className="inline-flex items-center gap-1 px-3 py-2 rounded-md bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border border-[#F43F5E]/25 text-xs text-[#FDA4AF] transition-colors cursor-pointer"
                          >
                            <IconTrash className="w-3.5 h-3.5" />
                            Удалить
                          </button>
                        </div>
                      </div>
                    </form>
                  )}
                </div>

                <div className="xl:sticky xl:top-28 space-y-2.5">
                  <div className="text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A]">
                    Предпросмотр в Discord · 1 в 1
                  </div>
                  <DiscordPreview
                    name={form.name}
                    description={form.description}
                    prizePool={form.prize_pool}
                    tournamentType={form.tournament_type}
                    teamSize={form.team_size}
                    matchFormat={form.match_format}
                    bracketType={form.bracket_type}
                    winnersCount={form.winners_count}
                    topImageUrl={form.top_image_url}
                    bottomImageUrl={form.bottom_image_url}
                    thumbnailUrl={form.thumbnail_url}
                    embedColor={form.embed_color}
                    status={detail?.tournament.status}
                    statusLabel={detail?.tournament.status_label || 'Черновик'}
                    regCount={detail?.tournament.reg_count ?? 0}
                    registrationEndLabel={formatPreviewTime(
                      pubRegEnd || detail?.tournament.registration_end_at || '',
                      pubTimezone
                    )}
                    startAtLabel={formatPreviewTime(
                      pubStartAt || detail?.tournament.start_at || '',
                      pubTimezone
                    )}
                    winners={detail?.bracket.winners}
                  />
                </div>
              </div>
            )}

          {mode === 'view' && detail && activeTab === 'registrations' && (
            <div className="space-y-4">
              <div className="flex items-center gap-2 text-[11px] font-mono uppercase tracking-[0.1em] text-[#71717A]">
                <IconUsers className="w-3.5 h-3.5" />
                {detail.tournament.tournament_type === 'group'
                  ? `Заявки команд (${detail.registrations.length})`
                  : `Заявки участников (${detail.registrations.length})`}
              </div>

              {detail.registrations.length === 0 ? (
                <div className="surface-card rounded-xl p-10 text-center text-sm text-[#71717A]">
                  Заявок пока нет.
                </div>
              ) : detail.tournament.tournament_type === 'group' ? (
                <div className="space-y-4">
                  {detail.registrations.map((r) => {
                    const isRejectOpen = rejectRegId === r.id;
                    return (
                      <div key={r.id} className="surface-card rounded-xl overflow-hidden">

                        <div className="px-4 py-3.5 border-b border-white/[0.06] flex flex-wrap items-center justify-between gap-3 bg-[#14161B]">
                          <div className="flex items-center gap-3 min-w-0">
                            <img
                              src={r.team_avatar_url || r.avatar_url}
                              alt={r.team_name || r.username}
                              className="w-10 h-10 rounded-full object-cover bg-[#1D2027] ring-1 ring-white/10 shrink-0"
                            />
                            <div className="min-w-0">
                              <div className="flex items-center gap-2 flex-wrap">
                                <span className="text-sm font-semibold text-[#FAFAFA] truncate">
                                  {r.team_name || 'Команда без названия'}
                                </span>
                                <span className="text-[11px] px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.09] text-[#D4D4D8]">
                                  {r.status_label}
                                </span>
                                <span className="text-[11px] font-mono text-[#71717A] tabular-nums">
                                  {r.team_members.length} /{' '}
                                  {detail.tournament.team_size +
                                    (detail.tournament.substitutes_count || 0)}
                                </span>
                              </div>
                              <div className="text-xs text-[#71717A] truncate">
                                Капитан: @{r.username} · {r.game_nick}
                              </div>
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => void handleReviewReg(r.id, 'accepted')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 text-xs font-medium text-[#4ADE80] transition-colors cursor-pointer"
                            >
                              <IconCheck className="w-3.5 h-3.5" />
                              Принять команду
                            </button>
                            <button
                              type="button"
                              onClick={() => void handleReviewReg(r.id, 'rejected')}
                              className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border border-[#F43F5E]/25 text-xs text-[#FDA4AF] transition-colors cursor-pointer"
                            >
                              <IconClose className="w-3.5 h-3.5" />
                              Отклонить
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                if (isRejectOpen) {
                                  setRejectRegId(null);
                                } else {
                                  setRejectRegId(r.id);
                                  setRejectFieldKey('team_name');
                                  setRejectReason('');
                                }
                              }}
                              className="px-2.5 py-1.5 rounded-md bg-[#F59E0B]/10 hover:bg-[#F59E0B]/20 border border-[#F59E0B]/25 text-xs text-[#FCD34D] transition-colors cursor-pointer"
                            >
                              Отклонить пункт
                            </button>
                          </div>
                        </div>

                        {r.pending_fix_field && (
                          <div className="px-4 py-2 bg-[#F59E0B]/[0.08] border-b border-[#F59E0B]/20 text-xs text-[#FCD34D]">
                            Ожидает исправления пункта{' '}
                            <strong>«{r.pending_fix_field_label || r.pending_fix_field}»</strong>
                            {r.pending_fix_reason ? ` — ${r.pending_fix_reason}` : ''}
                          </div>
                        )}

                        {isRejectOpen && (
                          <div className="px-4 py-3 bg-[#0C0D10] border-b border-white/[0.06] flex flex-wrap items-end gap-2.5">
                            <label className="block space-y-1 min-w-[180px]">
                              <span className="text-[11px] text-[#A1A1AA]">Отклоняемый пункт</span>
                              <select
                                value={rejectFieldKey}
                                onChange={(e) => setRejectFieldKey(e.target.value)}
                                className="input-dark w-full px-2.5 py-1.5 rounded-md text-xs"
                              >
                                {REJECTABLE_FIELD_OPTIONS.map((opt) => (
                                  <option key={opt.key} value={opt.key}>
                                    {opt.label}
                                  </option>
                                ))}
                              </select>
                            </label>
                            <label className="block space-y-1 flex-1 min-w-[200px]">
                              <span className="text-[11px] text-[#A1A1AA]">
                                Комментарий капитану (необязательно)
                              </span>
                              <input
                                value={rejectReason}
                                onChange={(e) => setRejectReason(e.target.value)}
                                placeholder="Например: недопустимое название команды"
                                className="input-dark w-full px-2.5 py-1.5 rounded-md text-xs"
                              />
                            </label>
                            <button
                              type="button"
                              onClick={() => void handleRejectField(r.id)}
                              className="px-3 py-1.5 rounded-md bg-[#F59E0B] hover:bg-[#D97706] text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
                            >
                              Отправить в ЛС
                            </button>
                            <button
                              type="button"
                              onClick={() => setRejectRegId(null)}
                              className="px-2.5 py-1.5 rounded-md bg-white/[0.06] text-xs text-[#A1A1AA] cursor-pointer"
                            >
                              Отмена
                            </button>
                          </div>
                        )}

                        <div className="overflow-x-auto">
                          <table className="w-full text-sm">
                            <thead>
                              <tr className="text-left text-[10px] font-mono uppercase tracking-[0.1em] text-[#52525B] border-b border-white/[0.05]">
                                <th className="py-2.5 px-4">Игрок / Discord</th>
                                <th className="py-2.5 px-3">Роль / Тег</th>
                                <th className="py-2.5 px-3">Ранг</th>
                                <th className="py-2.5 px-3">Возраст</th>
                                <th className="py-2.5 px-3">Статус</th>
                                <th className="py-2.5 px-4 text-right">Модерация</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-white/[0.04]">
                              {r.team_members.map((m) => (
                                <tr
                                  key={m.id ?? m.user_id}
                                  className="hover:bg-white/[0.015] transition-colors"
                                >
                                  <td className="py-2.5 px-4">
                                    <div className="flex items-center gap-2.5">
                                      <img
                                        src={m.avatar_url}
                                        alt={m.username}
                                        className="w-7 h-7 rounded-full object-cover bg-[#1D2027] ring-1 ring-white/10"
                                      />
                                      <div>
                                        <div className="font-medium text-[#F4F4F5] text-xs">
                                          {m.game_nick}
                                        </div>
                                        <div className="text-[11px] text-[#71717A]">
                                          @{m.username}
                                          {m.full_name ? ` · ${m.full_name}` : ''}
                                        </div>
                                      </div>
                                    </div>
                                  </td>
                                  <td className="py-2.5 px-3">
                                    <div className="flex flex-wrap items-center gap-1.5">
                                      <span className="text-[11px] px-2 py-0.5 rounded bg-white/[0.05] text-[#D4D4D8]">
                                        {m.is_captain
                                          ? 'Капитан'
                                          : m.is_substitute
                                            ? 'Запас'
                                            : 'Участник'}
                                      </span>
                                      {m.role_tag && (
                                        <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-[#3B82F6]/15 border border-[#3B82F6]/30 text-[#93C5FD]">
                                          {m.role_tag}
                                        </span>
                                      )}
                                    </div>
                                  </td>
                                  <td className="py-2.5 px-3 text-xs text-[#D4D4D8]">
                                    {m.rank_mmr}
                                  </td>
                                  <td className="py-2.5 px-3 text-xs font-mono tabular-nums text-[#A1A1AA]">
                                    {m.age ?? '—'}
                                  </td>
                                  <td className="py-2.5 px-3">
                                    <span
                                      className={`text-[11px] px-2 py-0.5 rounded-full border ${
                                        m.member_status === 'accepted'
                                          ? 'bg-[#22C55E]/10 border-[#22C55E]/30 text-[#4ADE80]'
                                          : m.member_status === 'rejected'
                                            ? 'bg-[#F43F5E]/10 border-[#F43F5E]/30 text-[#FDA4AF]'
                                            : 'bg-white/[0.04] border-white/[0.08] text-[#A1A1AA]'
                                      }`}
                                    >
                                      {m.member_status_label || 'На рассмотрении'}
                                    </span>
                                  </td>
                                  <td className="py-2.5 px-4 text-right">
                                    {r.team_id && m.id && (
                                      <div className="inline-flex items-center gap-1.5">
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleReviewMember(r.team_id!, m.id!, 'accepted')
                                          }
                                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 text-[11px] text-[#4ADE80] cursor-pointer"
                                        >
                                          <IconCheck className="w-3 h-3" />
                                          Одобрить
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() =>
                                            void handleReviewMember(r.team_id!, m.id!, 'rejected')
                                          }
                                          className="inline-flex items-center gap-1 px-2 py-1 rounded bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border border-[#F43F5E]/25 text-[11px] text-[#FDA4AF] cursor-pointer"
                                        >
                                          <IconClose className="w-3 h-3" />
                                          Отклонить
                                        </button>
                                      </div>
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <div className="surface-card rounded-xl overflow-hidden">
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead>
                        <tr className="text-left text-[10px] font-mono uppercase tracking-[0.1em] text-[#52525B] border-b border-white/[0.06]">
                          <th className="py-2.5 px-4">Игрок / Discord</th>
                          <th className="py-2.5 px-3">Ранг / MMR</th>
                          <th className="py-2.5 px-3">Возраст</th>
                          <th className="py-2.5 px-3">Статус</th>
                          <th className="py-2.5 px-4 text-right">Действия</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-white/[0.05]">
                        {detail.registrations.map((r) => {
                          const isRejectOpen = rejectRegId === r.id;
                          return (
                            <tr key={r.id} className="hover:bg-white/[0.015] transition-colors">
                              <td className="py-3 px-4">
                                <div className="flex items-center gap-2.5">
                                  <img
                                    src={r.avatar_url}
                                    alt={r.username}
                                    className="w-8 h-8 rounded-full object-cover bg-[#1D2027] ring-1 ring-white/10"
                                  />
                                  <div>
                                    <div className="font-medium text-[#FAFAFA]">{r.game_nick}</div>
                                    <div className="text-xs text-[#71717A]">
                                      @{r.username} · {r.full_name}
                                    </div>
                                    {r.pending_fix_field && (
                                      <div className="text-[11px] text-[#FCD34D] mt-0.5">
                                        Исправление:{' '}
                                        {r.pending_fix_field_label || r.pending_fix_field}
                                      </div>
                                    )}
                                  </div>
                                </div>
                              </td>
                              <td className="py-3 px-3 text-xs text-[#D4D4D8]">{r.rank_mmr}</td>
                              <td className="py-3 px-3 text-xs font-mono tabular-nums text-[#A1A1AA]">
                                {r.age}
                              </td>
                              <td className="py-3 px-3">
                                <span className="text-xs px-2.5 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#D4D4D8]">
                                  {r.status_label}
                                </span>
                              </td>
                              <td className="py-3 px-4 text-right">
                                <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
                                  <button
                                    type="button"
                                    onClick={() => void handleReviewReg(r.id, 'accepted')}
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#22C55E]/15 hover:bg-[#22C55E]/25 border border-[#22C55E]/30 text-xs text-[#4ADE80] cursor-pointer"
                                  >
                                    <IconCheck className="w-3.5 h-3.5" />
                                    Принять
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => void handleReviewReg(r.id, 'rejected')}
                                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#F43F5E]/10 hover:bg-[#F43F5E]/20 border border-[#F43F5E]/25 text-xs text-[#FDA4AF] cursor-pointer"
                                  >
                                    <IconClose className="w-3.5 h-3.5" />
                                    Отклонить
                                  </button>
                                  <button
                                    type="button"
                                    onClick={() => {
                                      if (isRejectOpen) {
                                        setRejectRegId(null);
                                      } else {
                                        setRejectRegId(r.id);
                                        setRejectFieldKey('game_nick');
                                        setRejectReason('');
                                      }
                                    }}
                                    className="px-2 py-1 rounded-md bg-[#F59E0B]/10 hover:bg-[#F59E0B]/20 border border-[#F59E0B]/25 text-xs text-[#FCD34D] cursor-pointer"
                                  >
                                    Пункт
                                  </button>
                                </div>
                                {isRejectOpen && (
                                  <div className="mt-2 p-2.5 rounded-md bg-[#0C0D10] border border-white/[0.07] flex flex-wrap items-center justify-end gap-2 text-left">
                                    <select
                                      value={rejectFieldKey}
                                      onChange={(e) => setRejectFieldKey(e.target.value)}
                                      className="input-dark px-2 py-1 rounded text-xs"
                                    >
                                      {REJECTABLE_FIELD_OPTIONS.filter((o) => !o.teamOnly).map(
                                        (opt) => (
                                          <option key={opt.key} value={opt.key}>
                                            {opt.label}
                                          </option>
                                        )
                                      )}
                                    </select>
                                    <input
                                      value={rejectReason}
                                      onChange={(e) => setRejectReason(e.target.value)}
                                      placeholder="Комментарий"
                                      className="input-dark px-2 py-1 rounded text-xs w-40"
                                    />
                                    <button
                                      type="button"
                                      onClick={() => void handleRejectField(r.id)}
                                      className="px-2.5 py-1 rounded bg-[#F59E0B] text-xs font-semibold text-[#09090B] cursor-pointer"
                                    >
                                      В ЛС
                                    </button>
                                  </div>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}
            </div>
          )}

          {mode === 'view' && detail && activeTab === 'matches' && (
            <MatchManager
              bracket={detail.bracket}
              matchFormat={detail.tournament.match_format}
              onChanged={async () => {
                if (selectedTournamentId) {
                  await loadTournamentDetail(selectedTournamentId);
                }
              }}
              onError={(msg) => notify('err', msg)}
              onSuccess={(msg) => notify('ok', msg)}
            />
          )}

          {mode === 'view' && detail && activeTab === 'bracket' && (
            <div className="surface-card rounded-xl p-5 bg-dot-grid">
              <VisualBracket bracket={detail.bracket} />
            </div>
          )}
        </div>
      </main>
    </div>
  );
}
