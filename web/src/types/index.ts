// Types for the shapes in docs/API_CONTRACT.md.

export type Role = 'intern' | 'nurse' | 'doctor' | 'admin'
export type HandoffStatus = 'DRAFT' | 'PENDING_REVIEW' | 'ACCEPTED' | 'COMPLETED' | 'ESCALATED'
export type Priority = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL'
export type ItemType =
  | 'LAB_TEST'
  | 'MEDICATION'
  | 'FOLLOW_UP'
  | 'MONITORING'
  | 'CONSULTATION'
  | 'OTHER'
export type ItemStatus = 'OPEN' | 'IN_PROGRESS' | 'COMPLETED'

export type Severity = 'STABLE' | 'WATCHER' | 'UNSTABLE'
export type AllergyStatus = 'UNKNOWN' | 'NONE_KNOWN' | 'HAS_ALLERGIES'
export type MedicationAction = 'START' | 'STOP' | 'INCREASE' | 'DECREASE' | 'HOLD'
export type AllergySeverity = 'MILD' | 'MODERATE' | 'SEVERE'
export type TransferState = 'NONE' | 'PROPOSED' | 'ACCEPTED' | 'DECLINED' | 'QUERIED'
export type Decision = 'ACCEPT' | 'DECLINE' | 'QUERY'
export type CheckStatus = 'OPEN' | 'PASSED' | 'FAILED' | 'VOID' | 'CONSUMED'

export interface MedicationPayload {
  drug: string
  action: MedicationAction
  dose?: string
  route?: string
  frequency?: string
  reason?: string
}

export interface AllergyPayload {
  substance: string
  reaction?: string
  severity?: AllergySeverity
}

export interface ContingencyPayload {
  condition: string
  action: string
}

export type NewFact =
  | { kind: 'MEDICATION'; payload: MedicationPayload }
  | { kind: 'ALLERGY'; payload: AllergyPayload }
  | { kind: 'CONTINGENCY'; payload: ContingencyPayload }

export type Fact = NewFact & { id: string }

export interface Page<T> {
  total: number
  limit: number
  offset: number
  items: T[]
}

/** A page of GET /handoffs. */
export interface HandoffList extends Page<HandoffEntry> {
  /** Every handoff hidden by the user's open check, whatever was asked for. */
  locked: LockedHandoff[]
}

export interface HandoffQuery {
  /** Any of these. */
  status?: HandoffStatus[]
  role?: 'receiver' | 'sender'
  sort?: 'newest' | 'urgent'
  /** Part of the patient's name or MRN. */
  q?: string
  limit?: number
  offset?: number
}

export interface Ward {
  id: string
  name: string
}

export interface User {
  id: string
  email: string
  display_name: string
  role: Role
  is_active: boolean
  created_at: string
  /** Missing in a session stored before there were wards. */
  ward?: Ward | null
}

export interface UserSummary {
  id: string
  email: string
  /** Tells namesakes apart, unlike `display_name`. */
  name: string
  role: Role
}

export interface LoginRequest {
  email: string
  password: string
}

export interface LoginResponse {
  access_token: string
  token_type: string
  expires_in: number
  user: User
}

export interface SignupRequest {
  display_name: string
  email: string
  password: string
  role: 'intern' | 'nurse'
}

export interface Patient {
  id: string
  mrn: string
  name: string
  date_of_birth: string | null
  created_by: string
  created_at: string
  updated_at: string
  ward_id: string | null
  ward_name: string | null
}

export interface CreatePatientRequest {
  mrn: string
  name: string
  date_of_birth?: string
}

/**
 * A handoff in a list: what a row shows, without what the receiver check asks. Before its
 * receiver has opened it, they get no summary, priority, override, reason or version either.
 */
