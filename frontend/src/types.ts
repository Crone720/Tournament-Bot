export interface UserProfile {
  user_id: string;
  username: string;
  global_name: string | null;
  avatar_url: string;
}

export interface GuildItem {
  id: string;
  name: string;
  icon_url: string | null;
  tournament_count: number;
  is_owner?: boolean;
}

export interface GuildSettingsData {
  guild_id: string;
  is_owner?: boolean;
  access_mode: 'admins' | 'owner_only' | 'custom_users';
  allowed_user_ids: string[];
  tournaments_per_page: number;
  default_timezone: string;
  log_channel_id: string;
  google_spreadsheet_id: string;
  bot_default_spreadsheet_id: string;
  has_custom_google_key: boolean;
  effective_sa_email: string;
  bot_default_sa_email: string;
  notifications_enabled: boolean;
  invitations_enabled: boolean;
  invitation_expire_hours: number;
  allow_team_leave: boolean;
  auto_sync_sheets: boolean;
  time_display_format: string;
}

export interface ChannelItem {
  id: string;
  name: string;
  position: number;
  type: number;
}

export interface TeamMemberItem {
  id?: number;
  user_id: string;
  username: string;
  global_name?: string | null;
  avatar_url: string;
  full_name?: string;
  game_nick: string;
  age?: number;
  rank_mmr: string;
  profile_url?: string;
  is_captain: boolean;
  is_substitute?: boolean;
  role_tag?: string | null;
  member_status?: string;
  member_status_label?: string;
}

export interface ParticipantItem {
  id: number;
  display_name: string;
  seed: number | null;
  group_label: string | null;
  points: number;
  wins: number;
  losses: number;
  is_disqualified: boolean;
  is_team: boolean;
  team_id?: number | null;
  user_id: string | null;
  username: string;
  global_name: string | null;
  avatar_url: string;
  members: TeamMemberItem[];
}

export interface MatchItem {
  id: number;
  match_number: number;
  round_number: number;
  section: string;
  group_label: string | null;
  position: number;
  participant1: ParticipantItem | null;
  participant2: ParticipantItem | null;
  winner_id: number | null;
  score_p1: number;
  score_p2: number;
  is_bye: boolean;
  is_paused: boolean;
  status: string;
  status_label: string;
  next_winner_match_id: number | null;
  next_loser_match_id: number | null;
}

export interface BracketRoundItem {
  id: number;
  section: string;
  round_number: number;
  name: string;
  group_label: string | null;
  matches: MatchItem[];
}

export interface WinnerPlacement {
  place: number;
  participant: ParticipantItem;
}

export interface BracketPayload {
  has_bracket: boolean;
  bracket_type: string | null;
  winner_participant_id: number | null;
  runner_up_participant_id: number | null;
  winners: WinnerPlacement[];
  participants: ParticipantItem[];
  rounds: BracketRoundItem[];
}

export interface RegistrationItem {
  id: number;
  user_id: string;
  username: string;
  global_name: string | null;
  avatar_url: string;
  full_name: string;
  age: number;
  game_nick: string;
  timezone: string;
  profile_url: string;
  rank_mmr: string;
  status: string;
  status_label: string;
  team_id?: number | null;
  team_name: string | null;
  team_avatar_url?: string | null;
  team_members: TeamMemberItem[];
  pending_fix_field?: string | null;
  pending_fix_field_label?: string | null;
  pending_fix_reason?: string | null;
  created_at: string | null;
}

export interface TournamentSummary {
  id: number;
  public_code: string;
  guild_id: string;
  author_id: string;
  author_name: string;
  name: string;
  description: string;
  rules: string;
  prize_pool: string;
  top_image_url: string | null;
  bottom_image_url: string | null;
  thumbnail_url: string | null;
  embed_color: string;
  tournament_type: 'solo' | 'group';
  tournament_type_label: string;
  team_size: number;
  substitutes_count: number;
  match_format: 'bo1' | 'bo2' | 'bo3' | 'bo5';
  match_format_label: string;
  bracket_type: 'single_elimination' | 'double_elimination' | 'group_playoffs';
  bracket_type_label: string;
  status: string;
  status_label: string;
  winners_count: number;
  max_registrations: number | null;
  seeding_mode: 'random' | 'manual' | 'rating';
  auto_accept_registrations: boolean;
  google_spreadsheet_id: string | null;
  registration_end_at: string | null;
  start_at: string | null;
  completed_at: string | null;
  published_channel_id: string | null;
  published_message_id: string | null;
  reg_count: number;
  created_at: string | null;
}

export interface TournamentDetailResponse {
  tournament: TournamentSummary;
  registrations: RegistrationItem[];
  bracket: BracketPayload;
  service_account_email: string | null;
}

export interface PublicBracketResponse {
  tournament: TournamentSummary;
  bracket: BracketPayload;
  is_live: boolean;
}
