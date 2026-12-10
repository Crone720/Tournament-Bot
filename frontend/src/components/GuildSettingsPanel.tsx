import { useEffect, useState } from 'react';
import { api } from '../api';
import type { ChannelItem, GuildSettingsData } from '../types';
import { IconCopy, IconSheet } from './Icons';

interface GuildSettingsPanelProps {
  guildId: string;
  channels: ChannelItem[];
  onSaved: (settings: GuildSettingsData) => void;
  onNotify: (kind: 'ok' | 'err', msg: string) => void;
}

const VALID_TIMEZONES = [
  'UTC',
  'UTC+3',
  'Europe/Moscow',
  'UTC+2',
  'Europe/Kyiv',
  'UTC+5',
  'Asia/Almaty',
  'UTC+1',
  'UTC+4',
  'UTC+6',
  'UTC+7',
  'UTC+8',
  'UTC-5',
  'UTC-8',
];

export function GuildSettingsPanel({
  guildId,
  channels,
  onSaved,
  onNotify,
}: GuildSettingsPanelProps) {
  const [settings, setSettings] = useState<GuildSettingsData | null>(null);
  const [saJsonText, setSaJsonText] = useState('');
  const [saFileName, setSaFileName] = useState('');
  const [accessIdsText, setAccessIdsText] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    setSaJsonText('');
    setSaFileName('');
    api
      .getGuildSettings(guildId)
      .then((res) => {
        setSettings(res.settings);
        setAccessIdsText((res.settings.allowed_user_ids || []).join(', '));
      })
      .catch((e) => onNotify('err', e instanceof Error ? e.message : 'Ошибка загрузки настроек'));
  }, [guildId, onNotify]);

  if (!settings) {
    return (
      <div className="rounded-lg border border-[#1E232D] bg-[#12151A] p-8 text-center text-sm text-[#8B92A0]">
        Загрузка настроек сервера...
      </div>
    );
  }

  const handleFileChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 64 * 1024) {
      onNotify('err', 'Файл ключа слишком большой (максимум 64 КБ).');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      setSaJsonText(String(reader.result || ''));
      setSaFileName(file.name);
    };
    reader.readAsText(file, 'utf-8');
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const res = await api.updateGuildSettings(guildId, {
        tournaments_per_page: Number(settings.tournaments_per_page),
        default_timezone: settings.default_timezone,
        log_channel_id: settings.log_channel_id,
        google_spreadsheet_id: settings.google_spreadsheet_id,
        google_service_account_json: saJsonText.trim() || undefined,
        notifications_enabled: settings.notifications_enabled,
        invitations_enabled: settings.invitations_enabled,
        invitation_expire_hours: Number(settings.invitation_expire_hours),
        allow_team_leave: settings.allow_team_leave,
        auto_sync_sheets: settings.auto_sync_sheets,
        time_display_format: settings.time_display_format,
      });
      setSettings(res.settings);
      setSaJsonText('');
      setSaFileName('');
      onSaved(res.settings);
      onNotify('ok', 'Настройки этого сервера сохранены.');
    } catch (err) {
      onNotify('err', err instanceof Error ? err.message : 'Ошибка сохранения настроек');
    } finally {
      setSaving(false);
    }
  };

  const handleResetKey = async () => {
    setSaving(true);
    try {
      const res = await api.updateGuildSettings(guildId, {
        clear_google_service_account: true,
      });
      setSettings(res.settings);
      onSaved(res.settings);
      onNotify('ok', 'Ключ сброшен — используется стандартный ключ бота.');
    } catch (err) {
      onNotify('err', err instanceof Error ? err.message : 'Ошибка сброса ключа');
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAccess = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const ids = accessIdsText
        .split(/[\s,;]+/)
        .map((s) => s.trim())
        .filter((s) => /^\d{17,22}$/.test(s));
      const res = await api.updateGuildAccess(guildId, {
        access_mode: settings.access_mode,
        allowed_user_ids: ids,
      });
      setSettings(res.settings);
      setAccessIdsText((res.settings.allowed_user_ids || []).join(', '));
      onSaved(res.settings);
      onNotify('ok', 'Права доступа к боту обновлены.');
    } catch (err) {
      onNotify('err', err instanceof Error ? err.message : 'Ошибка сохранения прав доступа');
    } finally {
      setSaving(false);
    }
  };

  return (
    <form onSubmit={handleSave} className="max-w-3xl surface-card rounded-xl p-6 space-y-6">
      <div className="border-b border-white/[0.06] pb-4">
        <h2 className="text-base font-semibold tracking-[-0.01em] text-[#FAFAFA]">
          Настройки сервера
        </h2>
        <p className="text-xs text-[#71717A] mt-1">
          Все параметры изолированы и применяются только к выбранному Discord-серверу.
        </p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-[#A1A1AA]">Часовой пояс по умолчанию</span>
          <select
            value={settings.default_timezone}
            onChange={(e) => setSettings({ ...settings, default_timezone: e.target.value })}
            className="input-dark w-full px-3 py-2 rounded-md text-sm"
          >
            {!VALID_TIMEZONES.includes(settings.default_timezone) && (
              <option value={settings.default_timezone}>{settings.default_timezone}</option>
            )}
            {VALID_TIMEZONES.map((tz) => (
              <option key={tz} value={tz}>
                {tz}
              </option>
            ))}
          </select>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-[#A1A1AA]">Канал логирования</span>
          <select
            value={settings.log_channel_id}
            onChange={(e) => setSettings({ ...settings, log_channel_id: e.target.value })}
            className="input-dark w-full px-3 py-2 rounded-md text-sm"
          >
            <option value="">Не выбран</option>
            {channels.map((ch) => (
              <option key={ch.id} value={ch.id}>
                #{ch.name}
              </option>
            ))}
          </select>
          <span className="block text-[11px] text-[#52525B]">
            Канал Discord для служебных уведомлений бота (закрытие набора, старт и аудит).
          </span>
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-[#A1A1AA]">Турниров на странице (1–15)</span>
          <input
            type="number"
            min={1}
            max={15}
            value={settings.tournaments_per_page}
            onChange={(e) =>
              setSettings({ ...settings, tournaments_per_page: Number(e.target.value) || 5 })
            }
            className="input-dark w-full px-3 py-2 rounded-md text-sm tabular-nums"
          />
        </label>

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-[#A1A1AA]">
            Срок действия приглашения (часов, 1–168)
          </span>
          <input
            type="number"
            min={1}
            max={168}
            value={settings.invitation_expire_hours}
            onChange={(e) =>
              setSettings({ ...settings, invitation_expire_hours: Number(e.target.value) || 24 })
            }
            className="input-dark w-full px-3 py-2 rounded-md text-sm tabular-nums"
          />
        </label>
      </div>

      <div className="rounded-lg border border-white/[0.07] bg-[#0C0D10] p-4 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 text-xs font-semibold text-[#FAFAFA]">
            <IconSheet className="w-4 h-4 text-[#71717A]" />
            Google Sheets сервера
          </div>
          <span className="text-[11px] font-mono px-2 py-0.5 rounded-full bg-white/[0.05] border border-white/[0.08] text-[#A1A1AA]">
            {settings.has_custom_google_key ? 'Свой ключ' : 'Ключ бота'}
          </span>
        </div>

        {settings.effective_sa_email && (
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-[#71717A]">
            <span>
              Почта редактора:{' '}
              <code className="text-[#E4E4E7] bg-white/[0.04] px-1.5 py-0.5 rounded">
                {settings.effective_sa_email}
              </code>
            </span>
            <button
              type="button"
              onClick={() => {
                void navigator.clipboard.writeText(settings.effective_sa_email);
                onNotify('ok', 'Почта Service Account скопирована.');
              }}
              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-white/[0.06] hover:bg-white/[0.1] text-[#E4E4E7] transition-colors cursor-pointer"
            >
              <IconCopy className="w-3 h-3" />
              Копировать
            </button>
          </div>
        )}

        <label className="block space-y-1.5">
          <span className="text-xs font-medium text-[#A1A1AA]">
            Ссылка на Google Таблицу по умолчанию (пусто — таблица бота)
          </span>
          <input
            value={settings.google_spreadsheet_id}
            onChange={(e) =>
              setSettings({ ...settings, google_spreadsheet_id: e.target.value })
            }
            placeholder={
              settings.bot_default_spreadsheet_id
                ? `По умолчанию: ${settings.bot_default_spreadsheet_id}`
                : 'https://docs.google.com/spreadsheets/d/.../edit'
            }
            className="input-dark w-full px-3 py-2 rounded-md text-sm"
          />
        </label>

        <div className="space-y-2">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-xs font-medium text-[#A1A1AA]">
              Свой JSON-ключ Google Service Account
            </span>
            <label className="cursor-pointer px-2.5 py-1 rounded-md bg-white/[0.06] hover:bg-white/[0.1] border border-white/[0.09] text-xs text-[#E4E4E7] transition-colors">
              {saFileName ? `Файл: ${saFileName}` : 'Прикрепить .json'}
              <input
                type="file"
                accept=".json,application/json"
                onChange={handleFileChange}
                className="hidden"
              />
            </label>
          </div>
          <textarea
            rows={3}
            value={saJsonText}
            onChange={(e) => setSaJsonText(e.target.value)}
            placeholder='{"type":"service_account","client_email":"...","private_key":"..."}'
            className="input-dark w-full px-3 py-2 rounded-md text-xs font-mono"
          />
          {settings.has_custom_google_key && (
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleResetKey()}
              className="text-xs text-[#FDA4AF] hover:underline cursor-pointer"
            >
              Сбросить свой ключ и вернуться к ключу бота
            </button>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
        {(
          [
            ['notifications_enabled', 'Уведомления в канал логирования'],
            ['invitations_enabled', 'Приглашения в команды'],
            ['allow_team_leave', 'Разрешить выход из команды'],
            ['auto_sync_sheets', 'Автосинхронизация Google Sheets'],
          ] as Array<[keyof GuildSettingsData, string]>
        ).map(([field, label]) => {
          const checked = Boolean(settings[field]);
          return (
            <button
              key={field}
              type="button"
              onClick={() => setSettings({ ...settings, [field]: !checked })}
              className="flex items-center justify-between gap-3 px-3.5 py-2.5 rounded-lg bg-[#0C0D10] border border-white/[0.07] hover:border-white/[0.12] text-left transition-colors cursor-pointer"
            >
              <span className="text-[#D4D4D8]">{label}</span>
              <span
                className={`relative inline-flex h-5 w-9 shrink-0 rounded-full transition-colors ${
                  checked ? 'bg-[#F4F4F5]' : 'bg-white/[0.12]'
                }`}
              >
                <span
                  className={`inline-block h-4 w-4 rounded-full transition-transform mt-0.5 ${
                    checked ? 'translate-x-4.5 bg-[#09090B]' : 'translate-x-0.5 bg-[#A1A1AA]'
                  }`}
                />
              </span>
            </button>
          );
        })}
      </div>

      {settings.is_owner && (
        <div className="rounded-lg border border-white/[0.1] bg-[#0C0D10] p-4 space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="text-xs font-semibold text-[#FAFAFA]">
                Доступ к управлению ботом
              </div>
              <p className="text-[11px] text-[#71717A] mt-0.5">
                Только владелец сервера определяет, кто может использовать админ-меню и Dashboard.
              </p>
            </div>
            <span className="text-[10px] font-mono uppercase tracking-wider px-2 py-0.5 rounded-full bg-white/[0.06] border border-white/[0.12] text-[#E4E4E7]">
              Владелец
            </span>
          </div>

          <label className="block space-y-1.5">
            <span className="text-xs font-medium text-[#A1A1AA]">Режим доступа</span>
            <select
              value={settings.access_mode}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  access_mode: e.target.value as GuildSettingsData['access_mode'],
                })
              }
              className="input-dark w-full px-3 py-2 rounded-md text-sm"
            >
              <option value="admins">Администраторы сервера и владелец (по умолчанию)</option>
              <option value="owner_only">Только владелец сервера</option>
              <option value="custom_users">Владелец и выбранные пользователи (по Discord ID)</option>
            </select>
          </label>

          {settings.access_mode === 'custom_users' && (
            <label className="block space-y-1.5">
              <span className="text-xs font-medium text-[#A1A1AA]">
                Discord ID разрешённых пользователей (владелец включён всегда)
              </span>
              <textarea
                rows={2}
                value={accessIdsText}
                onChange={(e) => setAccessIdsText(e.target.value)}
                placeholder="123456789012345678, 987654321098765432"
                className="input-dark w-full px-3 py-2 rounded-md text-xs font-mono"
              />
            </label>
          )}

          <div className="flex justify-end">
            <button
              type="button"
              disabled={saving}
              onClick={() => void handleSaveAccess()}
              className="px-3.5 py-1.5 rounded-md bg-white/[0.08] hover:bg-white/[0.14] border border-white/[0.12] text-xs font-medium text-[#FAFAFA] transition-colors cursor-pointer"
            >
              Применить права доступа
            </button>
          </div>
        </div>
      )}

      <div className="flex justify-end pt-2 border-t border-white/[0.06]">
        <button
          type="submit"
          disabled={saving}
          className="px-4 py-2 rounded-md bg-[#F4F4F5] hover:bg-[#E4E4E7] disabled:opacity-50 text-xs font-semibold text-[#09090B] transition-colors cursor-pointer"
        >
          {saving ? 'Сохранение...' : 'Сохранить настройки сервера'}
        </button>
      </div>
    </form>
  );
}