export interface HandoffEntry {
  id: string
  /** Missing in an answer of an older server, which means true. */
  opened?: boolean
  patient_id: string
  patient_name: string | null
  patient_mrn: string | null
  created_by: string
  created_by_email: string | null
  created_by_name: string | null
  assigned_to: string
  assigned_to_email: string | null
  assigned_to_name: string | null
  status: HandoffStatus
  priority: Priority | null
  is_ready: boolean
  diagnosis_summary: string | null
  follow_up_deadline: string | null
  version: number | null
  created_at: string
  updated_at: string
  /** The latest submit; null while the handoff is a draft. */
  sent_at: string | null
  accepted_at: string | null
  completed_at: string | null
  illness_severity: Severity | null
  responsible_id: string
  responsible_email: string | null
  responsible_name: string | null
  content_version: number | null
  /** The shift handover it belongs to; stays after the end. */
  session_id: string | null
  check: CheckSummary
  override: Override | null
  /** The latest return, while the handoff is a draft again. */
  returned?: Returned | null
  /** The latest escalation, while it is open. */
  escalation?: Escalation | null
}

export interface Handoff extends HandoffEntry {
  priority: Priority
  diagnosis_summary: string
  version: number
  content_version: number
  pending_tests: string | null
  medication_changes: string | null
  additional_notes: string | null
  allergy_status: AllergyStatus
  facts: Fact[]
  acknowledged_warnings: AcknowledgedWarning[]
}

export interface Returned {
  reason: string | null
  at: string
  by_email: string | null
  by_name: string | null
}

export interface Escalation {
  reason: string | null
  action_taken: string | null
  at: string
  by_email: string | null
  by_name: string | null
}

export interface AcknowledgedWarning {
  code: string
  field: string
  reason: string
  user_id: string
  at: string
}

export interface CheckSummary {
  open_check_id: string | null
  passed: boolean
  failed_count: number
  void_count: number
  attempts_left: number
}

export interface Override {
  reason: string
  at: string
  skipped: string[]
}

/** A task the user owns in a handoff they receive and have not opened. */
export interface UnopenedTask {
  id: string
  handoff_id: string
  patient_name: string | null
  handoff_status: string
  unopened: true
}

/** All a receiver may see of a handoff while their check on it is open. */
export interface LockedHandoff {
  id: string
  patient_name: string | null
  status: string
  locked: true
  check_id: string
}

export interface CreateHandoffRequest {
  patient_id: string
  assigned_to: string
  priority: Priority
  diagnosis_summary: string
  follow_up_deadline: string
  pending_tests?: string
  medication_changes?: string
  additional_notes?: string
  illness_severity?: Severity
  allergy_status?: AllergyStatus
  facts?: NewFact[]
}

export interface UpdateHandoffRequest {
  expected_version: number
  assigned_to?: string
  priority?: Priority
  diagnosis_summary?: string
  follow_up_deadline?: string
  pending_tests?: string | null
  medication_changes?: string | null
  additional_notes?: string | null
  illness_severity?: Severity
  allergy_status?: AllergyStatus
  facts?: NewFact[]
}

export interface HandoffItem {
  id: string
  handoff_id: string
  title: string
  description: string | null
  item_type: ItemType
  owner_id: string
  owner_email: string | null
  owner_name: string | null
  proposed_to: string | null
  proposed_to_name: string | null
  transfer_state: TransferState
  pending_decision: Decision | null
  transfer_note: string | null
  reply_note: string | null
  due_date: string | null
  status: ItemStatus
  version: number
  created_at: string
  updated_at: string
  completed_at: string | null
}

export interface ItemCollection {
  handoff_id: string
  item_count: number
  items: HandoffItem[]
}

export interface CreateItemRequest {
  title: string
  description?: string
  item_type: ItemType
  due_date?: string
}

export interface MyTask extends HandoffItem {
  patient_name: string | null
  handoff_status: HandoffStatus
  handoff_assigned_to: string
  /** False for someone who only owns a task there. */
  may_open: boolean
}

export interface MyTasks {
  owned: (MyTask | LockedHandoff | UnopenedTask)[]
  proposed: (MyTask | LockedHandoff)[]
  /** Unanswered questions on handoffs the user sent, oldest first. */
  questions: InboxQuestion[]
}

