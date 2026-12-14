export type Role = 'ADMIN' | 'HR_MANAGER' | 'EMPLOYEE';

export interface AuthUser {
  id: number;
  email: string;
  first_name: string;
  last_name: string;
  full_name: string;
  role: Role;
  role_display: string;
  phone_number: string;
  must_change_password: boolean;
  is_active: boolean;
}

export interface Department {
  id: number;
  name: string;
  code: string;
  description: string;
  employee_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface Shift {
  id: number;
  name: string;
  start_time: string;
  end_time: string;
  break_duration_minutes: number;
  grace_period_minutes: number;
  is_active: boolean;
  is_overnight: boolean;
  scheduled_work_hours: string | number;
}

export interface Employee {
  id: number;
  employee_id: string;
  first_name: string;
  last_name: string;
  full_name: string;
  email: string;
  phone_number: string;
  profile_photo?: string | null;
  department: number;
  department_name: string;
  department_code: string;
  designation: string;
  address: string;
  date_of_joining: string;
  employment_status: 'ACTIVE' | 'ON_LEAVE' | 'SUSPENDED' | 'INACTIVE' | 'TERMINATED';
  assigned_role: Role;
  emergency_contact: string;
  must_change_password?: boolean;
}

export interface OneTimeCredentials {
  employee_id: string;
  email: string;
  initial_password: string;
  role: Role;
  must_change_password: boolean;
}

export interface CreateEmployeeResponse extends Employee {
  one_time_credentials: OneTimeCredentials;
}

export interface DemoAccountStatus {
  email: string;
  full_name: string;
  role: Role;
  employee_id: string | null;
  department_name: string;
  is_provisioned: boolean;
  database_status?: string;
  is_active: boolean;
  must_change_password: boolean;
}

export interface DemoSeedCredential {
  employee_id: string;
  full_name: string;
  email: string;
  role: Role;
  department_name: string;
  initial_password: string;
  must_change_password: boolean;
  credential_event: 'CREATED' | 'ROTATED';
}

export interface DemoSeedResponse {
  message?: string;
  created_count?: number;
  rotated_count?: number;
  preserved_count?: number;
  one_time_credentials?: DemoSeedCredential[];
  accounts: DemoAccountStatus[];
  counts: {
    departments: number;
    employees: number;
    attendance_records: number;
    leave_requests: number;
    notifications: number;
  };
}

export interface SessionResponse {
  user: AuthUser;
  employee: Employee | null;
  must_change_password: boolean;
}

export interface EmployeeShift {
  id: number;
  employee: number;
  employee_code: string;
  employee_name: string;
  shift: number;
  shift_name: string;
  start_date: string;
  end_date: string | null;
  is_active: boolean;
}

export interface AttendanceRecord {
  id: number;
  employee: number;
  employee_code: string;
  employee_name: string;
  department_name: string;
  shift: number | null;
  shift_name: string;
  attendance_date: string;
  check_in_time: string | null;
  check_out_time: string | null;
  check_in_method: 'WEB' | 'QR' | 'BIOMETRIC' | 'ADMIN';
  check_out_method: string;
  status: 'PRESENT' | 'LATE' | 'HALF_DAY' | 'ABSENT' | 'ON_LEAVE';
  status_display: string;
  total_work_hours: string | number;
  overtime_hours: string | number;
  late_minutes: number;
  location_label: string;
  notes: string;
  correction_reason: string;
}

export interface BiometricDevice {
  id: number;
  device_id: string;
  name: string;
  modality: 'FINGERPRINT' | 'FACE' | 'MULTI';
  provider_name: string;
  external_reference: string;
  location: string;
  is_simulated: boolean;
  is_active: boolean;
}

export interface BiometricVerificationLog {
  id: number;
  employee: number;
  employee_code: string;
  device: number | null;
  device_name: string;
  modality: string;
  provider_name: string;
  is_simulated: boolean;
  status: 'SUCCESS' | 'FAILED' | 'ERROR';
  external_event_id: string;
  message: string;
  verified_at: string;
}

export interface LeaveType {
  id: number;
  name: string;
  code: string;
  default_annual_days: string | number;
  is_paid: boolean;
  requires_document: boolean;
  is_active: boolean;
}

export interface LeaveBalance {
  id: number;
  leave_type: number;
  leave_type_name: string;
  leave_type_code: string;
  year: number;
  total_allocated: string | number;
  used_days: string | number;
  remaining_days: string | number;
}

export interface LeaveRequest {
  id: number;
  employee: number;
  employee_code: string;
  employee_name: string;
  leave_type: number;
  leave_type_name: string;
  start_date: string;
  end_date: string;
  total_days: string | number;
  reason: string;
  supporting_document?: string | null;
  application_date: string;
  status: 'PENDING' | 'APPROVED' | 'REJECTED' | 'CANCELLED';
  status_display: string;
  approver: number | null;
  approval_remarks: string;
  reviewed_at: string | null;
}

export interface Holiday {
  id: number;
  name: string;
  date: string;
  description: string;
  is_annual: boolean;
}

export interface NotificationItem {
  id: number;
  title: string;
  message: string;
  category: 'ATTENDANCE' | 'LEAVE' | 'SYSTEM' | 'ANNOUNCEMENT';
  category_display: string;
  is_read: boolean;
  read_at: string | null;
  link: string;
  created_at: string;
}

export interface AuditLog {
  id: number;
  actor_username: string;
  action: string;
  target_model: string;
  target_id: string;
  description: string;
  ip_address: string | null;
  created_at: string;
}

export interface DashboardPayload {
  today: string;
  role: Role;
  unread_notifications: number;
  management?: {
    today: string;
    is_holiday_today: boolean;
    total_employees: number;
    present_today: number;
    on_time_today: number;
    late_today: number;
    on_leave_today: number;
    absent_today: number;
    attendance_percentage: number;
    pending_leave_count: number;
    dept_stats: Array<{
      id: number;
      name: string;
      code: string;
      total: number;
      present: number;
      late: number;
      on_leave: number;
      percentage: number;
    }>;
    chart_payload: {
      weekly_labels: string[];
      weekly_present: number[];
      weekly_late: number[];
      monthly_labels: string[];
      monthly_rates: number[];
      dept_labels: string[];
      dept_rates: number[];
    };
    pending_leaves: LeaveRequest[];
    recent_activities: AuditLog[];
  };
  personal: {
    today_record: AttendanceRecord | null;
    assigned_shift: Shift | null;
    leave_balances: LeaveBalance[];
    recent_attendance: AttendanceRecord[];
    pending_leaves: LeaveRequest[];
  } | null;
}

export interface ReportSummaryResponse {
  report_type: string;
  start_date: string;
  end_date: string;
  summary: {
    total_days_logged: number;
    present_count: number;
    late_count: number;
    half_day_count: number;
    on_leave_count: number;
    absent_count: number;
    total_work_hours: string | number;
    total_overtime_hours: string | number;
    total_late_minutes: number;
  };
  daily_stats: Array<{
    attendance_date: string;
    present: number;
    late: number;
    on_leave: number;
  }>;
  records: AttendanceRecord[];
}
