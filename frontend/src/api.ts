import type {
  ChannelItem,
  GuildItem,
  GuildSettingsData,
  PublicBracketResponse,
  TournamentDetailResponse,
  TournamentSummary,
  UserProfile,
} from './types';

const API_BASE = '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`${API_BASE}${path}`, {
    credentials: 'include',
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
    ...init,
  });

  if (!resp.ok) {
    let detail = `Ошибка сервера (${resp.status})`;
    try {
      const data = await resp.json();
      if (data?.detail) detail = String(data.detail);
    } catch {

    }
    throw new Error(detail);
  }
  return (await resp.json()) as T;
}

export const api = {
  loginUrl: `${API_BASE}/auth/login`,

  me: () => request<UserProfile>('/auth/me'),

  logout: () => request<{ ok: boolean }>('/auth/logout', { method: 'POST' }),

  listGuilds: () =>
    request<{ guilds: GuildItem[]; service_account_email: string | null }>('/guilds'),

  listChannels: (guildId: string) =>
    request<{ channels: ChannelItem[] }>(`/guilds/${guildId}/channels`),

  getGuildSettings: (guildId: string) =>
    request<{ settings: GuildSettingsData }>(`/guilds/${guildId}/settings`),

  updateGuildSettings: (guildId: string, body: Record<string, unknown>) =>
    request<{ settings: GuildSettingsData }>(`/guilds/${guildId}/settings`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  updateGuildAccess: (
    guildId: string,
    body: { access_mode: 'admins' | 'owner_only' | 'custom_users'; allowed_user_ids: string[] }
  ) =>
    request<{ settings: GuildSettingsData }>(`/guilds/${guildId}/access`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  listTournaments: (guildId: string) =>
    request<{ total: number; tournaments: TournamentSummary[] }>(
      `/guilds/${guildId}/tournaments`
    ),

  createTournament: (guildId: string, body: Record<string, unknown>) =>
    request<{ tournament: TournamentSummary }>(`/guilds/${guildId}/tournaments`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  getTournament: (id: number) => request<TournamentDetailResponse>(`/tournaments/${id}`),

  updateTournament: (id: number, body: Record<string, unknown>) =>
    request<{ tournament: TournamentSummary }>(`/tournaments/${id}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),

  publishTournament: (
    id: number,
    body: {
      registration_end: string;
      start_at: string;
      timezone: string;
      channel_id: string;
    }
  ) =>
    request<{ tournament: TournamentSummary }>(`/tournaments/${id}/publish`, {
      method: 'POST',
      body: JSON.stringify(body),
    }),

  changeStatus: (id: number, action: string, seedingMode?: string) =>
    request<{ tournament: TournamentSummary }>(`/tournaments/${id}/status`, {
      method: 'POST',
      body: JSON.stringify({ action, seeding_mode: seedingMode }),
    }),

  deleteTournament: (id: number) =>
    request<{ deleted: string }>(`/tournaments/${id}`, { method: 'DELETE' }),

  reviewRegistration: (tournamentId: number, regId: number, status: string) =>
    request<{ id: number; status: string }>(
      `/tournaments/${tournamentId}/registrations/${regId}/status`,
      {
        method: 'POST',
        body: JSON.stringify({ status }),
      }
    ),

  reviewTeamMember: (
    tournamentId: number,
    teamId: number,
    memberId: number,
    status: string
  ) =>
    request<{ member_id: number; member_status: string }>(
      `/tournaments/${tournamentId}/teams/${teamId}/members/${memberId}/status`,
      {
        method: 'POST',
        body: JSON.stringify({ status }),
      }
    ),

  rejectRegistrationField: (
    tournamentId: number,
    regId: number,
    field_key: string,
    reason?: string
  ) =>
    request<{ id: number; pending_fix_field: string; field_label: string; dm_sent: boolean }>(
      `/tournaments/${tournamentId}/registrations/${regId}/reject-field`,
      {
        method: 'POST',
        body: JSON.stringify({ field_key, reason: reason?.trim() || null }),
      }
    ),

  startMatch: (matchId: number) =>
    request<{ match_id: number; status: string }>(`/matches/${matchId}/start`, {
      method: 'POST',
    }),

  updateMatchScore: (
    matchId: number,
    score_p1: number,
    score_p2: number,
    confirm: boolean
  ) =>
    request<{ match_id: number; status: string }>(`/matches/${matchId}/score`, {
      method: 'POST',
      body: JSON.stringify({ score_p1, score_p2, confirm }),
    }),

  pauseMatch: (matchId: number, paused: boolean) =>
    request<{ match_id: number; is_paused: boolean }>(`/matches/${matchId}/pause`, {
      method: 'POST',
      body: JSON.stringify({ paused }),
    }),

  getPublicBracket: (idOrCode: string) =>
    request<PublicBracketResponse>(`/public/tournaments/${encodeURIComponent(idOrCode)}`),
};