/** A question to the sender of a handoff. */
export interface Question {
  id: string
  fact_id: string | null
  /** The fact's line as it read when the question was asked. */
  about: string | null
  text: string
  asked_by_name: string | null
  asked_at: string
  answer: string | null
  answered_by_name: string | null
  answered_at: string | null
}

export interface InboxQuestion {
  id: string
  handoff_id: string
  patient_name: string | null
  about: string | null
  text: string
  asked_by_name: string | null
  asked_at: string
}

export interface Finding {
  code: string
  level: 'BLOCK' | 'WARN'
  field: string
  message: string
  fix: string
}

export interface ReadinessCheck {
  handoff_id: string
  is_ready: boolean
  blocks: Finding[]
  warnings: Finding[]
  checked_at: string
}

export interface Acknowledgement {
  code: string
  field: string
  reason: string
}

export type AnswerType = 'CHOICE' | 'NAME' | 'DOSE' | 'TIME' | 'PERSON'

export interface CheckQuestion {
  id: string
  prompt: string
  is_follow_up: boolean
  /** What the receiver enters. */
  answer_type: AnswerType
  /** For CHOICE, else empty. */
  options: { id: string; text: string }[]
  /** For DOSE, else empty. */
  units: string[]
  /** For TIME, the zone the time is read in; else null. */
  timezone: string | null
}

/** One answer, without the question it is for. */
export type AnswerBody =
  | { option_id: string }
  | { text: string }
  | { amount: string; unit: string }
  | { local_time: string }
  | { user_id: string }
  | { not_sure: true }

export interface Check {
  id: string
  handoff_id: string
  status: CheckStatus
  asked: number
  budget: number
  question: CheckQuestion | null
  /** Once the check is over. Null while it is open. */
  attempts_left?: number | null
}

export interface CheckAnswer {
  correct: boolean
  source_line: string | null
  check: Check
}

export interface MissedFacts {
  total_checks: number
  by_kind: { kind: string; field: string; asked: number; missed: number }[]
  /** Checks answered to the end, and the median of their times. */
  time: { checks: number; median_seconds: number | null }
}

export type HistoryEvent =
  | 'CREATED'
  | 'SENT'
  | 'QUESTION_ASKED'
  | 'QUESTION_ANSWERED'
  | 'RETURNED'
  | 'CHECK_FAILED'
  | 'CHECK_PASSED'
  | 'ACCEPTED'
  | 'ACCEPTED_BY_OVERRIDE'
  | 'ESCALATED'
  | 'ESCALATION_RESOLVED'
  | 'REASSIGNED'
  | 'COMPLETED'

export interface HistoryEntry {
  at: string
  event: HistoryEvent
  by_name: string | null
  /** Who got the handoff, for a reassignment only. */
  to_name: string | null
  /** How long a finished check took; null for every other entry. */
  seconds: number | null
}

export interface History {
  items: HistoryEntry[]
}

/** A demo account that can be signed in to without its password. */
export interface DemoPerson {
  email: string
  name: string
  role: Role
}

export interface Toast {
  id: string
  type: 'success' | 'error' | 'warning' | 'info'
  message: string
}

/** One person handing several patients of a ward to another. */
export interface ShiftSession {
  id: string
  ward_id: string
  ward_name: string | null
  sender_id: string
  sender_name: string | null
  receiver_id: string
  receiver_name: string | null
  started_at: string
  ended_at: string | null
  version: number
  total: number
  /** Accepted, accepted by override, or returned. */
  done: number
}

export interface ShiftSessionPage extends ShiftSession {
  /** In the order of `sort=urgent`. Never sorted again here. */
  items: HandoffEntry[]
  locked: LockedHandoff[]
  taken_out: { handoff_id: string; patient_name: string | null; patient_mrn: string | null }[]
}

/** A patient of the caller's ward, to choose for a shift handover. */
export interface ShiftCandidate {
  id: string
  name: string
  mrn: string
  date_of_birth: string | null
  held: boolean
  /** The caller's own open session that has the patient. */
  session_id: string | null
}
