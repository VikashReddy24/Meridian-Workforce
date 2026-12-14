import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  BarChart3,
  Bell,
  Building2,
  CalendarDays,
  CalendarMinus,
  Check,
  CheckCircle2,
  Clock,
  Copy,
  Eye,
  EyeOff,
  FileDown,
  FileSpreadsheet,
  Fingerprint,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu,
  Pencil,
  Plus,
  Printer,
  QrCode,
  Settings,
  ShieldCheck,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import {
  API_BASE_URL,
  ApiError,
  apiRequest,
  clearCsrfToken,
  downloadBackendFile,
  ensureCsrfToken,
  unwrapList,
} from './api/client';
import { AttendanceChart } from './components/AttendanceChart';
import type {
  AttendanceRecord,
  AuditLog,
  AuthUser,
  BiometricDevice,
  BiometricVerificationLog,
  CreateEmployeeResponse,
  DashboardPayload,
  DemoAccountStatus,
  DemoSeedCredential,
  DemoSeedResponse,
  Department,
  Employee,
  EmployeeShift,
  Holiday,
  LeaveBalance,
  LeaveRequest,
  LeaveType,
  NotificationItem,
  OneTimeCredentials,
  ReportSummaryResponse,
  SessionResponse,
  Shift,
} from './types';

type PageKey =
  | 'dashboard'
  | 'employees'
  | 'departments'
  | 'shifts'
  | 'attendance'
  | 'qr'
  | 'leaves'
  | 'reports'
  | 'holidays'
  | 'notifications'
  | 'audit'
  | 'settings';

const STATUS_STYLES: Record<string, string> = {
  PRESENT: 'text-[#15803D]',
  LATE: 'text-[#B45309]',
  ABSENT: 'text-[#B91C1C]',
  HALF_DAY: 'text-[#0369A1]',
  ON_LEAVE: 'text-[#1D4ED8]',
  APPROVED: 'text-[#15803D]',
  PENDING: 'text-[#B45309]',
  REJECTED: 'text-[#B91C1C]',
  CANCELLED: 'text-[#64748B]',
  ACTIVE: 'text-[#15803D]',
  INACTIVE: 'text-[#64748B]',
  SUSPENDED: 'text-[#B45309]',
  TERMINATED: 'text-[#B91C1C]',
};

function formatTime(iso: string | null): string {
  if (!iso) return '-';
  const parsed = new Date(iso);
  if (!Number.isNaN(parsed.getTime())) {
    return parsed.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  return iso.slice(11, 16) || '-';
}

function formatDateTime(iso: string | null): string {
  if (!iso) return '-';
  const parsed = new Date(iso);
  if (!Number.isNaN(parsed.getTime())) {
    return parsed.toLocaleString();
  }
  return iso;
}

export default function App() {
  const [authChecking, setAuthChecking] = useState(true);
  const [backendOffline, setBackendOffline] = useState(false);
  const [currentUser, setCurrentUser] = useState<AuthUser | null>(null);
  const [currentEmployee, setCurrentEmployee] = useState<Employee | null>(null);
  const [mustChangePassword, setMustChangePassword] = useState(false);

  const [loginEmail, setLoginEmail] = useState('');
  const [loginPassword, setLoginPassword] = useState('');
  const [loginLoading, setLoginLoading] = useState(false);

  const [pwForm, setPwForm] = useState({ current_password: '', new_password: '', confirm_password: '' });
  const [pwSubmitting, setPwSubmitting] = useState(false);

  const [activePage, setActivePage] = useState<PageKey>('dashboard');
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [banner, setBanner] = useState<{ text: string; isError: boolean } | null>(null);

  // Domain state fetched from Django REST APIs
  const [dashboard, setDashboard] = useState<DashboardPayload | null>(null);
  const [employees, setEmployees] = useState<Employee[]>([]);
  const [departments, setDepartments] = useState<Department[]>([]);
  const [shifts, setShifts] = useState<Shift[]>([]);
  const [shiftAssignments, setShiftAssignments] = useState<EmployeeShift[]>([]);
  const [attendance, setAttendance] = useState<AttendanceRecord[]>([]);
  const [biometricDevices, setBiometricDevices] = useState<BiometricDevice[]>([]);
  const [biometricLogs, setBiometricLogs] = useState<BiometricVerificationLog[]>([]);
  const [leaveTypes, setLeaveTypes] = useState<LeaveType[]>([]);
  const [leaveBalances, setLeaveBalances] = useState<LeaveBalance[]>([]);
  const [leaveRequests, setLeaveRequests] = useState<LeaveRequest[]>([]);
  const [holidays, setHolidays] = useState<Holiday[]>([]);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLog[]>([]);
  const [reportSummary, setReportSummary] = useState<ReportSummaryResponse | null>(null);

  // Employee onboarding & management views (Admin-only creation)
  const [employeeSubView, setEmployeeSubView] = useState<'list' | 'create' | 'created'>('list');
  const [nextEmployeeId, setNextEmployeeId] = useState('MW-EMP-0001');
  const [createdCredentials, setCreatedCredentials] = useState<OneTimeCredentials | null>(null);
  const [copiedCredentials, setCopiedCredentials] = useState(false);
  const [showCreatedPassword, setShowCreatedPassword] = useState(true);
  const [editingEmployee, setEditingEmployee] = useState<Employee | null>(null);

  const [newEmp, setNewEmp] = useState({
    first_name: '',
    last_name: '',
    email: '',
    password: '',
    phone_number: '',
    department: '',
    designation: '',
    date_of_joining: new Date().toISOString().slice(0, 10),
    employment_status: 'ACTIVE',
    assigned_role: 'EMPLOYEE',
    address: '',
    emergency_contact: '',
  });

  // Filters & interactive modals
  const [empSearch, setEmpSearch] = useState('');
  const [empDeptFilter, setEmpDeptFilter] = useState('');
  const [empStatusFilter, setEmpStatusFilter] = useState('');
  const [attStatusFilter, setAttStatusFilter] = useState('');
  const [attDateFilter, setAttDateFilter] = useState('');
  const [selectedBioDeviceId, setSelectedBioDeviceId] = useState('');
  const [qrBundle, setQrBundle] = useState<{
    token: string;
    qr_image_data_uri: string;
    expires_in_seconds: number;
    employee_id: string;
    employee_name: string;
  } | null>(null);
  const [qrVerifyToken, setQrVerifyToken] = useState('');
  const [correctModalRecord, setCorrectModalRecord] = useState<AttendanceRecord | null>(null);
  const [correctStatus, setCorrectStatus] = useState<AttendanceRecord['status']>('PRESENT');
  const [correctReason, setCorrectReason] = useState('');
  const [correctNotes, setCorrectNotes] = useState('');

  // Form states for departments, shifts, leaves, holidays, broadcasts, reports, self-profile
  const [newDept, setNewDept] = useState({ id: null as number | null, name: '', code: '', description: '' });
  const [newShift, setNewShift] = useState({
    id: null as number | null,
    name: '',
    start_time: '09:00',
    end_time: '18:00',
    break_duration_minutes: '60',
    grace_period_minutes: '15',
  });
  const [newAssign, setNewAssign] = useState({
    employee: '',
    shift: '',
    start_date: new Date().toISOString().slice(0, 10),
    end_date: '',
  });
  const [newLeave, setNewLeave] = useState({
    leave_type: '',
    start_date: new Date().toISOString().slice(0, 10),
    end_date: new Date().toISOString().slice(0, 10),
    reason: '',
    supporting_document: null as File | null,
  });
  const [newLeaveType, setNewLeaveType] = useState({
    name: '',
    code: '',
    default_annual_days: '12.0',
    is_paid: true,
    requires_document: false,
  });
  const [newHoliday, setNewHoliday] = useState({ name: '', date: '', description: '', is_annual: false });
  const [broadcastForm, setBroadcastForm] = useState({ title: '', message: '', send_email: false });
  const [reportFilters, setReportFilters] = useState({
    report_type: 'MONTHLY',
    start_date: '',
    end_date: '',
    department: '',
    employee: '',
  });
  const [selfProfileForm, setSelfProfileForm] = useState({
    phone_number: '',
    address: '',
    emergency_contact: '',
  });
  const [demoSeeding, setDemoSeeding] = useState(false);
  const [demoDirectoryAccounts, setDemoDirectoryAccounts] = useState<DemoAccountStatus[]>([]);
  const [demoDirectoryCounts, setDemoDirectoryCounts] = useState<DemoSeedResponse['counts'] | null>(null);
  const [demoStatusLoading, setDemoStatusLoading] = useState(false);
  const [demoStatusError, setDemoStatusError] = useState<string | null>(null);
  const [demoSeedCredentials, setDemoSeedCredentials] = useState<DemoSeedCredential[]>([]);
  const [showDemoPasswords, setShowDemoPasswords] = useState(false);
  const [copiedDemoCredentials, setCopiedDemoCredentials] = useState(false);
  const [confirmDemoRotation, setConfirmDemoRotation] = useState(false);

  const notify = useCallback((text: string, isError = false) => {
    setBanner({ text, isError });
    window.setTimeout(() => setBanner(null), 5500);
  }, []);

  const checkSession = useCallback(async () => {
    setAuthChecking(true);
    try {
      await ensureCsrfToken();
      const session = await apiRequest<SessionResponse>('/api/v1/accounts/me/');
      setBackendOffline(false);
      setCurrentUser(session.user);
      setCurrentEmployee(session.employee);
      setMustChangePassword(Boolean(session.must_change_password));
      if (session.employee) {
        setSelfProfileForm({
          phone_number: session.employee.phone_number || '',
          address: session.employee.address || '',
          emergency_contact: session.employee.emergency_contact || '',
        });
      }
    } catch (err) {
      if (err instanceof ApiError && (err.status === 401 || err.status === 403)) {
        setBackendOffline(false);
        setCurrentUser(null);
        setCurrentEmployee(null);
        setMustChangePassword(false);
      } else {
        setBackendOffline(true);
        setCurrentUser(null);
      }
    } finally {
      setAuthChecking(false);
    }
  }, []);

  useEffect(() => {
    checkSession();
  }, [checkSession]);

  const loadReportSummary = useCallback(async () => {
    if (!currentUser || mustChangePassword) return;
    const params = new URLSearchParams();
    params.set('report_type', reportFilters.report_type);
    if (reportFilters.start_date) params.set('start_date', reportFilters.start_date);
    if (reportFilters.end_date) params.set('end_date', reportFilters.end_date);
    if (reportFilters.department) params.set('department', reportFilters.department);
    if (reportFilters.employee) params.set('employee', reportFilters.employee);
    try {
      const data = await apiRequest<ReportSummaryResponse>(`/api/v1/reports/api/summary/?${params.toString()}`);
      setReportSummary(data);
    } catch (err) {
      notify((err as Error).message, true);
    }
  }, [currentUser, mustChangePassword, reportFilters, notify]);

  const loadNextEmployeeId = useCallback(async () => {
    if (currentUser?.role !== 'ADMIN' || mustChangePassword) return;
    try {
      const res = await apiRequest<{ next_employee_id: string }>('/api/v1/employees/api/next-id/');
      setNextEmployeeId(res.next_employee_id);
    } catch {
      // Ignore if not admin
    }
  }, [currentUser?.role, mustChangePassword]);

  const loadDemoProvisioningStatus = useCallback(async () => {
    if (currentUser?.role !== 'ADMIN' || mustChangePassword) return;
    setDemoStatusLoading(true);
    setDemoStatusError(null);
    try {
      const demoStatus = await apiRequest<DemoSeedResponse>('/api/v1/core/api/seed-demo/status/');
      setDemoDirectoryAccounts(demoStatus.accounts || []);
      setDemoDirectoryCounts(demoStatus.counts || null);
    } catch (err) {
      setDemoStatusError((err as Error).message || 'Unable to load provisioning status from Django.');
    } finally {
      setDemoStatusLoading(false);
    }
  }, [currentUser?.role, mustChangePassword]);

  const loadWorkspaceData = useCallback(async () => {
    if (!currentUser || mustChangePassword) return;
    const isMgmt = currentUser.role === 'ADMIN' || currentUser.role === 'HR_MANAGER';
    const isAdm = currentUser.role === 'ADMIN';
    try {
      const [dash, sh, assign, att, bioDev, bioLogs, lt, lb, lr, hols, notifs] = await Promise.all([
        apiRequest<DashboardPayload>('/api/v1/core/api/dashboard/'),
        apiRequest<Shift[] | { results: Shift[] }>('/api/v1/shifts/api/'),
        apiRequest<EmployeeShift[] | { results: EmployeeShift[] }>('/api/v1/shifts/api/assignments/'),
        apiRequest<AttendanceRecord[] | { results: AttendanceRecord[] }>('/api/v1/attendance/api/'),
        apiRequest<BiometricDevice[] | { results: BiometricDevice[] }>('/api/v1/biometrics/api/devices/'),
        apiRequest<BiometricVerificationLog[] | { results: BiometricVerificationLog[] }>('/api/v1/biometrics/api/logs/'),
        apiRequest<LeaveType[] | { results: LeaveType[] }>('/api/v1/leaves/api/types/'),
        apiRequest<LeaveBalance[] | { results: LeaveBalance[] }>('/api/v1/leaves/api/balances/'),
        apiRequest<LeaveRequest[] | { results: LeaveRequest[] }>('/api/v1/leaves/api/requests/'),
        apiRequest<Holiday[] | { results: Holiday[] }>('/api/v1/core/api/holidays/'),
        apiRequest<NotificationItem[] | { results: NotificationItem[] }>('/api/v1/notifications/api/'),
      ]);

      setDashboard(dash);
      setShifts(unwrapList(sh));
      setShiftAssignments(unwrapList(assign));
      setAttendance(unwrapList(att));
      const devices = unwrapList(bioDev);
      setBiometricDevices(devices);
      if (devices.length && !selectedBioDeviceId) {
        setSelectedBioDeviceId(String(devices[0].id));
      }
      setBiometricLogs(unwrapList(bioLogs));
      const typesList = unwrapList(lt);
      setLeaveTypes(typesList);
      if (typesList.length && !newLeave.leave_type) {
        setNewLeave((prev) => ({ ...prev, leave_type: String(typesList[0].id) }));
      }
      setLeaveBalances(unwrapList(lb));
      setLeaveRequests(unwrapList(lr));
      setHolidays(unwrapList(hols));
      setNotifications(unwrapList(notifs));

      if (isMgmt) {
        const [deptsRes, empsRes] = await Promise.all([
          apiRequest<Department[] | { results: Department[] }>('/api/v1/departments/api/'),
          apiRequest<Employee[] | { results: Employee[] }>('/api/v1/employees/api/'),
        ]);
        const deptsList = unwrapList(deptsRes);
        setDepartments(deptsList);
        if (deptsList.length && !newEmp.department) {
          setNewEmp((prev) => ({ ...prev, department: String(deptsList[0].id) }));
        }
        setEmployees(unwrapList(empsRes));
      } else {
        setDepartments([]);
        setEmployees([]);
      }

      if (isAdm) {
        const logsRes = await apiRequest<AuditLog[] | { results: AuditLog[] }>('/api/v1/core/api/audit-logs/');
        setAuditLogs(unwrapList(logsRes));
        loadNextEmployeeId();
        loadDemoProvisioningStatus();
      } else {
        setAuditLogs([]);
        setDemoDirectoryAccounts([]);
        setDemoDirectoryCounts(null);
        setDemoStatusError(null);
        setDemoStatusLoading(false);
      }
    } catch (err) {
      if (err instanceof ApiError && err.status === 401) {
        setCurrentUser(null);
      } else {
        notify((err as Error).message, true);
      }
    }
  }, [
    currentUser,
    mustChangePassword,
    notify,
    loadNextEmployeeId,
    loadDemoProvisioningStatus,
    selectedBioDeviceId,
    newLeave.leave_type,
    newEmp.department,
  ]);

  useEffect(() => {
    loadWorkspaceData();
  }, [loadWorkspaceData]);

  useEffect(() => {
    if (activePage === 'reports' && currentUser && !mustChangePassword) {
      loadReportSummary();
    }
  }, [activePage, currentUser, mustChangePassword, loadReportSummary]);

  async function handleLoginSubmit(e: React.FormEvent) {
    e.preventDefault();
    setLoginLoading(true);
    setBanner(null);
    try {
      const session = await apiRequest<SessionResponse>('/api/v1/accounts/api/login/', {
        method: 'POST',
        body: JSON.stringify({ email: loginEmail.trim(), password: loginPassword }),
      });
      setBackendOffline(false);
      setCurrentUser(session.user);
      setCurrentEmployee(session.employee);
      setMustChangePassword(Boolean(session.must_change_password));
      setLoginPassword('');
      setActivePage('dashboard');
      if (session.employee) {
        setSelfProfileForm({
          phone_number: session.employee.phone_number || '',
          address: session.employee.address || '',
          emergency_contact: session.employee.emergency_contact || '',
        });
      }
    } catch (err) {
      if (err instanceof ApiError) {
        notify(err.message, true);
      } else {
        setBackendOffline(true);
        notify(
          API_BASE_URL
            ? `Cannot reach Django API at ${API_BASE_URL}. Verify the Railway Django service is running and CORS_ALLOWED_ORIGINS includes this origin.`
            : 'Django backend unreachable. Set VITE_API_BASE_URL for production or start Django locally on port 8000.',
          true
        );
      }
    } finally {
      setLoginLoading(false);
    }
  }

  async function handleSignOut() {
    try {
      await apiRequest('/api/v1/accounts/api/logout/', { method: 'POST' });
    } catch {
      // Ignore logout network edge errors
    }
    clearCsrfToken();
    setCurrentUser(null);
    setCurrentEmployee(null);
    setMustChangePassword(false);
    setDashboard(null);
    setEmployees([]);
    setDepartments([]);
    setShifts([]);
    setShiftAssignments([]);
    setAttendance([]);
    setLeaveRequests([]);
    setLeaveBalances([]);
    setNotifications([]);
    setAuditLogs([]);
    setReportSummary(null);
    setQrBundle(null);
    setCreatedCredentials(null);
    setCopiedCredentials(false);
    setShowCreatedPassword(true);
    setEmployeeSubView('list');
    setDemoDirectoryAccounts([]);
    setDemoDirectoryCounts(null);
    setDemoStatusLoading(false);
    setDemoStatusError(null);
    setDemoSeedCredentials([]);
    setShowDemoPasswords(false);
    setCopiedDemoCredentials(false);
    setConfirmDemoRotation(false);
  }

  async function handleChangePasswordSubmit(e: React.FormEvent) {
    e.preventDefault();
    setPwSubmitting(true);
    try {
      await apiRequest('/api/v1/accounts/api/change-password/', {
        method: 'POST',
        body: JSON.stringify(pwForm),
      });
      setPwForm({ current_password: '', new_password: '', confirm_password: '' });
      setMustChangePassword(false);
      notify('Password updated securely. Workspace unlocked.');
      await checkSession();
    } catch (err) {
      notify((err as Error).message, true);
    } finally {
      setPwSubmitting(false);
    }
  }

  const isManagement = currentUser?.role === 'ADMIN' || currentUser?.role === 'HR_MANAGER';
  const isAdmin = currentUser?.role === 'ADMIN';
  const unreadCount = notifications.filter((n) => !n.is_read).length;

  const filteredEmployees = useMemo(() => {
    return employees.filter((e) => {
      const q = empSearch.trim().toLowerCase();
      const matchesQ =
        !q ||
        e.employee_id.toLowerCase().includes(q) ||
        e.full_name.toLowerCase().includes(q) ||
        e.email.toLowerCase().includes(q) ||
        e.designation.toLowerCase().includes(q);
      const matchesDept = !empDeptFilter || String(e.department) === empDeptFilter;
      const matchesStatus = !empStatusFilter || e.employment_status === empStatusFilter;
      return matchesQ && matchesDept && matchesStatus;
    });
  }, [employees, empSearch, empDeptFilter, empStatusFilter]);

  const filteredAttendance = useMemo(() => {
    return attendance.filter((a) => {
      const matchesStatus = !attStatusFilter || a.status === attStatusFilter;
      const matchesDate = !attDateFilter || a.attendance_date === attDateFilter;
      return matchesStatus && matchesDate;
    });
  }, [attendance, attStatusFilter, attDateFilter]);

  const navItems = useMemo(() => {
    const items: Array<{ key: PageKey; label: string; icon: React.ReactNode }> = [
      { key: 'dashboard', label: 'Dashboard', icon: <LayoutDashboard className="w-4 h-4" /> },
    ];
    if (isManagement) {
      items.push(
        { key: 'employees', label: 'Employees', icon: <Users className="w-4 h-4" /> },
        { key: 'departments', label: 'Departments', icon: <Building2 className="w-4 h-4" /> }
      );
    }
    items.push(
      { key: 'shifts', label: 'Shifts', icon: <Clock className="w-4 h-4" /> },
      { key: 'attendance', label: 'Attendance', icon: <CheckCircle2 className="w-4 h-4" /> },
      { key: 'qr', label: 'QR Attendance', icon: <QrCode className="w-4 h-4" /> },
      { key: 'leaves', label: 'Leave Management', icon: <CalendarMinus className="w-4 h-4" /> },
      { key: 'reports', label: 'Reports', icon: <BarChart3 className="w-4 h-4" /> },
      { key: 'holidays', label: 'Holidays', icon: <CalendarDays className="w-4 h-4" /> },
      { key: 'notifications', label: `Notifications${unreadCount ? ` (${unreadCount})` : ''}`, icon: <Bell className="w-4 h-4" /> }
    );
    if (isAdmin) {
      items.push({ key: 'audit', label: 'Audit Logs', icon: <ShieldCheck className="w-4 h-4" /> });
    }
    items.push({ key: 'settings', label: 'Account & Security', icon: <Settings className="w-4 h-4" /> });
    return items;
  }, [isManagement, isAdmin, unreadCount]);

  async function handleExportReport(kind: 'pdf' | 'excel') {
    const params = new URLSearchParams();
    params.set('report_type', reportFilters.report_type);
    if (reportFilters.start_date) params.set('start_date', reportFilters.start_date);
    if (reportFilters.end_date) params.set('end_date', reportFilters.end_date);
    if (reportFilters.department) params.set('department', reportFilters.department);
    if (reportFilters.employee) params.set('employee', reportFilters.employee);
    const ext = kind === 'pdf' ? 'pdf' : 'xlsx';
    try {
      await downloadBackendFile(
        `/reports/export/${kind}/?${params.toString()}`,
        `meridian_attendance_report.${ext}`
      );
    } catch (err) {
      notify((err as Error).message, true);
    }
  }

  async function handleGenerateQr() {
    try {
      const data = await apiRequest<{
        token: string;
        qr_image_data_uri: string;
        expires_in_seconds: number;
        employee_id: string;
        employee_name: string;
      }>('/api/v1/attendance/api/qr/generate/');
      setQrBundle(data);
    } catch (err) {
      notify((err as Error).message, true);
    }
  }

  if (authChecking) {
    return (
      <div className="min-h-screen bg-[#F4F6F9] flex items-center justify-center p-4">
        <div className="bg-white border border-[#E5E7EB] rounded-xl px-5 py-4 text-sm text-[#4B5563] shadow-xs">
          Connecting to Meridian Workforce Django Backend...
        </div>
      </div>
    );
  }

  // LOGIN SCREEN (Real Django Email + Password Session Auth · 60-30-10 Light Theme)
  if (!currentUser) {
    const currentOrigin = typeof window !== 'undefined' ? window.location.origin : '';

    return (
      <div className="min-h-screen bg-[#F4F6F9] flex items-center justify-center p-4 lg:p-8">
        <div className="w-full max-w-md bg-white border border-[#E5E7EB] rounded-2xl p-8 shadow-xs flex flex-col justify-between">
          <div>
            <div className="flex items-center gap-3 mb-6">
              <div className="w-11 h-11 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] flex items-center justify-center text-[#2563EB] shrink-0">
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Meridian Workforce</h1>
                <p className="text-xs text-[#6B7280] mt-0.5">
                  Enterprise Employee Attendance Management System
                </p>
              </div>
            </div>

            {backendOffline && (
              <div className="mb-4 rounded-xl px-4 py-3 text-xs border bg-[#FFFBEB] border-[#FDE68A] text-[#92400E] space-y-1">
                <div className="font-semibold">Django Backend Unreachable</div>
                <div>
                  {API_BASE_URL ? (
                    <>
                      Could not reach <span className="font-mono">{API_BASE_URL}</span> from{' '}
                      <span className="font-mono">{currentOrigin}</span>. Ensure the Django API server is running and{' '}
                      <span className="font-mono">CORS_ALLOWED_ORIGINS</span> includes this origin.
                    </>
                  ) : (
                    <>
                      Set <span className="font-mono">VITE_API_BASE_URL</span> to your Django API URL (or run Django locally on port 8000).
                    </>
                  )}
                </div>
              </div>
            )}

            {banner && (
              <div
                className={`mb-4 rounded-xl px-4 py-3 text-xs border ${
                  banner.isError
                    ? 'bg-[#FEF2F2] border-[#FECACA] text-[#B91C1C]'
                    : 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]'
                }`}
              >
                {banner.text}
              </div>
            )}

            <form onSubmit={handleLoginSubmit} className="space-y-4">
              <div>
                <label className="block text-xs font-semibold text-[#374151] mb-1.5" htmlFor="login-email">
                  Work Email Address
                </label>
                <input
                  id="login-email"
                  type="email"
                  required
                  autoComplete="email"
                  placeholder="Enter your work email"
                  value={loginEmail}
                  onChange={(e) => setLoginEmail(e.target.value)}
                  className="w-full rounded-lg border border-[#D1D5DB] px-3.5 py-2.5 text-sm bg-white text-[#111827] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-[#374151] mb-1.5" htmlFor="login-password">
                  Password
                </label>
                <input
                  id="login-password"
                  type="password"
                  required
                  autoComplete="current-password"
                  placeholder="Enter your password"
                  value={loginPassword}
                  onChange={(e) => setLoginPassword(e.target.value)}
                  className="w-full rounded-lg border border-[#D1D5DB] px-3.5 py-2.5 text-sm bg-white text-[#111827] focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                />
              </div>
              <button
                type="submit"
                disabled={loginLoading}
                className="w-full py-2.5 px-4 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-60 text-white text-sm font-semibold transition-colors"
              >
                {loginLoading ? 'Authenticating with Django...' : 'Sign In to Workspace'}
              </button>
            </form>
          </div>

          <div className="mt-6 pt-5 border-t border-[#E5E7EB] text-xs text-[#6B7280] space-y-1">
            <div>Role-based Django session authentication with CSRF protection and MySQL persistence.</div>
            <div>
              API Target:{' '}
              <span className="font-mono text-[#374151] break-all">
                {API_BASE_URL || `${currentOrigin} (Vite /api proxy)`}
              </span>
            </div>
          </div>
        </div>
      </div>
    );
  }

  // MANDATORY INITIAL PASSWORD CHANGE SCREEN
  if (mustChangePassword) {
    return (
      <div className="min-h-screen bg-[#F4F6F9] flex items-center justify-center p-4">
        <div className="w-full max-w-md bg-white border border-[#E5E7EB] rounded-2xl p-8 shadow-xs">
          <div className="flex items-center gap-2.5 mb-3">
            <KeyRound className="w-5 h-5 text-[#2563EB]" />
            <h1 className="text-lg font-bold text-[#111827]">Change Initial Password Required</h1>
          </div>
          <p className="text-sm text-[#4B5563] mb-5">
            Signed in as <span className="font-semibold text-[#111827]">{currentUser.email}</span>. You must update your temporary initial password before accessing Meridian Workforce.
          </p>

          {banner && (
            <div
              className={`mb-4 rounded-xl px-3.5 py-2.5 text-xs border ${
                banner.isError
                  ? 'bg-[#FEF2F2] border-[#FECACA] text-[#B91C1C]'
                  : 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]'
              }`}
            >
              {banner.text}
            </div>
          )}

          <form onSubmit={handleChangePasswordSubmit} className="space-y-3.5">
            <div>
              <label className="block text-xs font-semibold text-[#374151] mb-1">Current Initial Password</label>
              <input
                type="password"
                required
                value={pwForm.current_password}
                onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374151] mb-1">New Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={pwForm.new_password}
                onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
              />
            </div>
            <div>
              <label className="block text-xs font-semibold text-[#374151] mb-1">Confirm New Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={pwForm.confirm_password}
                onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
                className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm bg-white focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
              />
            </div>
            <div className="pt-2 flex items-center gap-2">
              <button
                type="submit"
                disabled={pwSubmitting}
                className="flex-1 py-2.5 px-4 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-60 text-white text-sm font-semibold transition-colors"
              >
                {pwSubmitting ? 'Updating...' : 'Update Password & Continue'}
              </button>
              <button
                type="button"
                onClick={handleSignOut}
                className="px-4 py-2.5 rounded-lg border border-[#E5E7EB] bg-white text-[#374151] hover:bg-[#F1F5F9] text-sm font-medium"
              >
                Sign Out
              </button>
            </div>
          </form>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#F4F6F9] flex">
      {/* Sidebar (30% Elevated White Surface) */}
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-[260px] bg-white border-r border-[#E5E7EB] flex flex-col transition-transform duration-200 lg:translate-x-0 ${
          mobileMenuOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="h-16 px-5 border-b border-[#E5E7EB] flex items-center justify-between">
          <div className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-lg bg-[#EFF6FF] border border-[#BFDBFE] flex items-center justify-center text-[#2563EB]">
              <ShieldCheck className="w-4 h-4" />
            </span>
            <span className="font-bold text-[#111827] tracking-tight whitespace-nowrap">Meridian Workforce</span>
          </div>
          <button
            type="button"
            onClick={() => setMobileMenuOpen(false)}
            className="lg:hidden p-1.5 rounded-md text-[#6B7280] hover:bg-[#F1F5F9]"
            aria-label="Close navigation"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <nav className="flex-1 p-3 space-y-1 overflow-y-auto">
          {navItems.map((item) => (
            <button
              key={item.key}
              type="button"
              onClick={() => {
                setActivePage(item.key);
                setCreatedCredentials(null);
                setCopiedCredentials(false);
                setShowCreatedPassword(true);
                if (item.key === 'employees') {
                  setEmployeeSubView('list');
                }
                setMobileMenuOpen(false);
              }}
              className={`w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-colors whitespace-nowrap ${
                activePage === item.key
                  ? 'bg-[#EFF6FF] text-[#2563EB] font-semibold'
                  : 'text-[#4B5563] hover:bg-[#F1F5F9] hover:text-[#111827]'
              }`}
            >
              {item.icon}
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        <div className="p-4 border-t border-[#E5E7EB] text-xs">
          <div className="font-semibold text-[#111827] truncate">{currentUser.full_name}</div>
          <div className="text-[#6B7280] mt-0.5 truncate">{currentUser.email}</div>
          <div className="text-[#4B5563] font-medium mt-0.5 tabular-nums">
            {currentEmployee?.employee_id ? `${currentEmployee.employee_id} · ` : ''}
            {currentUser.role_display || currentUser.role}
          </div>
          <button
            type="button"
            onClick={handleSignOut}
            className="mt-3 w-full flex items-center justify-center gap-2 px-3 py-1.5 rounded-lg border border-[#E5E7EB] bg-white text-[#374151] hover:bg-[#F1F5F9] font-medium"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 lg:ml-[260px] flex flex-col min-w-0">
        <header className="h-16 bg-white border-b border-[#E5E7EB] px-4 lg:px-8 flex items-center justify-between sticky top-0 z-30 no-print">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="lg:hidden p-2 rounded-lg border border-[#E5E7EB] text-[#374151]"
              aria-label="Open menu"
            >
              <Menu className="w-4 h-4" />
            </button>
            <div className="text-xs text-[#6B7280] flex items-center gap-2 whitespace-nowrap">
              <span>Home</span>
              <span>/</span>
              <span className="font-semibold text-[#111827] capitalize">{activePage}</span>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {isAdmin && (
              <button
                type="button"
                onClick={() => {
                  setActivePage('employees');
                  setEmployeeSubView('create');
                  setCreatedCredentials(null);
                  setCopiedCredentials(false);
                  setShowCreatedPassword(true);
                  loadNextEmployeeId();
                }}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-xs font-semibold text-white whitespace-nowrap shrink-0 transition-colors"
              >
                <UserPlus className="w-3.5 h-3.5" />
                <span>Create Employee Account</span>
              </button>
            )}
            <button
              type="button"
              onClick={() => {
                setActivePage('settings');
                setCreatedCredentials(null);
              }}
              className="px-3 py-1.5 rounded-lg border border-[#E5E7EB] bg-white text-xs font-medium text-[#374151] hover:bg-[#F1F5F9] whitespace-nowrap shrink-0"
            >
              Account Settings
            </button>
          </div>
        </header>

        <main className="p-4 lg:p-8 flex-1 max-w-7xl w-full mx-auto">
          {banner && (
            <div
              className={`mb-5 rounded-xl px-4 py-3 text-sm border ${
                banner.isError
                  ? 'bg-[#FEF2F2] border-[#FECACA] text-[#B91C1C]'
                  : 'bg-[#F0FDF4] border-[#BBF7D0] text-[#15803D]'
              }`}
            >
              {banner.text}
            </div>
          )}

          {/* DASHBOARD */}
          {activePage === 'dashboard' && !dashboard && (
            <div className="bg-white border border-[#E5E7EB] rounded-xl p-8 text-center text-sm text-[#6B7280] shadow-xs">
              Loading organization and attendance workspace...
            </div>
          )}

          {activePage === 'dashboard' && dashboard && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h1 className="text-xl font-bold text-[#111827]">
                    {isManagement ? 'Organization Attendance Dashboard' : `Welcome back, ${currentUser.first_name || currentUser.email}`}
                  </h1>
                  <p className="text-sm text-[#6B7280] mt-0.5">
                    {dashboard.today} · {currentEmployee?.designation || currentUser.role_display}
                    {dashboard.management?.is_holiday_today ? ' · Company Holiday' : ''}
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  {currentEmployee && (
                    <>
                      {!dashboard.personal?.today_record?.check_in_time ? (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await apiRequest('/api/v1/attendance/api/check-in/', { method: 'POST', body: '{}' });
                              notify('Checked in successfully.');
                              loadWorkspaceData();
                            } catch (err) {
                              notify((err as Error).message, true);
                            }
                          }}
                          className="px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold whitespace-nowrap transition-colors"
                        >
                          Check In
                        </button>
                      ) : !dashboard.personal?.today_record?.check_out_time ? (
                        <button
                          type="button"
                          onClick={async () => {
                            try {
                              await apiRequest('/api/v1/attendance/api/check-out/', { method: 'POST', body: '{}' });
                              notify('Checked out successfully. Work hours calculated.');
                              loadWorkspaceData();
                            } catch (err) {
                              notify((err as Error).message, true);
                            }
                          }}
                          className="px-4 py-2 rounded-lg bg-[#111827] hover:bg-[#1F2937] text-white text-sm font-semibold whitespace-nowrap transition-colors"
                        >
                          Check Out
                        </button>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => setActivePage('qr')}
                        className="px-4 py-2 rounded-lg border border-[#E5E7EB] bg-white hover:bg-[#F1F5F9] text-[#374151] text-sm font-medium whitespace-nowrap"
                      >
                        QR Pass
                      </button>
                    </>
                  )}
                </div>
              </div>

              {dashboard.management ? (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">Total Active</div>
                        <div className="text-2xl font-bold text-[#111827] tabular-nums mt-1">{dashboard.management.total_employees}</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#EFF6FF] text-[#2563EB] flex items-center justify-center shrink-0">
                        <Users className="w-4 h-4" />
                      </span>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">Present Today</div>
                        <div className="text-2xl font-bold text-[#15803D] tabular-nums mt-1">{dashboard.management.present_today}</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#F0FDF4] text-[#15803D] flex items-center justify-center shrink-0">
                        <CheckCircle2 className="w-4 h-4" />
                      </span>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">Absent Today</div>
                        <div className="text-2xl font-bold text-[#B91C1C] tabular-nums mt-1">{dashboard.management.absent_today}</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#FEF2F2] text-[#B91C1C] flex items-center justify-center shrink-0">
                        <X className="w-4 h-4" />
                      </span>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">Late Arrivals</div>
                        <div className="text-2xl font-bold text-[#B45309] tabular-nums mt-1">{dashboard.management.late_today}</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#FFFBEB] text-[#B45309] flex items-center justify-center shrink-0">
                        <Clock className="w-4 h-4" />
                      </span>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">On Leave</div>
                        <div className="text-2xl font-bold text-[#2563EB] tabular-nums mt-1">{dashboard.management.on_leave_today}</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#EFF6FF] text-[#2563EB] flex items-center justify-center shrink-0">
                        <CalendarMinus className="w-4 h-4" />
                      </span>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs flex items-start justify-between gap-2">
                      <div>
                        <div className="text-xs font-medium text-[#6B7280]">Attendance Rate</div>
                        <div className="text-2xl font-bold text-[#111827] tabular-nums mt-1">{dashboard.management.attendance_percentage}%</div>
                      </div>
                      <span className="w-8 h-8 rounded-lg bg-[#EFF6FF] text-[#2563EB] flex items-center justify-center shrink-0">
                        <BarChart3 className="w-4 h-4" />
                      </span>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                    <div className="lg:col-span-7 bg-white border border-[#E5E7EB] rounded-xl p-5 shadow-xs">
                      <h2 className="text-sm font-semibold text-[#111827] mb-3">Weekly Attendance Trend</h2>
                      <AttendanceChart
                        labels={dashboard.management.chart_payload.weekly_labels}
                        datasets={[
                          { label: 'On Time', data: dashboard.management.chart_payload.weekly_present, backgroundColor: '#2563EB' },
                          { label: 'Late', data: dashboard.management.chart_payload.weekly_late, backgroundColor: '#D97706' },
                        ]}
                      />
                    </div>
                    <div className="lg:col-span-5 bg-white border border-[#E5E7EB] rounded-xl p-5 shadow-xs">
                      <h2 className="text-sm font-semibold text-[#111827] mb-3">Department Attendance Rate (%)</h2>
                      <AttendanceChart
                        horizontal
                        maxValue={100}
                        labels={dashboard.management.chart_payload.dept_labels}
                        datasets={[
                          { label: 'Attendance %', data: dashboard.management.chart_payload.dept_rates, backgroundColor: '#2563EB' },
                        ]}
                      />
                    </div>
                  </div>

                  <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
                    <div className="lg:col-span-7 bg-white border border-[#E5E7EB] rounded-xl overflow-hidden shadow-xs">
                      <div className="px-5 py-3.5 border-b border-[#E5E7EB] flex items-center justify-between">
                        <h2 className="text-sm font-semibold text-[#111827]">Department Breakdown Today</h2>
                        <span className="text-xs text-[#6B7280] tabular-nums">
                          Active Departments: {dashboard.management.dept_stats.length}
                        </span>
                      </div>
                      <div className="overflow-x-auto">
                        <table className="w-full text-sm">
                          <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                            <tr>
                              <th className="text-left px-5 py-2.5 font-semibold">Department</th>
                              <th className="text-right px-5 py-2.5 font-semibold">Active</th>
                              <th className="text-right px-5 py-2.5 font-semibold">Present</th>
                              <th className="text-right px-5 py-2.5 font-semibold">Late</th>
                              <th className="text-right px-5 py-2.5 font-semibold">On Leave</th>
                              <th className="text-right px-5 py-2.5 font-semibold">Rate</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#F1F5F9]">
                            {dashboard.management.dept_stats.length === 0 ? (
                              <tr>
                                <td colSpan={6} className="px-5 py-6 text-center text-[#6B7280] text-xs">
                                  No departments created yet. Add a department to start tracking breakdown metrics.
                                </td>
                              </tr>
                            ) : (
                              dashboard.management.dept_stats.map((d) => (
                                <tr key={d.id} className="hover:bg-[#F9FAFB]">
                                  <td className="px-5 py-3 font-medium text-[#111827]">
                                    {d.name} · <span className="text-[#6B7280] tabular-nums">{d.code}</span>
                                  </td>
                                  <td className="px-5 py-3 text-right tabular-nums">{d.total}</td>
                                  <td className="px-5 py-3 text-right tabular-nums">{d.present}</td>
                                  <td className="px-5 py-3 text-right tabular-nums">{d.late}</td>
                                  <td className="px-5 py-3 text-right tabular-nums">{d.on_leave}</td>
                                  <td className="px-5 py-3 text-right tabular-nums font-semibold text-[#111827]">{d.percentage}%</td>
                                </tr>
                              ))
                            )}
                          </tbody>
                        </table>
                      </div>
                    </div>

                    <div className="lg:col-span-5 bg-white border border-[#E5E7EB] rounded-xl overflow-hidden shadow-xs flex flex-col">
                      <div className="px-5 py-3.5 border-b border-[#E5E7EB] flex items-center justify-between">
                        <h2 className="text-sm font-semibold text-[#111827]">
                          Pending Leave Approvals ({dashboard.management.pending_leave_count})
                        </h2>
                        <button
                          type="button"
                          onClick={() => setActivePage('leaves')}
                          className="text-xs font-semibold text-[#2563EB] hover:text-[#1D4ED8]"
                        >
                          Open Queue
                        </button>
                      </div>
                      <div className="divide-y divide-[#F1F5F9] flex-1">
                        {dashboard.management.pending_leaves.length === 0 ? (
                          <div className="px-5 py-8 text-center text-xs text-[#6B7280]">
                            No pending leave requests awaiting review.
                          </div>
                        ) : (
                          dashboard.management.pending_leaves.slice(0, 5).map((req) => (
                            <div key={req.id} className="px-5 py-3 flex items-center justify-between gap-3">
                              <div className="min-w-0">
                                <div className="text-sm font-medium text-[#111827] truncate">
                                  {req.employee_name} · <span className="text-xs text-[#6B7280] tabular-nums">{req.employee_code}</span>
                                </div>
                                <div className="text-xs text-[#4B5563] tabular-nums mt-0.5">
                                  {req.leave_type_name} · {req.start_date} to {req.end_date} ({req.total_days}d)
                                </div>
                              </div>
                              <button
                                type="button"
                                onClick={() => setActivePage('leaves')}
                                className="px-2.5 py-1 rounded-md border border-[#E5E7EB] bg-[#F9FAFB] hover:bg-[#F1F5F9] text-xs font-medium text-[#374151] shrink-0"
                              >
                                Review
                              </button>
                            </div>
                          ))
                        )}
                      </div>
                    </div>
                  </div>
                </>
              ) : (
                <>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Today's Status</div>
                      <div className={`text-lg font-bold mt-1 ${STATUS_STYLES[dashboard.personal?.today_record?.status || ''] || 'text-[#111827]'}`}>
                        {dashboard.personal?.today_record?.status_display || 'Not Checked In'}
                      </div>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">In / Out</div>
                      <div className="text-lg font-bold text-[#111827] tabular-nums mt-1">
                        {formatTime(dashboard.personal?.today_record?.check_in_time || null)} /{' '}
                        {formatTime(dashboard.personal?.today_record?.check_out_time || null)}
                      </div>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Assigned Shift</div>
                      <div className="text-sm font-bold text-[#111827] mt-1">
                        {dashboard.personal?.assigned_shift?.name || 'Unassigned'}
                      </div>
                      {dashboard.personal?.assigned_shift && (
                        <div className="text-xs text-[#6B7280] tabular-nums mt-0.5">
                          {dashboard.personal.assigned_shift.start_time.slice(0, 5)} -{' '}
                          {dashboard.personal.assigned_shift.end_time.slice(0, 5)}
                        </div>
                      )}
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Pending Leave Requests</div>
                      <div className="text-lg font-bold text-[#111827] tabular-nums mt-1">
                        {dashboard.personal?.pending_leaves.length ?? 0}
                      </div>
                    </div>
                  </div>

                  <div className="bg-white border border-[#E5E7EB] rounded-xl overflow-hidden shadow-xs">
                    <div className="px-5 py-3.5 border-b border-[#E5E7EB]">
                      <h2 className="text-sm font-semibold text-[#111827]">My Recent Attendance</h2>
                    </div>
                    <div className="overflow-x-auto">
                      <table className="w-full text-sm">
                        <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                          <tr>
                            <th className="text-left px-5 py-2.5 font-semibold">Date</th>
                            <th className="text-left px-5 py-2.5 font-semibold">In</th>
                            <th className="text-left px-5 py-2.5 font-semibold">Out</th>
                            <th className="text-left px-5 py-2.5 font-semibold">Status</th>
                            <th className="text-right px-5 py-2.5 font-semibold">Hours</th>
                            <th className="text-right px-5 py-2.5 font-semibold">Overtime</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#F1F5F9]">
                          {(!dashboard.personal || dashboard.personal.recent_attendance.length === 0) ? (
                            <tr>
                              <td colSpan={6} className="px-5 py-6 text-center text-[#6B7280] text-xs">
                                No attendance records yet.
                              </td>
                            </tr>
                          ) : (
                            dashboard.personal.recent_attendance.map((rec) => (
                              <tr key={rec.id} className="hover:bg-[#F9FAFB]">
                                <td className="px-5 py-3 tabular-nums">{rec.attendance_date}</td>
                                <td className="px-5 py-3 tabular-nums">{formatTime(rec.check_in_time)}</td>
                                <td className="px-5 py-3 tabular-nums">{formatTime(rec.check_out_time)}</td>
                                <td className={`px-5 py-3 font-semibold text-xs ${STATUS_STYLES[rec.status] || ''}`}>{rec.status}</td>
                                <td className="px-5 py-3 text-right tabular-nums">{Number(rec.total_work_hours || 0).toFixed(2)}</td>
                                <td className="px-5 py-3 text-right tabular-nums">{Number(rec.overtime_hours || 0).toFixed(2)}</td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                </>
              )}
            </div>
          )}

          {/* EMPLOYEES (Admin-Only Creation + HR Roster Access) */}
          {activePage === 'employees' && isManagement && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h1 className="text-xl font-bold text-[#111827]">Employee Directory</h1>
                  <p className="text-sm text-[#6B7280] mt-0.5">
                    {isAdmin
                      ? 'Create employee accounts with auto-generated MW-EMP-XXXX IDs, manage roles, and deactivate records safely.'
                      : 'View employee profiles and update authorized employment details.'}
                  </p>
                </div>
                {isAdmin && (
                  <div className="flex items-center gap-2">
                    {employeeSubView !== 'list' && (
                      <button
                        type="button"
                        onClick={() => {
                          setEmployeeSubView('list');
                          setCreatedCredentials(null);
                        }}
                        className="px-3.5 py-2 rounded-lg border border-[#E5E7EB] bg-white hover:bg-[#F1F5F9] text-sm font-medium text-[#374151]"
                      >
                        Back to Employee List
                      </button>
                    )}
                    {employeeSubView !== 'create' && (
                      <button
                        type="button"
                        onClick={() => {
                          setEmployeeSubView('create');
                          setCreatedCredentials(null);
                          loadNextEmployeeId();
                        }}
                        className="flex items-center gap-2 px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                      >
                        <UserPlus className="w-4 h-4" />
                        <span>Create Employee Account</span>
                      </button>
                    )}
                  </div>
                )}
              </div>

              {/* ADMIN-ONLY: ONE-TIME CREDENTIALS CONFIRMATION */}
              {isAdmin && employeeSubView === 'created' && createdCredentials && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl p-6 max-w-2xl space-y-5 shadow-xs">
                  <div className="flex items-start gap-3 pb-4 border-b border-[#E5E7EB]">
                    <div className="w-9 h-9 rounded-lg bg-[#F0FDF4] border border-[#BBF7D0] flex items-center justify-center text-[#15803D] shrink-0">
                      <CheckCircle2 className="w-5 h-5" />
                    </div>
                    <div>
                      <div className="text-xs font-semibold text-[#15803D]">
                        Employee Account Provisioned
                      </div>
                      <h2 className="text-lg font-bold text-[#111827] mt-0.5">
                        One-Time Onboarding Credentials
                      </h2>
                      <p className="text-xs text-[#4B5563] mt-1">
                        Deliver these login credentials securely to the employee. The initial password is hashed in MySQL by Django and cannot be viewed again once you leave or close this view.
                      </p>
                    </div>
                  </div>

                  <div className="bg-[#F9FAFB] border border-[#E5E7EB] rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 gap-4 text-sm">
                    <div>
                      <div className="text-xs text-[#6B7280]">Employee ID (Auto-Generated)</div>
                      <div className="font-bold text-[#111827] tabular-nums mt-0.5">{createdCredentials.employee_id}</div>
                    </div>
                    <div>
                      <div className="text-xs text-[#6B7280]">Assigned Role</div>
                      <div className="font-semibold text-[#111827] mt-0.5">{createdCredentials.role}</div>
                    </div>
                    <div>
                      <div className="text-xs text-[#6B7280]">Login Email</div>
                      <div className="font-semibold text-[#111827] mt-0.5 break-all">{createdCredentials.email}</div>
                    </div>
                    <div>
                      <div className="text-xs text-[#6B7280]">Temporary Initial Password</div>
                      <div className="flex items-center gap-2 mt-0.5">
                        <span className="font-mono font-bold text-[#2563EB] break-all">
                          {showCreatedPassword ? createdCredentials.initial_password : '••••••••••••'}
                        </span>
                        <button
                          type="button"
                          onClick={() => setShowCreatedPassword((v) => !v)}
                          className="p-1 rounded border border-[#E5E7EB] bg-white hover:bg-[#F1F5F9] text-[#4B5563]"
                          aria-label={showCreatedPassword ? 'Hide password' : 'Show password'}
                        >
                          {showCreatedPassword ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                        </button>
                      </div>
                    </div>
                  </div>

                  <div className="text-xs text-[#92400E] bg-[#FFFBEB] border border-[#FDE68A] rounded-lg px-3.5 py-2.5">
                    Security notice: The user is required to replace this temporary initial password immediately on first sign-in before accessing attendance, QR, or leave tools.
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => {
                        const txt = `Meridian Workforce Account\nEmployee ID: ${createdCredentials.employee_id}\nLogin Email: ${createdCredentials.email}\nInitial Password: ${createdCredentials.initial_password}\nNote: You must change this password on first login.`;
                        navigator.clipboard?.writeText(txt);
                        setCopiedCredentials(true);
                        window.setTimeout(() => setCopiedCredentials(false), 3000);
                      }}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#111827] hover:bg-[#1F2937] text-white text-sm font-semibold"
                    >
                      {copiedCredentials ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                      <span>{copiedCredentials ? 'Copied Credentials' : 'Copy Credentials'}</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setCreatedCredentials(null);
                        setCopiedCredentials(false);
                        setShowCreatedPassword(true);
                        setEmployeeSubView('create');
                        loadNextEmployeeId();
                      }}
                      className="flex items-center gap-1.5 px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                    >
                      <Plus className="w-4 h-4" />
                      <span>Create Another Employee</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setCreatedCredentials(null);
                        setCopiedCredentials(false);
                        setShowCreatedPassword(true);
                        setEmployeeSubView('list');
                      }}
                      className="px-4 py-2 rounded-lg border border-[#E5E7EB] bg-white hover:bg-[#F1F5F9] text-[#374151] text-sm font-medium"
                    >
                      Done · Back to Employee List
                    </button>
                  </div>
                </div>
              )}

              {/* ADMIN-ONLY: CREATE EMPLOYEE ACCOUNT FORM */}
              {isAdmin && employeeSubView === 'create' && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl p-6 shadow-xs">
                  <div className="mb-4">
                    <h2 className="text-base font-bold text-[#111827]">Create Employee Account</h2>
                    <p className="text-xs text-[#6B7280] mt-0.5">
                      Creates an employee profile and login account in one transaction. Employee ID is auto-assigned sequentially by Django.
                    </p>
                  </div>

                  {departments.length === 0 ? (
                    <div className="rounded-lg bg-[#FFFBEB] border border-[#FDE68A] p-4 text-sm text-[#92400E]">
                      Create at least one Department first before onboarding employees.
                    </div>
                  ) : (
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          const created = await apiRequest<CreateEmployeeResponse>('/api/v1/employees/api/', {
                            method: 'POST',
                            body: JSON.stringify({
                              ...newEmp,
                              department: Number(newEmp.department),
                            }),
                          });
                          setCreatedCredentials(created.one_time_credentials);
                          setCopiedCredentials(false);
                          setShowCreatedPassword(true);
                          setEmployeeSubView('created');
                          setNewEmp({
                            first_name: '',
                            last_name: '',
                            email: '',
                            password: '',
                            phone_number: '',
                            department: String(departments[0]?.id || ''),
                            designation: '',
                            date_of_joining: new Date().toISOString().slice(0, 10),
                            employment_status: 'ACTIVE',
                            assigned_role: 'EMPLOYEE',
                            address: '',
                            emergency_contact: '',
                          });
                          loadWorkspaceData();
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="grid grid-cols-1 md:grid-cols-3 gap-4"
                    >
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">
                          Employee ID (Auto-Generated)
                        </label>
                        <input
                          readOnly
                          value={nextEmployeeId}
                          className="w-full rounded-md border border-[#E5E7EB] bg-slate-50 px-3 py-2 text-sm font-bold tabular-nums text-slate-700"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">First Name *</label>
                        <input
                          required
                          value={newEmp.first_name}
                          onChange={(e) => setNewEmp({ ...newEmp, first_name: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Last Name *</label>
                        <input
                          required
                          value={newEmp.last_name}
                          onChange={(e) => setNewEmp({ ...newEmp, last_name: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Login Email Address *</label>
                        <input
                          type="email"
                          required
                          placeholder="employee@company.com"
                          value={newEmp.email}
                          onChange={(e) => setNewEmp({ ...newEmp, email: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Initial Password *</label>
                        <input
                          type="password"
                          required
                          minLength={8}
                          placeholder="Min 8 chars, mixed characters"
                          value={newEmp.password}
                          onChange={(e) => setNewEmp({ ...newEmp, password: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Phone Number</label>
                        <input
                          value={newEmp.phone_number}
                          onChange={(e) => setNewEmp({ ...newEmp, phone_number: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Department *</label>
                        <select
                          required
                          value={newEmp.department}
                          onChange={(e) => setNewEmp({ ...newEmp, department: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                        >
                          {departments.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.name} ({d.code})
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Designation *</label>
                        <input
                          required
                          placeholder="e.g. Software Engineer"
                          value={newEmp.designation}
                          onChange={(e) => setNewEmp({ ...newEmp, designation: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Date of Joining *</label>
                        <input
                          type="date"
                          required
                          value={newEmp.date_of_joining}
                          onChange={(e) => setNewEmp({ ...newEmp, date_of_joining: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Employment Status</label>
                        <select
                          value={newEmp.employment_status}
                          onChange={(e) => setNewEmp({ ...newEmp, employment_status: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                        >
                          <option value="ACTIVE">Active</option>
                          <option value="ON_LEAVE">On Leave</option>
                          <option value="SUSPENDED">Suspended</option>
                          <option value="INACTIVE">Inactive</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Account Role</label>
                        <select
                          value={newEmp.assigned_role}
                          onChange={(e) => setNewEmp({ ...newEmp, assigned_role: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                        >
                          <option value="EMPLOYEE">Employee</option>
                          <option value="HR_MANAGER">HR Manager</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Emergency Contact</label>
                        <input
                          value={newEmp.emergency_contact}
                          onChange={(e) => setNewEmp({ ...newEmp, emergency_contact: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="md:col-span-3">
                        <label className="block text-xs font-semibold text-slate-700 mb-1">Address</label>
                        <input
                          value={newEmp.address}
                          onChange={(e) => setNewEmp({ ...newEmp, address: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="md:col-span-3 flex items-center gap-3 pt-2">
                        <button
                          type="submit"
                          className="px-5 py-2.5 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                        >
                          Create Employee Account
                        </button>
                        <button
                          type="button"
                          onClick={() => setEmployeeSubView('list')}
                          className="px-4 py-2.5 rounded-lg border border-[#E5E7EB] text-[#374151] hover:bg-[#F9FAFB] text-sm font-medium"
                        >
                          Cancel
                        </button>
                      </div>
                    </form>
                  )}
                </div>
              )}

              {/* EMPLOYEE DIRECTORY TABLE */}
              {employeeSubView === 'list' && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl overflow-hidden shadow-xs">
                  <div className="p-4 border-b border-[#E5E7EB] flex flex-wrap gap-3">
                    <input
                      placeholder="Search ID, name, email, designation..."
                      value={empSearch}
                      onChange={(e) => setEmpSearch(e.target.value)}
                      className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm flex-1 min-w-[200px]"
                    />
                    <select
                      value={empDeptFilter}
                      onChange={(e) => setEmpDeptFilter(e.target.value)}
                      className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm bg-white"
                    >
                      <option value="">All Departments</option>
                      {departments.map((d) => (
                        <option key={d.id} value={d.id}>
                          {d.name}
                        </option>
                      ))}
                    </select>
                    <select
                      value={empStatusFilter}
                      onChange={(e) => setEmpStatusFilter(e.target.value)}
                      className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm bg-white"
                    >
                      <option value="">All Statuses</option>
                      <option value="ACTIVE">Active</option>
                      <option value="ON_LEAVE">On Leave</option>
                      <option value="SUSPENDED">Suspended</option>
                      <option value="INACTIVE">Inactive</option>
                      <option value="TERMINATED">Terminated</option>
                    </select>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                        <tr>
                          <th className="text-left px-5 py-2.5 font-semibold">Employee ID</th>
                          <th className="text-left px-5 py-2.5 font-semibold">Employee</th>
                          <th className="text-left px-5 py-2.5 font-semibold">Department</th>
                          <th className="text-left px-5 py-2.5 font-semibold">Designation</th>
                          <th className="text-left px-5 py-2.5 font-semibold">Role</th>
                          <th className="text-left px-5 py-2.5 font-semibold">Status</th>
                          <th className="text-right px-5 py-2.5 font-semibold">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {filteredEmployees.length === 0 ? (
                          <tr>
                            <td colSpan={7} className="px-5 py-8 text-center text-slate-500 text-xs">
                              No employees found matching current filters.
                            </td>
                          </tr>
                        ) : (
                          filteredEmployees.map((emp) => (
                            <tr key={emp.id} className="hover:bg-slate-50">
                              <td className="px-5 py-3 tabular-nums font-bold text-[#111827]">{emp.employee_id}</td>
                              <td className="px-5 py-3">
                                <div className="font-medium text-[#111827]">{emp.full_name}</div>
                                <div className="text-xs text-slate-500">{emp.email}</div>
                              </td>
                              <td className="px-5 py-3">{emp.department_name}</td>
                              <td className="px-5 py-3">{emp.designation}</td>
                              <td className="px-5 py-3 text-xs">{emp.assigned_role}</td>
                              <td className={`px-5 py-3 text-xs font-semibold ${STATUS_STYLES[emp.employment_status] || ''}`}>
                                {emp.employment_status}
                              </td>
                              <td className="px-5 py-3 text-right space-x-2">
                                <button
                                  type="button"
                                  onClick={() => setEditingEmployee(emp)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-[#E5E7EB] text-slate-700 hover:bg-slate-100 text-xs font-medium"
                                >
                                  <Pencil className="w-3 h-3" />
                                  <span>Edit</span>
                                </button>
                                {isAdmin && emp.employment_status !== 'INACTIVE' && emp.id !== currentEmployee?.id && (
                                  <button
                                    type="button"
                                    onClick={async () => {
                                      try {
                                        await apiRequest(`/api/v1/employees/api/${emp.id}/deactivate/`, { method: 'POST', body: '{}' });
                                        notify(`${emp.full_name} deactivated (historical attendance preserved).`);
                                        loadWorkspaceData();
                                      } catch (err) {
                                        notify((err as Error).message, true);
                                      }
                                    }}
                                    className="px-2.5 py-1 rounded border border-rose-200 text-rose-700 hover:bg-rose-50 text-xs font-medium"
                                  >
                                    Deactivate
                                  </button>
                                )}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              )}

              {/* EDIT EMPLOYEE MODAL */}
              {editingEmployee && (
                <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
                  <div className="bg-white border border-[#E5E7EB] rounded-xl w-full max-w-lg p-6 space-y-4">
                    <div className="flex items-center justify-between">
                      <h3 className="text-base font-bold text-[#111827]">
                        Edit Employee · {editingEmployee.employee_id}
                      </h3>
                      <button type="button" onClick={() => setEditingEmployee(null)} className="text-slate-400 hover:text-slate-600">
                        <X className="w-4 h-4" />
                      </button>
                    </div>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          const payload: Record<string, unknown> = {
                            first_name: editingEmployee.first_name,
                            last_name: editingEmployee.last_name,
                            email: editingEmployee.email,
                            phone_number: editingEmployee.phone_number,
                            department: editingEmployee.department,
                            designation: editingEmployee.designation,
                            employment_status: editingEmployee.employment_status,
                            emergency_contact: editingEmployee.emergency_contact,
                            address: editingEmployee.address,
                          };
                          if (isAdmin) {
                            payload.assigned_role = editingEmployee.assigned_role;
                          }
                          await apiRequest(`/api/v1/employees/api/${editingEmployee.id}/`, {
                            method: 'PATCH',
                            body: JSON.stringify(payload),
                          });
                          setEditingEmployee(null);
                          notify('Employee record updated.');
                          loadWorkspaceData();
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="grid grid-cols-2 gap-3"
                    >
                      <div>
                        <label className="block text-xs font-semibold mb-1">First Name</label>
                        <input
                          required
                          value={editingEmployee.first_name}
                          onChange={(e) => setEditingEmployee({ ...editingEmployee, first_name: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold mb-1">Last Name</label>
                        <input
                          required
                          value={editingEmployee.last_name}
                          onChange={(e) => setEditingEmployee({ ...editingEmployee, last_name: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div className="col-span-2">
                        <label className="block text-xs font-semibold mb-1">Email</label>
                        <input
                          type="email"
                          required
                          value={editingEmployee.email}
                          onChange={(e) => setEditingEmployee({ ...editingEmployee, email: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold mb-1">Department</label>
                        <select
                          value={editingEmployee.department}
                          onChange={(e) => setEditingEmployee({ ...editingEmployee, department: Number(e.target.value) })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                        >
                          {departments.map((d) => (
                            <option key={d.id} value={d.id}>
                              {d.name}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold mb-1">Designation</label>
                        <input
                          required
                          value={editingEmployee.designation}
                          onChange={(e) => setEditingEmployee({ ...editingEmployee, designation: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold mb-1">Status</label>
                        <select
                          value={editingEmployee.employment_status}
                          onChange={(e) =>
                            setEditingEmployee({
                              ...editingEmployee,
                              employment_status: e.target.value as Employee['employment_status'],
                            })
                          }
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                        >
                          <option value="ACTIVE">Active</option>
                          <option value="ON_LEAVE">On Leave</option>
                          <option value="SUSPENDED">Suspended</option>
                          <option value="INACTIVE">Inactive</option>
                          <option value="TERMINATED">Terminated</option>
                        </select>
                      </div>
                      <div>
                        <label className="block text-xs font-semibold mb-1">Role</label>
                        <select
                          disabled={!isAdmin}
                          value={editingEmployee.assigned_role}
                          onChange={(e) =>
                            setEditingEmployee({
                              ...editingEmployee,
                              assigned_role: e.target.value as Employee['assigned_role'],
                            })
                          }
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white disabled:bg-slate-100"
                        >
                          <option value="EMPLOYEE">Employee</option>
                          <option value="HR_MANAGER">HR Manager</option>
                        </select>
                      </div>
                      <div className="col-span-2 flex justify-end gap-2 pt-2">
                        <button type="button" onClick={() => setEditingEmployee(null)} className="px-3 py-1.5 rounded-md border border-[#E5E7EB] text-sm">
                          Cancel
                        </button>
                        <button type="submit" className="px-4 py-1.5 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold">
                          Save Changes
                        </button>
                      </div>
                    </form>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* DEPARTMENTS */}
          {activePage === 'departments' && isManagement && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Department Management</h1>
                <p className="text-sm text-slate-500 mt-0.5">Manage organizational departments, unique codes, and active employee counts.</p>
              </div>
              {isAdmin && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                  <h2 className="text-sm font-semibold text-[#111827] mb-3">
                    {newDept.id ? 'Edit Department' : 'Create Department'}
                  </h2>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        if (newDept.id) {
                          await apiRequest(`/api/v1/departments/api/${newDept.id}/`, {
                            method: 'PATCH',
                            body: JSON.stringify({ name: newDept.name, code: newDept.code, description: newDept.description }),
                          });
                          notify('Department updated.');
                        } else {
                          await apiRequest('/api/v1/departments/api/', {
                            method: 'POST',
                            body: JSON.stringify({ name: newDept.name, code: newDept.code, description: newDept.description }),
                          });
                          notify('Department created.');
                        }
                        setNewDept({ id: null, name: '', code: '', description: '' });
                        loadWorkspaceData();
                      } catch (err) {
                        notify((err as Error).message, true);
                      }
                    }}
                    className="grid grid-cols-1 md:grid-cols-4 gap-3"
                  >
                    <input
                      required
                      placeholder="Department Name"
                      value={newDept.name}
                      onChange={(e) => setNewDept({ ...newDept, name: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      required
                      placeholder="Code (e.g. ENG)"
                      value={newDept.code}
                      onChange={(e) => setNewDept({ ...newDept, code: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm uppercase"
                    />
                    <input
                      placeholder="Description"
                      value={newDept.description}
                      onChange={(e) => setNewDept({ ...newDept, description: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <div className="flex gap-2">
                      <button type="submit" className="flex-1 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold px-4 py-2">
                        {newDept.id ? 'Save' : 'Create Department'}
                      </button>
                      {newDept.id && (
                        <button
                          type="button"
                          onClick={() => setNewDept({ id: null, name: '', code: '', description: '' })}
                          className="rounded-md border border-[#E5E7EB] px-3 py-2 text-sm"
                        >
                          Cancel
                        </button>
                      )}
                    </div>
                  </form>
                </div>
              )}
              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                    <tr>
                      <th className="text-left px-5 py-2.5 font-semibold">Code</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Department</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Description</th>
                      <th className="text-right px-5 py-2.5 font-semibold">Employees</th>
                      {isAdmin && <th className="text-right px-5 py-2.5 font-semibold">Action</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {departments.length === 0 ? (
                      <tr>
                        <td colSpan={isAdmin ? 5 : 4} className="px-5 py-6 text-center text-[#64748B] text-xs">
                          No departments created yet.
                        </td>
                      </tr>
                    ) : (
                      departments.map((d) => (
                        <tr key={d.id} className="hover:bg-slate-50">
                          <td className="px-5 py-3 tabular-nums font-bold">{d.code}</td>
                          <td className="px-5 py-3 font-medium text-[#111827]">{d.name}</td>
                          <td className="px-5 py-3 text-slate-600">{d.description || '-'}</td>
                          <td className="px-5 py-3 text-right tabular-nums">{d.employee_count}</td>
                          {isAdmin && (
                            <td className="px-5 py-3 text-right">
                              <button
                                type="button"
                                onClick={() => setNewDept({ id: d.id, name: d.name, code: d.code, description: d.description })}
                                className="px-2.5 py-1 rounded border border-[#E5E7EB] text-xs font-medium hover:bg-slate-100"
                              >
                                Edit
                              </button>
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* SHIFTS */}
          {activePage === 'shifts' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Work Shifts & Assignments</h1>
                <p className="text-sm text-slate-500 mt-0.5">Supports overnight shifts and prevents overlapping active shift assignments.</p>
              </div>
              {isAdmin && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                  <h2 className="text-sm font-semibold text-[#111827] mb-3">
                    {newShift.id ? 'Edit Shift' : 'Create Shift'}
                  </h2>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      const body = {
                        name: newShift.name,
                        start_time: newShift.start_time,
                        end_time: newShift.end_time,
                        break_duration_minutes: Number(newShift.break_duration_minutes),
                        grace_period_minutes: Number(newShift.grace_period_minutes),
                        is_active: true,
                      };
                      try {
                        if (newShift.id) {
                          await apiRequest(`/api/v1/shifts/api/${newShift.id}/`, { method: 'PATCH', body: JSON.stringify(body) });
                          notify('Shift updated.');
                        } else {
                          await apiRequest('/api/v1/shifts/api/', { method: 'POST', body: JSON.stringify(body) });
                          notify('Shift created.');
                        }
                        setNewShift({ id: null, name: '', start_time: '09:00', end_time: '18:00', break_duration_minutes: '60', grace_period_minutes: '15' });
                        loadWorkspaceData();
                      } catch (err) {
                        notify((err as Error).message, true);
                      }
                    }}
                    className="grid grid-cols-2 md:grid-cols-7 gap-3"
                  >
                    <input
                      required
                      placeholder="Shift Name"
                      value={newShift.name}
                      onChange={(e) => setNewShift({ ...newShift, name: e.target.value })}
                      className="col-span-2 rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="time"
                      required
                      value={newShift.start_time}
                      onChange={(e) => setNewShift({ ...newShift, start_time: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="time"
                      required
                      value={newShift.end_time}
                      onChange={(e) => setNewShift({ ...newShift, end_time: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="number"
                      min="0"
                      placeholder="Break (m)"
                      value={newShift.break_duration_minutes}
                      onChange={(e) => setNewShift({ ...newShift, break_duration_minutes: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="number"
                      min="0"
                      placeholder="Grace (m)"
                      value={newShift.grace_period_minutes}
                      onChange={(e) => setNewShift({ ...newShift, grace_period_minutes: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold px-4 py-2">
                      {newShift.id ? 'Save' : 'Add Shift'}
                    </button>
                  </form>
                </div>
              )}

              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                    <tr>
                      <th className="text-left px-5 py-2.5 font-semibold">Shift Name</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Window</th>
                      <th className="text-right px-5 py-2.5 font-semibold">Break</th>
                      <th className="text-right px-5 py-2.5 font-semibold">Grace</th>
                      <th className="text-right px-5 py-2.5 font-semibold">Net Hours</th>
                      {isAdmin && <th className="text-right px-5 py-2.5 font-semibold">Action</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {shifts.length === 0 ? (
                      <tr>
                        <td colSpan={isAdmin ? 6 : 5} className="px-5 py-6 text-center text-[#64748B] text-xs">
                          No shifts configured yet.
                        </td>
                      </tr>
                    ) : (
                      shifts.map((s) => (
                        <tr key={s.id}>
                          <td className="px-5 py-3 font-medium text-[#111827]">
                            {s.name} {s.is_overnight ? <span className="text-xs text-blue-700">(Overnight)</span> : null}
                          </td>
                          <td className="px-5 py-3 tabular-nums">
                            {s.start_time.slice(0, 5)} - {s.end_time.slice(0, 5)}
                          </td>
                          <td className="px-5 py-3 text-right tabular-nums">{s.break_duration_minutes} min</td>
                          <td className="px-5 py-3 text-right tabular-nums">{s.grace_period_minutes} min</td>
                          <td className="px-5 py-3 text-right tabular-nums">{Number(s.scheduled_work_hours).toFixed(2)}h</td>
                          {isAdmin && (
                            <td className="px-5 py-3 text-right">
                              <button
                                type="button"
                                onClick={() =>
                                  setNewShift({
                                    id: s.id,
                                    name: s.name,
                                    start_time: s.start_time.slice(0, 5),
                                    end_time: s.end_time.slice(0, 5),
                                    break_duration_minutes: String(s.break_duration_minutes),
                                    grace_period_minutes: String(s.grace_period_minutes),
                                  })
                                }
                                className="px-2.5 py-1 rounded border border-[#E5E7EB] text-xs font-medium hover:bg-slate-100"
                              >
                                Edit
                              </button>
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>

              {isManagement && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                  <h2 className="text-sm font-semibold text-[#111827] mb-3">Assign Shift to Employee</h2>
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiRequest('/api/v1/shifts/api/assignments/', {
                          method: 'POST',
                          body: JSON.stringify({
                            employee: Number(newAssign.employee),
                            shift: Number(newAssign.shift),
                            start_date: newAssign.start_date,
                            end_date: newAssign.end_date || null,
                            is_active: true,
                          }),
                        });
                        notify('Shift assigned.');
                        loadWorkspaceData();
                      } catch (err) {
                        notify((err as Error).message, true);
                      }
                    }}
                    className="grid grid-cols-1 md:grid-cols-5 gap-3"
                  >
                    <select
                      required
                      value={newAssign.employee}
                      onChange={(e) => setNewAssign({ ...newAssign, employee: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                    >
                      <option value="">Select Employee</option>
                      {employees.map((emp) => (
                        <option key={emp.id} value={emp.id}>
                          {emp.employee_id} - {emp.full_name}
                        </option>
                      ))}
                    </select>
                    <select
                      required
                      value={newAssign.shift}
                      onChange={(e) => setNewAssign({ ...newAssign, shift: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                    >
                      <option value="">Select Shift</option>
                      {shifts.map((s) => (
                        <option key={s.id} value={s.id}>
                          {s.name}
                        </option>
                      ))}
                    </select>
                    <input
                      type="date"
                      required
                      value={newAssign.start_date}
                      onChange={(e) => setNewAssign({ ...newAssign, start_date: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="date"
                      value={newAssign.end_date}
                      onChange={(e) => setNewAssign({ ...newAssign, end_date: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold px-4 py-2">
                      Assign Shift
                    </button>
                  </form>
                </div>
              )}

              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <div className="px-5 py-3 border-b border-[#E5E7EB] text-sm font-semibold text-[#111827]">Shift Assignments</div>
                <table className="w-full text-sm">
                  <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                    <tr>
                      <th className="text-left px-5 py-2.5 font-semibold">Employee</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Shift</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Start Date</th>
                      <th className="text-left px-5 py-2.5 font-semibold">End Date</th>
                      <th className="text-left px-5 py-2.5 font-semibold">Status</th>
                      {isManagement && <th className="text-right px-5 py-2.5 font-semibold">Action</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {shiftAssignments.length === 0 ? (
                      <tr>
                        <td colSpan={isManagement ? 6 : 5} className="px-5 py-6 text-center text-[#64748B] text-xs">
                          No shift assignments found.
                        </td>
                      </tr>
                    ) : (
                      shiftAssignments.map((a) => (
                        <tr key={a.id}>
                          <td className="px-5 py-3 font-medium">
                            {a.employee_code} · {a.employee_name}
                          </td>
                          <td className="px-5 py-3">{a.shift_name}</td>
                          <td className="px-5 py-3 tabular-nums">{a.start_date}</td>
                          <td className="px-5 py-3 tabular-nums">{a.end_date || 'Ongoing'}</td>
                          <td className="px-5 py-3 text-xs font-semibold">{a.is_active ? 'Active' : 'Inactive'}</td>
                          {isManagement && (
                            <td className="px-5 py-3 text-right">
                              {a.is_active && (
                                <button
                                  type="button"
                                  onClick={async () => {
                                    try {
                                      await apiRequest(`/api/v1/shifts/api/assignments/${a.id}/deactivate/`, { method: 'POST', body: '{}' });
                                      notify('Shift assignment deactivated.');
                                      loadWorkspaceData();
                                    } catch (err) {
                                      notify((err as Error).message, true);
                                    }
                                  }}
                                  className="px-2.5 py-1 rounded border border-rose-200 text-rose-700 text-xs font-medium hover:bg-rose-50"
                                >
                                  Deactivate
                                </button>
                              )}
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ATTENDANCE & BIOMETRICS */}
          {activePage === 'attendance' && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h1 className="text-xl font-bold text-[#111827]">Attendance & Biometric Punches</h1>
                  <p className="text-sm text-slate-500 mt-0.5">
                    Server-timestamped check-in/out, shift grace evaluation, and audit-logged admin corrections.
                  </p>
                </div>
                {currentEmployee && (
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await apiRequest('/api/v1/attendance/api/check-in/', { method: 'POST', body: '{}' });
                          notify('Check-in recorded.');
                          loadWorkspaceData();
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                    >
                      Check In
                    </button>
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          await apiRequest('/api/v1/attendance/api/check-out/', { method: 'POST', body: '{}' });
                          notify('Check-out recorded.');
                          loadWorkspaceData();
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-sm font-semibold"
                    >
                      Check Out
                    </button>
                  </div>
                )}
              </div>

              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-4 space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-4">
                  <div className="flex items-start gap-3">
                    <Fingerprint className="w-5 h-5 text-slate-600 mt-0.5 shrink-0" />
                    <div>
                      <div className="text-sm font-semibold text-[#111827]">
                        Biometric Terminal Integration · Development Simulation
                      </div>
                      <div className="text-xs text-slate-500 mt-0.5">
                        Browser sessions do not read physical fingerprint hardware directly. Simulated events test the modular verification provider contract without storing raw biometric templates.
                      </div>
                    </div>
                  </div>
                  {biometricDevices.length > 0 && currentEmployee && (
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        value={selectedBioDeviceId}
                        onChange={(e) => setSelectedBioDeviceId(e.target.value)}
                        className="rounded-md border border-[#D1D5DB] px-2.5 py-1.5 text-xs bg-white"
                      >
                        {biometricDevices.map((dev) => (
                          <option key={dev.id} value={dev.id}>
                            {dev.name} ({dev.modality})
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            const res = await apiRequest<{ message: string }>('/api/v1/biometrics/api/verify/', {
                              method: 'POST',
                              body: JSON.stringify({ device_id: Number(selectedBioDeviceId), simulate_outcome: 'success' }),
                            });
                            notify(res.message);
                            loadWorkspaceData();
                          } catch (err) {
                            notify((err as Error).message, true);
                          }
                        }}
                        className="px-3 py-1.5 rounded-md border border-[#D1D5DB] bg-white hover:bg-slate-50 text-xs font-semibold text-slate-800 whitespace-nowrap"
                      >
                        Simulate Biometric Punch
                      </button>
                    </div>
                  )}
                </div>
                {biometricLogs.length > 0 && (
                  <div className="border-t border-slate-100 pt-2.5 text-xs text-slate-600 flex flex-wrap gap-4">
                    {biometricLogs.slice(0, 3).map((b) => (
                      <span key={b.id} className="tabular-nums">
                        {b.employee_code} @ {b.device_name} ({b.status})
                      </span>
                    ))}
                  </div>
                )}
              </div>

              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <div className="px-5 py-3 border-b border-[#E5E7EB] flex flex-wrap items-center justify-between gap-3">
                  <span className="text-sm font-semibold text-[#111827]">Attendance Records</span>
                  <div className="flex items-center gap-2">
                    <input
                      type="date"
                      value={attDateFilter}
                      onChange={(e) => setAttDateFilter(e.target.value)}
                      className="rounded-md border border-[#D1D5DB] px-2.5 py-1.5 text-xs bg-white"
                    />
                    <select
                      value={attStatusFilter}
                      onChange={(e) => setAttStatusFilter(e.target.value)}
                      className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-xs bg-white"
                    >
                      <option value="">All Statuses</option>
                      <option value="PRESENT">Present</option>
                      <option value="LATE">Late</option>
                      <option value="HALF_DAY">Half Day</option>
                      <option value="ON_LEAVE">On Leave</option>
                      <option value="ABSENT">Absent</option>
                    </select>
                  </div>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-sm">
                    <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                      <tr>
                        <th className="text-left px-4 py-2.5 font-semibold">Date</th>
                        <th className="text-left px-4 py-2.5 font-semibold">Employee</th>
                        <th className="text-left px-4 py-2.5 font-semibold">In</th>
                        <th className="text-left px-4 py-2.5 font-semibold">Out</th>
                        <th className="text-left px-4 py-2.5 font-semibold">Method</th>
                        <th className="text-left px-4 py-2.5 font-semibold">Status</th>
                        <th className="text-right px-4 py-2.5 font-semibold">Hours</th>
                        <th className="text-right px-4 py-2.5 font-semibold">OT</th>
                        <th className="text-right px-4 py-2.5 font-semibold">Late</th>
                        {isAdmin && <th className="text-right px-4 py-2.5 font-semibold">Action</th>}
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#F1F5F9]">
                      {filteredAttendance.length === 0 ? (
                        <tr>
                          <td colSpan={isAdmin ? 10 : 9} className="px-5 py-6 text-center text-[#64748B] text-xs">
                            No attendance records found.
                          </td>
                        </tr>
                      ) : (
                        filteredAttendance.map((rec) => (
                          <tr key={rec.id} className="hover:bg-slate-50">
                            <td className="px-4 py-3 tabular-nums">{rec.attendance_date}</td>
                            <td className="px-4 py-3 font-medium text-[#111827]">
                              {rec.employee_name}
                              <div className="text-xs text-slate-500 tabular-nums">{rec.employee_code}</div>
                            </td>
                            <td className="px-4 py-3 tabular-nums">{formatTime(rec.check_in_time)}</td>
                            <td className="px-4 py-3 tabular-nums">{formatTime(rec.check_out_time)}</td>
                            <td className="px-4 py-3 text-xs">{rec.check_in_method}</td>
                            <td className={`px-4 py-3 text-xs font-semibold ${STATUS_STYLES[rec.status] || ''}`}>{rec.status}</td>
                            <td className="px-4 py-3 text-right tabular-nums">{Number(rec.total_work_hours || 0).toFixed(2)}</td>
                            <td className="px-4 py-3 text-right tabular-nums">{Number(rec.overtime_hours || 0).toFixed(2)}</td>
                            <td className="px-4 py-3 text-right tabular-nums">{rec.late_minutes}m</td>
                            {isAdmin && (
                              <td className="px-4 py-3 text-right">
                                <button
                                  type="button"
                                  onClick={() => {
                                    setCorrectModalRecord(rec);
                                    setCorrectStatus(rec.status);
                                    setCorrectReason('');
                                    setCorrectNotes(rec.notes || '');
                                  }}
                                  className="px-2.5 py-1 rounded border border-[#E5E7EB] text-xs font-medium hover:bg-slate-100"
                                >
                                  Correct
                                </button>
                              </td>
                            )}
                          </tr>
                        ))
                      )}
                    </tbody>
                  </table>
                </div>
              </div>

              {correctModalRecord && (
                <div className="fixed inset-0 z-50 bg-slate-900/40 flex items-center justify-center p-4">
                  <div className="bg-white border border-[#E5E7EB] rounded-xl w-full max-w-md p-6 space-y-4">
                    <h3 className="text-base font-bold text-[#111827]">Audit-Logged Attendance Correction</h3>
                    <div className="text-xs text-slate-500">
                      {correctModalRecord.employee_code} · {correctModalRecord.attendance_date}
                    </div>
                    <div>
                      <label className="block text-xs font-semibold mb-1">Status</label>
                      <select
                        value={correctStatus}
                        onChange={(e) => setCorrectStatus(e.target.value as AttendanceRecord['status'])}
                        className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                      >
                        <option value="PRESENT">Present</option>
                        <option value="LATE">Late</option>
                        <option value="HALF_DAY">Half Day</option>
                        <option value="ABSENT">Absent</option>
                        <option value="ON_LEAVE">On Leave</option>
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold mb-1">Mandatory Audit Reason *</label>
                      <textarea
                        rows={3}
                        required
                        value={correctReason}
                        onChange={(e) => setCorrectReason(e.target.value)}
                        className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                        placeholder="Provide justification for audit trail..."
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold mb-1">Notes</label>
                      <input
                        value={correctNotes}
                        onChange={(e) => setCorrectNotes(e.target.value)}
                        className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                      />
                    </div>
                    <div className="flex justify-end gap-2">
                      <button
                        type="button"
                        onClick={() => setCorrectModalRecord(null)}
                        className="px-3 py-1.5 rounded-md border border-[#E5E7EB] text-sm"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        onClick={async () => {
                          try {
                            await apiRequest(`/api/v1/attendance/api/${correctModalRecord.id}/correct/`, {
                              method: 'POST',
                              body: JSON.stringify({
                                status: correctStatus,
                                correction_reason: correctReason,
                                notes: correctNotes,
                              }),
                            });
                            setCorrectModalRecord(null);
                            notify('Correction saved and logged in audit trail.');
                            loadWorkspaceData();
                          } catch (err) {
                            notify((err as Error).message, true);
                          }
                        }}
                        className="px-4 py-1.5 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                      >
                        Save Correction
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* QR ATTENDANCE */}
          {activePage === 'qr' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">QR Code Attendance Pass & Verifier</h1>
                <p className="text-sm text-slate-500 mt-0.5">
                  Django TimestampSigner single-use tokens expire after 120 seconds and block token replay.
                </p>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-6 space-y-4">
                  <div className="flex items-center justify-between">
                    <h2 className="text-sm font-semibold text-[#111827]">Generate Signed QR Pass</h2>
                    {currentEmployee && (
                      <button
                        type="button"
                        onClick={handleGenerateQr}
                        className="px-3 py-1.5 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-xs font-semibold"
                      >
                        Generate New QR
                      </button>
                    )}
                  </div>
                  {!currentEmployee ? (
                    <div className="py-10 text-center text-xs text-slate-500">
                      Link an employee profile to generate personal QR passes. Admins/HR can verify employee QR tokens on the right.
                    </div>
                  ) : qrBundle ? (
                    <div className="flex flex-col items-center py-4 space-y-3">
                      <img
                        src={qrBundle.qr_image_data_uri}
                        alt="Signed Attendance QR Code"
                        className="w-48 h-48 border border-[#E5E7EB] rounded-lg p-2 bg-white"
                      />
                      <div className="text-xs text-slate-500 tabular-nums">
                        {qrBundle.employee_id} · Valid for {qrBundle.expires_in_seconds}s · Single-use
                      </div>
                      <input
                        readOnly
                        value={qrBundle.token}
                        className="w-full rounded-md border border-[#E5E7EB] bg-slate-50 px-3 py-2 text-xs tabular-nums"
                      />
                    </div>
                  ) : (
                    <div className="py-12 text-center text-sm text-slate-500">
                      Click "Generate New QR" to issue a time-limited token.
                    </div>
                  )}
                </div>

                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-6 space-y-4">
                  <h2 className="text-sm font-semibold text-[#111827]">Validate & Process QR Token</h2>
                  <textarea
                    rows={4}
                    value={qrVerifyToken}
                    onChange={(e) => setQrVerifyToken(e.target.value)}
                    placeholder="Paste signed QR token..."
                    className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-xs tabular-nums"
                  />
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={async () => {
                        try {
                          const res = await apiRequest<{ message: string; action: string }>('/api/v1/attendance/api/qr/verify/', {
                            method: 'POST',
                            body: JSON.stringify({ token: qrVerifyToken }),
                          });
                          notify(`${res.message} (${res.action})`);
                          setQrVerifyToken('');
                          loadWorkspaceData();
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="px-4 py-2 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                    >
                      Verify QR Token
                    </button>
                    {qrBundle && (
                      <button
                        type="button"
                        onClick={() => setQrVerifyToken(qrBundle.token)}
                        className="px-4 py-2 rounded-md border border-[#E5E7EB] text-sm text-slate-700 hover:bg-slate-50"
                      >
                        Use Current Token
                      </button>
                    )}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* LEAVES */}
          {activePage === 'leaves' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Leave Management</h1>
                <p className="text-sm text-slate-500 mt-0.5">
                  Overlap validation, holiday exclusion, balance deduction, and automatic attendance sync on approval.
                </p>
              </div>
              <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
                <div className="lg:col-span-4 space-y-4">
                  {currentEmployee && (
                    <>
                      <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                        <h2 className="text-sm font-semibold text-[#111827] mb-3">Apply for Leave</h2>
                        <form
                          onSubmit={async (e) => {
                            e.preventDefault();
                            try {
                              if (newLeave.supporting_document) {
                                const fd = new FormData();
                                fd.append('leave_type', newLeave.leave_type);
                                fd.append('start_date', newLeave.start_date);
                                fd.append('end_date', newLeave.end_date);
                                fd.append('reason', newLeave.reason);
                                fd.append('supporting_document', newLeave.supporting_document);
                                await apiRequest('/api/v1/leaves/api/requests/', { method: 'POST', body: fd });
                              } else {
                                await apiRequest('/api/v1/leaves/api/requests/', {
                                  method: 'POST',
                                  body: JSON.stringify({
                                    leave_type: Number(newLeave.leave_type),
                                    start_date: newLeave.start_date,
                                    end_date: newLeave.end_date,
                                    reason: newLeave.reason,
                                  }),
                                });
                              }
                              setNewLeave({ ...newLeave, reason: '', supporting_document: null });
                              notify('Leave application submitted.');
                              loadWorkspaceData();
                            } catch (err) {
                              notify((err as Error).message, true);
                            }
                          }}
                          className="space-y-3"
                        >
                          <select
                            required
                            value={newLeave.leave_type}
                            onChange={(e) => setNewLeave({ ...newLeave, leave_type: e.target.value })}
                            className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm bg-white"
                          >
                            {leaveTypes.map((lt) => (
                              <option key={lt.id} value={lt.id}>
                                {lt.name} ({lt.code})
                              </option>
                            ))}
                          </select>
                          <div className="grid grid-cols-2 gap-2">
                            <input
                              type="date"
                              required
                              value={newLeave.start_date}
                              onChange={(e) => setNewLeave({ ...newLeave, start_date: e.target.value })}
                              className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                            />
                            <input
                              type="date"
                              required
                              value={newLeave.end_date}
                              onChange={(e) => setNewLeave({ ...newLeave, end_date: e.target.value })}
                              className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                            />
                          </div>
                          <textarea
                            rows={3}
                            required
                            placeholder="Reason for leave..."
                            value={newLeave.reason}
                            onChange={(e) => setNewLeave({ ...newLeave, reason: e.target.value })}
                            className="w-full rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                          />
                          <div>
                            <label className="block text-xs text-slate-500 mb-1">Supporting Document (optional)</label>
                            <input
                              type="file"
                              onChange={(e) => setNewLeave({ ...newLeave, supporting_document: e.target.files?.[0] || null })}
                              className="w-full text-xs text-slate-600"
                            />
                          </div>
                          <button type="submit" className="w-full py-2 rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold">
                            Submit Leave Request
                          </button>
                        </form>
                      </div>

                      <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                        <div className="px-4 py-3 border-b border-[#E5E7EB] text-sm font-semibold text-[#111827]">My Leave Balances</div>
                        <table className="w-full text-sm">
                          <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                            <tr>
                              <th className="text-left px-4 py-2">Type</th>
                              <th className="text-right px-4 py-2">Used</th>
                              <th className="text-right px-4 py-2">Left</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-slate-100">
                            {leaveBalances.map((b) => (
                              <tr key={b.id}>
                                <td className="px-4 py-2.5 font-medium">{b.leave_type_name}</td>
                                <td className="px-4 py-2.5 text-right tabular-nums">{b.used_days}</td>
                                <td className="px-4 py-2.5 text-right tabular-nums font-bold">{b.remaining_days}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </>
                  )}

                  {isAdmin && (
                    <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                      <h2 className="text-sm font-semibold text-[#111827] mb-3">Add Leave Type</h2>
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          try {
                            await apiRequest('/api/v1/leaves/api/types/', {
                              method: 'POST',
                              body: JSON.stringify(newLeaveType),
                            });
                            setNewLeaveType({ name: '', code: '', default_annual_days: '12.0', is_paid: true, requires_document: false });
                            notify('Leave type saved.');
                            loadWorkspaceData();
                          } catch (err) {
                            notify((err as Error).message, true);
                          }
                        }}
                        className="space-y-2.5"
                      >
                        <input
                          required
                          placeholder="Name (e.g. Annual Leave)"
                          value={newLeaveType.name}
                          onChange={(e) => setNewLeaveType({ ...newLeaveType, name: e.target.value })}
                          className="w-full rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm"
                        />
                        <div className="grid grid-cols-2 gap-2">
                          <input
                            required
                            placeholder="Code (AL)"
                            value={newLeaveType.code}
                            onChange={(e) => setNewLeaveType({ ...newLeaveType, code: e.target.value })}
                            className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm uppercase"
                          />
                          <input
                            type="number"
                            step="0.5"
                            required
                            placeholder="Annual Days"
                            value={newLeaveType.default_annual_days}
                            onChange={(e) => setNewLeaveType({ ...newLeaveType, default_annual_days: e.target.value })}
                            className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm"
                          />
                        </div>
                        <button type="submit" className="w-full py-1.5 rounded-md border border-[#D1D5DB] hover:bg-slate-50 text-xs font-semibold">
                          Save Leave Type
                        </button>
                      </form>
                    </div>
                  )}
                </div>

                <div className="lg:col-span-8 bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                  <div className="px-5 py-3.5 border-b border-[#E5E7EB] text-sm font-semibold text-[#111827]">
                    {isManagement ? 'Organization Leave Queue' : 'My Leave Applications'}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-sm">
                      <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                        <tr>
                          <th className="text-left px-4 py-2.5">Employee</th>
                          <th className="text-left px-4 py-2.5">Type</th>
                          <th className="text-left px-4 py-2.5">Dates</th>
                          <th className="text-right px-4 py-2.5">Days</th>
                          <th className="text-left px-4 py-2.5">Status</th>
                          <th className="text-right px-4 py-2.5">Action</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {leaveRequests.length === 0 ? (
                          <tr>
                            <td colSpan={6} className="px-5 py-6 text-center text-slate-500 text-xs">
                              No leave requests submitted yet.
                            </td>
                          </tr>
                        ) : (
                          leaveRequests.map((req) => (
                            <tr key={req.id}>
                              <td className="px-4 py-3 font-medium">
                                {req.employee_name}
                                <div className="text-xs text-slate-500 tabular-nums">{req.employee_code}</div>
                              </td>
                              <td className="px-4 py-3">{req.leave_type_name}</td>
                              <td className="px-4 py-3 tabular-nums text-xs">
                                {req.start_date} to {req.end_date}
                              </td>
                              <td className="px-4 py-3 text-right tabular-nums">{req.total_days}</td>
                              <td className={`px-4 py-3 text-xs font-semibold ${STATUS_STYLES[req.status] || ''}`}>{req.status}</td>
                              <td className="px-4 py-3 text-right space-x-1.5">
                                {isManagement && req.status === 'PENDING' && (
                                  <>
                                    <button
                                      type="button"
                                      onClick={async () => {
                                        try {
                                          await apiRequest(`/api/v1/leaves/api/requests/${req.id}/review/`, {
                                            method: 'POST',
                                            body: JSON.stringify({ decision: 'APPROVED', approval_remarks: 'Approved' }),
                                          });
                                          notify('Leave approved and attendance synced.');
                                          loadWorkspaceData();
                                        } catch (err) {
                                          notify((err as Error).message, true);
                                        }
                                      }}
                                      className="px-2.5 py-1 rounded bg-emerald-700 text-white text-xs font-semibold"
                                    >
                                      Approve
                                    </button>
                                    <button
                                      type="button"
                                      onClick={async () => {
                                        try {
                                          await apiRequest(`/api/v1/leaves/api/requests/${req.id}/review/`, {
                                            method: 'POST',
                                            body: JSON.stringify({ decision: 'REJECTED', approval_remarks: 'Declined by manager' }),
                                          });
                                          notify('Leave rejected.');
                                          loadWorkspaceData();
                                        } catch (err) {
                                          notify((err as Error).message, true);
                                        }
                                      }}
                                      className="px-2.5 py-1 rounded border border-rose-200 text-rose-700 text-xs font-semibold"
                                    >
                                      Reject
                                    </button>
                                  </>
                                )}
                                {currentEmployee?.id === req.employee &&
                                  (req.status === 'PENDING' || req.status === 'APPROVED') && (
                                    <button
                                      type="button"
                                      onClick={async () => {
                                        try {
                                          await apiRequest(`/api/v1/leaves/api/requests/${req.id}/cancel/`, { method: 'POST', body: '{}' });
                                          notify('Leave request cancelled.');
                                          loadWorkspaceData();
                                        } catch (err) {
                                          notify((err as Error).message, true);
                                        }
                                      }}
                                      className="px-2.5 py-1 rounded border border-[#E5E7EB] text-slate-700 text-xs font-medium hover:bg-slate-50"
                                    >
                                      Cancel
                                    </button>
                                  )}
                              </td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* REPORTS */}
          {activePage === 'reports' && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-4">
                <div>
                  <h1 className="text-xl font-bold text-[#111827]">Attendance Analytics & Reports</h1>
                  <p className="text-sm text-slate-500 mt-0.5">
                    Server-computed attendance summaries with real PDF (ReportLab) and Excel (OpenPyXL) exports.
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2 no-print">
                  <button
                    type="button"
                    onClick={() => handleExportReport('pdf')}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-[#E5E7EB] bg-white text-sm font-medium hover:bg-slate-50 text-slate-800"
                  >
                    <FileDown className="w-4 h-4 text-rose-700" />
                    <span>Export PDF</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleExportReport('excel')}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-[#E5E7EB] bg-white text-sm font-medium hover:bg-slate-50 text-slate-800"
                  >
                    <FileSpreadsheet className="w-4 h-4 text-emerald-700" />
                    <span>Export Excel</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-md border border-[#E5E7EB] bg-white text-sm font-medium hover:bg-slate-50"
                  >
                    <Printer className="w-4 h-4 text-slate-600" />
                    <span>Print</span>
                  </button>
                </div>
              </div>

              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-4 grid grid-cols-1 sm:grid-cols-5 gap-3 no-print">
                <select
                  value={reportFilters.report_type}
                  onChange={(e) => setReportFilters({ ...reportFilters, report_type: e.target.value })}
                  className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm bg-white"
                >
                  <option value="DAILY">Daily</option>
                  <option value="WEEKLY">Weekly</option>
                  <option value="MONTHLY">Monthly</option>
                  <option value="CUSTOM">Custom Range</option>
                </select>
                <input
                  type="date"
                  value={reportFilters.start_date}
                  onChange={(e) => setReportFilters({ ...reportFilters, start_date: e.target.value })}
                  className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm"
                />
                <input
                  type="date"
                  value={reportFilters.end_date}
                  onChange={(e) => setReportFilters({ ...reportFilters, end_date: e.target.value })}
                  className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm"
                />
                {isManagement && (
                  <select
                    value={reportFilters.department}
                    onChange={(e) => setReportFilters({ ...reportFilters, department: e.target.value })}
                    className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm bg-white"
                  >
                    <option value="">All Departments</option>
                    {departments.map((d) => (
                      <option key={d.id} value={d.id}>
                        {d.name}
                      </option>
                    ))}
                  </select>
                )}
                {isManagement && (
                  <select
                    value={reportFilters.employee}
                    onChange={(e) => setReportFilters({ ...reportFilters, employee: e.target.value })}
                    className="rounded-md border border-[#D1D5DB] px-3 py-1.5 text-sm bg-white"
                  >
                    <option value="">All Employees</option>
                    {employees.map((emp) => (
                      <option key={emp.id} value={emp.id}>
                        {emp.employee_id} - {emp.full_name}
                      </option>
                    ))}
                  </select>
                )}
              </div>

              {!reportSummary ? (
                <div className="bg-white border border-[#E5E7EB] rounded-xl p-8 text-center text-sm text-[#6B7280] shadow-xs">
                  Loading attendance analytics and summary report...
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3.5">
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Total Records</div>
                      <div className="text-2xl font-bold text-[#111827] tabular-nums mt-1">{reportSummary.summary.total_days_logged}</div>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Present</div>
                      <div className="text-2xl font-bold text-[#15803D] tabular-nums mt-1">{reportSummary.summary.present_count}</div>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Late Arrivals</div>
                      <div className="text-2xl font-bold text-[#B45309] tabular-nums mt-1">{reportSummary.summary.late_count}</div>
                    </div>
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-4 shadow-xs">
                      <div className="text-xs font-medium text-[#6B7280]">Total Overtime</div>
                      <div className="text-2xl font-bold text-[#111827] tabular-nums mt-1">
                        {Number(reportSummary.summary.total_overtime_hours || 0).toFixed(2)}h
                      </div>
                    </div>
                  </div>

                  {reportSummary.daily_stats.length > 0 && (
                    <div className="bg-white border border-[#E5E7EB] rounded-xl p-5 shadow-xs">
                      <h2 className="text-sm font-semibold text-[#111827] mb-3">
                        Daily Attendance Breakdown ({reportSummary.start_date} to {reportSummary.end_date})
                      </h2>
                      <AttendanceChart
                        labels={reportSummary.daily_stats.map((d) => d.attendance_date.slice(5))}
                        datasets={[
                          { label: 'Present', data: reportSummary.daily_stats.map((d) => d.present), backgroundColor: '#2563EB' },
                          { label: 'Late', data: reportSummary.daily_stats.map((d) => d.late), backgroundColor: '#D97706' },
                          { label: 'On Leave', data: reportSummary.daily_stats.map((d) => d.on_leave), backgroundColor: '#64748B' },
                        ]}
                      />
                    </div>
                  )}

                  <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                    <table className="w-full text-sm">
                      <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                        <tr>
                          <th className="text-left px-4 py-2.5">Date</th>
                          <th className="text-left px-4 py-2.5">Employee</th>
                          <th className="text-left px-4 py-2.5">Status</th>
                          <th className="text-right px-4 py-2.5">Work Hrs</th>
                          <th className="text-right px-4 py-2.5">Overtime</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {reportSummary.records.length === 0 ? (
                          <tr>
                            <td colSpan={5} className="px-4 py-6 text-center text-slate-500 text-xs">
                              No attendance records in this report range.
                            </td>
                          </tr>
                        ) : (
                          reportSummary.records.map((r) => (
                            <tr key={r.id}>
                              <td className="px-4 py-2.5 tabular-nums">{r.attendance_date}</td>
                              <td className="px-4 py-2.5 font-medium">
                                {r.employee_code} · {r.employee_name}
                              </td>
                              <td className={`px-4 py-2.5 text-xs font-semibold ${STATUS_STYLES[r.status] || ''}`}>{r.status}</td>
                              <td className="px-4 py-2.5 text-right tabular-nums">{Number(r.total_work_hours || 0).toFixed(2)}</td>
                              <td className="px-4 py-2.5 text-right tabular-nums">{Number(r.overtime_hours || 0).toFixed(2)}</td>
                            </tr>
                          ))
                        )}
                      </tbody>
                    </table>
                  </div>
                </>
              )}
            </div>
          )}

          {/* HOLIDAYS */}
          {activePage === 'holidays' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Holiday Calendar</h1>
                <p className="text-sm text-slate-500 mt-0.5">Company holidays excluded from leave duration and daily absence calculations.</p>
              </div>
              {isAdmin && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        await apiRequest('/api/v1/core/api/holidays/', { method: 'POST', body: JSON.stringify(newHoliday) });
                        setNewHoliday({ name: '', date: '', description: '', is_annual: false });
                        notify('Holiday added.');
                        loadWorkspaceData();
                      } catch (err) {
                        notify((err as Error).message, true);
                      }
                    }}
                    className="grid grid-cols-1 md:grid-cols-5 gap-3 items-center"
                  >
                    <input
                      required
                      placeholder="Holiday Name"
                      value={newHoliday.name}
                      onChange={(e) => setNewHoliday({ ...newHoliday, name: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      type="date"
                      required
                      value={newHoliday.date}
                      onChange={(e) => setNewHoliday({ ...newHoliday, date: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      placeholder="Description"
                      value={newHoliday.description}
                      onChange={(e) => setNewHoliday({ ...newHoliday, description: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={newHoliday.is_annual}
                        onChange={(e) => setNewHoliday({ ...newHoliday, is_annual: e.target.checked })}
                      />
                      <span>Recurring Annual</span>
                    </label>
                    <button type="submit" className="rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold px-4 py-2">
                      Add Holiday
                    </button>
                  </form>
                </div>
              )}
              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                    <tr>
                      <th className="text-left px-5 py-2.5">Date</th>
                      <th className="text-left px-5 py-2.5">Holiday</th>
                      <th className="text-left px-5 py-2.5">Description</th>
                      <th className="text-left px-5 py-2.5">Recurrence</th>
                      {isAdmin && <th className="text-right px-5 py-2.5">Action</th>}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {holidays.length === 0 ? (
                      <tr>
                        <td colSpan={isAdmin ? 5 : 4} className="px-5 py-6 text-center text-[#64748B] text-xs">
                          No holidays configured yet.
                        </td>
                      </tr>
                    ) : (
                      holidays.map((h) => (
                        <tr key={h.id}>
                          <td className="px-5 py-3 tabular-nums font-semibold">{h.date}</td>
                          <td className="px-5 py-3 font-medium">{h.name}</td>
                          <td className="px-5 py-3 text-slate-600">{h.description || '-'}</td>
                          <td className="px-5 py-3 text-xs">{h.is_annual ? 'Annual' : 'One-time'}</td>
                          {isAdmin && (
                            <td className="px-5 py-3 text-right">
                              <button
                                type="button"
                                onClick={async () => {
                                  try {
                                    await apiRequest(`/api/v1/core/api/holidays/${h.id}/`, { method: 'DELETE' });
                                    notify('Holiday removed.');
                                    loadWorkspaceData();
                                  } catch (err) {
                                    notify((err as Error).message, true);
                                  }
                                }}
                                className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-rose-200 text-rose-700 text-xs font-medium hover:bg-rose-50"
                              >
                                <Trash2 className="w-3 h-3" />
                                <span>Delete</span>
                              </button>
                            </td>
                          )}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* NOTIFICATIONS */}
          {activePage === 'notifications' && (
            <div className="space-y-6">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div>
                  <h1 className="text-xl font-bold text-[#111827]">Notifications</h1>
                  <p className="text-sm text-slate-500 mt-0.5">Attendance confirmations, leave updates, and organization announcements.</p>
                </div>
                {unreadCount > 0 && (
                  <button
                    type="button"
                    onClick={async () => {
                      await apiRequest('/api/v1/notifications/api/mark-all-read/', { method: 'POST', body: '{}' });
                      notify('All notifications marked as read.');
                      loadWorkspaceData();
                    }}
                    className="px-3 py-1.5 rounded-md border border-[#E5E7EB] bg-white hover:bg-slate-50 text-xs font-medium text-slate-700"
                  >
                    Mark All Read
                  </button>
                )}
              </div>
              {isAdmin && (
                <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs p-5">
                  <form
                    onSubmit={async (e) => {
                      e.preventDefault();
                      try {
                        const res = await apiRequest<{ sent_count: number }>('/api/v1/notifications/api/broadcast/', {
                          method: 'POST',
                          body: JSON.stringify(broadcastForm),
                        });
                        setBroadcastForm({ title: '', message: '', send_email: false });
                        notify(`Announcement sent to ${res.sent_count} active user(s).`);
                        loadWorkspaceData();
                      } catch (err) {
                        notify((err as Error).message, true);
                      }
                    }}
                    className="grid grid-cols-1 md:grid-cols-4 gap-3"
                  >
                    <input
                      required
                      placeholder="Announcement Title"
                      value={broadcastForm.title}
                      onChange={(e) => setBroadcastForm({ ...broadcastForm, title: e.target.value })}
                      className="rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <input
                      required
                      placeholder="Message..."
                      value={broadcastForm.message}
                      onChange={(e) => setBroadcastForm({ ...broadcastForm, message: e.target.value })}
                      className="md:col-span-2 rounded-md border border-[#D1D5DB] px-3 py-2 text-sm"
                    />
                    <button type="submit" className="rounded-md bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold px-4 py-2">
                      Broadcast
                    </button>
                  </form>
                </div>
              )}
              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs divide-y divide-slate-100">
                {notifications.length === 0 ? (
                  <div className="p-6 text-center text-xs text-slate-500">No notifications yet.</div>
                ) : (
                  notifications.map((n) => (
                    <div key={n.id} className={`p-4 flex items-start justify-between gap-4 ${n.is_read ? 'bg-white' : 'bg-blue-50/40'}`}>
                      <div>
                        <div className="text-sm font-semibold text-[#111827]">
                          {n.title} <span className="text-xs font-normal text-slate-500">· {n.category_display}</span>
                        </div>
                        <div className="text-sm text-slate-600 mt-0.5">{n.message}</div>
                        <div className="text-xs text-slate-400 tabular-nums mt-1">{formatDateTime(n.created_at)}</div>
                      </div>
                      {!n.is_read && (
                        <button
                          type="button"
                          onClick={async () => {
                            await apiRequest(`/api/v1/notifications/api/${n.id}/read/`, { method: 'POST', body: '{}' });
                            loadWorkspaceData();
                          }}
                          className="px-3 py-1 rounded border border-[#E5E7EB] text-xs font-medium hover:bg-slate-50 shrink-0"
                        >
                          Mark Read
                        </button>
                      )}
                    </div>
                  ))
                )}
              </div>
            </div>
          )}

          {/* AUDIT LOGS */}
          {activePage === 'audit' && isAdmin && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">System Audit Logs</h1>
                <p className="text-sm text-slate-500 mt-0.5">Immutable trail of authentication, employee provisioning, attendance corrections, and approvals.</p>
              </div>
              <div className="bg-white border border-[#E5E7EB] rounded-xl shadow-xs overflow-hidden">
                <table className="w-full text-sm">
                  <thead className="bg-[#F9FAFB] text-xs text-[#6B7280] border-b border-[#E5E7EB]">
                    <tr>
                      <th className="text-left px-4 py-2.5">Timestamp</th>
                      <th className="text-left px-4 py-2.5">Actor</th>
                      <th className="text-left px-4 py-2.5">Action</th>
                      <th className="text-left px-4 py-2.5">Target</th>
                      <th className="text-left px-4 py-2.5">Description</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {auditLogs.length === 0 ? (
                      <tr>
                        <td colSpan={5} className="px-4 py-6 text-center text-[#64748B] text-xs">
                          No audit log events recorded yet.
                        </td>
                      </tr>
                    ) : (
                      auditLogs.map((log) => (
                        <tr key={log.id}>
                          <td className="px-4 py-2.5 tabular-nums text-xs">{formatDateTime(log.created_at)}</td>
                          <td className="px-4 py-2.5 font-medium">{log.actor_username}</td>
                          <td className="px-4 py-2.5 tabular-nums text-xs">{log.action}</td>
                          <td className="px-4 py-2.5 text-xs">
                            {log.target_model} {log.target_id ? `#${log.target_id}` : ''}
                          </td>
                          <td className="px-4 py-2.5 text-[#475569]">{log.description}</td>
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* ACCOUNT & SECURITY SETTINGS */}
          {activePage === 'settings' && (
            <div className="space-y-6">
              <div>
                <h1 className="text-xl font-bold text-[#111827]">Account & Security Settings</h1>
                <p className="text-sm text-[#6B7280] mt-0.5">Update your password, contact details, or Admin workspace dataset.</p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                <div className="bg-white border border-[#E5E7EB] rounded-xl p-6 shadow-xs">
                  <h2 className="text-sm font-semibold text-[#111827] mb-4">Change Password</h2>
                  <form onSubmit={handleChangePasswordSubmit} className="space-y-3">
                    <div>
                      <label className="block text-xs font-semibold text-[#374151] mb-1">Current Password</label>
                      <input
                        type="password"
                        required
                        value={pwForm.current_password}
                        onChange={(e) => setPwForm({ ...pwForm, current_password: e.target.value })}
                        className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-[#374151] mb-1">New Password</label>
                      <input
                        type="password"
                        required
                        minLength={8}
                        value={pwForm.new_password}
                        onChange={(e) => setPwForm({ ...pwForm, new_password: e.target.value })}
                        className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                      />
                    </div>
                    <div>
                      <label className="block text-xs font-semibold text-[#374151] mb-1">Confirm New Password</label>
                      <input
                        type="password"
                        required
                        minLength={8}
                        value={pwForm.confirm_password}
                        onChange={(e) => setPwForm({ ...pwForm, confirm_password: e.target.value })}
                        className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={pwSubmitting}
                      className="px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] text-white text-sm font-semibold"
                    >
                      {pwSubmitting ? 'Updating...' : 'Update Password'}
                    </button>
                  </form>
                </div>

                {currentEmployee && (
                  <div className="bg-white border border-[#E5E7EB] rounded-xl p-6 shadow-xs">
                    <h2 className="text-sm font-semibold text-[#111827] mb-4">
                      Personal Profile ({currentEmployee.employee_id})
                    </h2>
                    <form
                      onSubmit={async (e) => {
                        e.preventDefault();
                        try {
                          const updated = await apiRequest<Employee>('/api/v1/employees/api/me/', {
                            method: 'PATCH',
                            body: JSON.stringify(selfProfileForm),
                          });
                          setCurrentEmployee(updated);
                          notify('Personal contact information updated.');
                        } catch (err) {
                          notify((err as Error).message, true);
                        }
                      }}
                      className="space-y-3"
                    >
                      <div>
                        <label className="block text-xs font-semibold text-[#374151] mb-1">Phone Number</label>
                        <input
                          value={selfProfileForm.phone_number}
                          onChange={(e) => setSelfProfileForm({ ...selfProfileForm, phone_number: e.target.value })}
                          className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#374151] mb-1">Emergency Contact</label>
                        <input
                          value={selfProfileForm.emergency_contact}
                          onChange={(e) => setSelfProfileForm({ ...selfProfileForm, emergency_contact: e.target.value })}
                          className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                        />
                      </div>
                      <div>
                        <label className="block text-xs font-semibold text-[#374151] mb-1">Address</label>
                        <textarea
                          rows={2}
                          value={selfProfileForm.address}
                          onChange={(e) => setSelfProfileForm({ ...selfProfileForm, address: e.target.value })}
                          className="w-full rounded-lg border border-[#D1D5DB] px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-[#2563EB]/20 focus:border-[#2563EB]"
                        />
                      </div>
                      <button type="submit" className="px-4 py-2 rounded-lg bg-[#111827] hover:bg-[#1F2937] text-white text-sm font-semibold">
                        Save Personal Info
                      </button>
                    </form>
                  </div>
                )}

                {isAdmin && (
                  <div className="bg-white border border-[#E5E7EB] rounded-xl p-6 shadow-xs lg:col-span-2 space-y-5">
                    <div className="flex flex-wrap items-start justify-between gap-4">
                      <div>
                        <h2 className="text-sm font-semibold text-[#111827] mb-1">
                          Authorized Admin Demo Role Directory &amp; Provisioning
                        </h2>
                        <p className="text-xs text-[#6B7280]">
                          Live provisioning status from MySQL. Newly created demo accounts receive unique cryptographically random initial passwords stored hashed in Django and shown once below.
                        </p>
                      </div>
                      {demoDirectoryCounts && (
                        <div className="text-xs text-[#4B5563] bg-[#F9FAFB] border border-[#E5E7EB] rounded-lg px-3 py-1.5">
                          {demoDirectoryCounts.departments} Depts · {demoDirectoryCounts.employees} Employees ·{' '}
                          {demoDirectoryCounts.attendance_records} Attendance Rows
                        </div>
                      )}
                    </div>

                    <div className="flex flex-wrap items-center gap-3">
                      <button
                        type="button"
                        disabled={demoSeeding}
                        onClick={async () => {
                          setDemoSeeding(true);
                          setConfirmDemoRotation(false);
                          try {
                            const res = await apiRequest<DemoSeedResponse>('/api/v1/core/api/seed-demo/', {
                              method: 'POST',
                              body: JSON.stringify({ reset_existing_demo_passwords: false }),
                            });
                            setDemoDirectoryAccounts(res.accounts || []);
                            setDemoDirectoryCounts(res.counts || null);
                            setDemoStatusError(null);
                            setDemoSeedCredentials(res.one_time_credentials || []);
                            setShowDemoPasswords(false);
                            setCopiedDemoCredentials(false);
                            notify(
                              `${res.message || 'Demo dataset synchronized.'} Created ${res.created_count || 0}, preserved ${res.preserved_count || 0} existing.`
                            );
                            await loadDemoProvisioningStatus();
                            loadWorkspaceData();
                          } catch (err) {
                            notify((err as Error).message, true);
                          } finally {
                            setDemoSeeding(false);
                          }
                        }}
                        className="px-4 py-2 rounded-lg bg-[#2563EB] hover:bg-[#1D4ED8] disabled:opacity-60 text-white text-sm font-semibold"
                      >
                        {demoSeeding ? 'Provisioning...' : 'Provision Missing Demo Accounts & Dataset'}
                      </button>

                      {demoDirectoryAccounts.some((a) => a.role !== 'ADMIN' && a.is_provisioned) && !confirmDemoRotation && (
                        <button
                          type="button"
                          disabled={demoSeeding}
                          onClick={() => setConfirmDemoRotation(true)}
                          className="px-4 py-2 rounded-lg border border-[#D1D5DB] bg-white hover:bg-[#F9FAFB] text-[#374151] text-sm font-semibold"
                        >
                          Rotate Non-Admin Demo Passwords
                        </button>
                      )}

                      {confirmDemoRotation && (
                        <div className="flex flex-wrap items-center gap-2 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-xs text-[#92400E]">
                          <span>Issue new unique passwords for existing non-admin demo accounts? (Admin account is untouched.)</span>
                          <button
                            type="button"
                            disabled={demoSeeding}
                            onClick={async () => {
                              setDemoSeeding(true);
                              try {
                                const res = await apiRequest<DemoSeedResponse>('/api/v1/core/api/seed-demo/', {
                                  method: 'POST',
                                  body: JSON.stringify({ reset_existing_demo_passwords: true }),
                                });
                                setDemoDirectoryAccounts(res.accounts || []);
                                setDemoDirectoryCounts(res.counts || null);
                                setDemoStatusError(null);
                                setDemoSeedCredentials(res.one_time_credentials || []);
                                setShowDemoPasswords(false);
                                setCopiedDemoCredentials(false);
                                setConfirmDemoRotation(false);
                                notify(`Generated fresh unique initial passwords for ${res.rotated_count || 0} non-admin demo accounts.`);
                                await loadDemoProvisioningStatus();
                                loadWorkspaceData();
                              } catch (err) {
                                notify((err as Error).message, true);
                              } finally {
                                setDemoSeeding(false);
                              }
                            }}
                            className="px-2.5 py-1 rounded bg-[#B45309] text-white font-semibold"
                          >
                            Confirm Rotation
                          </button>
                          <button
                            type="button"
                            onClick={() => setConfirmDemoRotation(false)}
                            className="px-2.5 py-1 rounded border border-[#D1D5DB] bg-white text-[#374151] font-semibold"
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                    </div>

                    {demoSeedCredentials.length > 0 && (
                      <div className="rounded-xl border border-[#BFDBFE] bg-[#EFF6FF] p-4 space-y-3">
                        <div className="flex flex-wrap items-center justify-between gap-3">
                          <div>
                            <div className="text-sm font-bold text-[#1E3A8A]">
                              One-Time Demo Account Credentials ({demoSeedCredentials.length})
                            </div>
                            <div className="text-xs text-[#1D4ED8] mt-0.5">
                              Each account has a unique password hashed in Django. Save these now—they cannot be retrieved later.
                            </div>
                          </div>
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() => setShowDemoPasswords((prev) => !prev)}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-[#BFDBFE] bg-white text-xs font-semibold text-[#1E40AF] hover:bg-[#F8FAFC]"
                            >
                              {showDemoPasswords ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                              {showDemoPasswords ? 'Hide Passwords' : 'Reveal Passwords'}
                            </button>
                            <button
                              type="button"
                              onClick={async () => {
                                const text = demoSeedCredentials
                                  .map(
                                    (c) =>
                                      `${c.role} | ${c.employee_id} | ${c.email} | Password: ${c.initial_password}${
                                        c.must_change_password ? ' (Must rotate on login)' : ''
                                      }`
                                  )
                                  .join('\n');
                                try {
                                  await navigator.clipboard.writeText(text);
                                  setCopiedDemoCredentials(true);
                                  notify('All one-time demo credentials copied to clipboard.');
                                } catch {
                                  notify('Unable to access clipboard automatically.', true);
                                }
                              }}
                              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#2563EB] text-white text-xs font-semibold hover:bg-[#1D4ED8]"
                            >
                              {copiedDemoCredentials ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                              {copiedDemoCredentials ? 'Copied All' : 'Copy All'}
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setDemoSeedCredentials([]);
                                setShowDemoPasswords(false);
                              }}
                              className="px-2.5 py-1.5 rounded-lg border border-[#BFDBFE] bg-white text-xs font-semibold text-[#374151]"
                            >
                              Dismiss
                            </button>
                          </div>
                        </div>

                        <div className="overflow-x-auto bg-white border border-[#DBEAFE] rounded-lg">
                          <table className="w-full text-left text-xs">
                            <thead className="bg-[#F8FAFC] text-[#4B5563] border-b border-[#E5E7EB]">
                              <tr>
                                <th className="px-3 py-2 font-semibold">Employee ID</th>
                                <th className="px-3 py-2 font-semibold">Role</th>
                                <th className="px-3 py-2 font-semibold">Email</th>
                                <th className="px-3 py-2 font-semibold">Unique Initial Password</th>
                                <th className="px-3 py-2 font-semibold text-right">Action</th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-[#F3F4F6]">
                              {demoSeedCredentials.map((cred) => (
                                <tr key={cred.email}>
                                  <td className="px-3 py-2 font-mono text-[#111827]">{cred.employee_id}</td>
                                  <td className="px-3 py-2 font-medium text-[#111827]">{cred.role}</td>
                                  <td className="px-3 py-2 font-mono text-[#374151]">{cred.email}</td>
                                  <td className="px-3 py-2 font-mono text-[#111827]">
                                    {showDemoPasswords ? cred.initial_password : '••••••••••••••••'}
                                    {cred.must_change_password && (
                                      <span className="ml-2 text-[10px] font-sans font-semibold text-[#B45309]">
                                        (Must change on 1st login)
                                      </span>
                                    )}
                                  </td>
                                  <td className="px-3 py-2 text-right">
                                    <button
                                      type="button"
                                      onClick={async () => {
                                        try {
                                          await navigator.clipboard.writeText(
                                            `Email: ${cred.email}\nPassword: ${cred.initial_password}`
                                          );
                                          notify(`Copied credentials for ${cred.email}`);
                                        } catch {
                                          notify('Unable to copy to clipboard.', true);
                                        }
                                      }}
                                      className="inline-flex items-center gap-1 px-2 py-1 rounded border border-[#D1D5DB] hover:bg-[#F9FAFB] text-[#374151] font-semibold"
                                    >
                                      <Copy className="w-3 h-3" />
                                      Copy
                                    </button>
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {demoStatusError && (
                      <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
                        <span>Failed to load provisioning status: {demoStatusError}</span>
                        <button
                          type="button"
                          disabled={demoStatusLoading}
                          onClick={loadDemoProvisioningStatus}
                          className="px-3 py-1 rounded border border-[#FECACA] bg-white text-[#B91C1C] font-semibold hover:bg-[#FEF2F2]"
                        >
                          Retry Status Check
                        </button>
                      </div>
                    )}

                    <div className="overflow-x-auto border border-[#E5E7EB] rounded-lg">
                      <table className="w-full text-left text-xs">
                        <thead className="bg-[#F9FAFB] text-[#4B5563] border-b border-[#E5E7EB]">
                          <tr>
                            <th className="px-3 py-2 font-semibold">Email</th>
                            <th className="px-3 py-2 font-semibold">Role</th>
                            <th className="px-3 py-2 font-semibold">Employee ID</th>
                            <th className="px-3 py-2 font-semibold">Department</th>
                            <th className="px-3 py-2 font-semibold">Database Status</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#F3F4F6]">
                          {demoStatusLoading && demoDirectoryAccounts.length === 0 ? (
                            <tr>
                              <td colSpan={5} className="px-3 py-4 text-center text-[#6B7280]">
                                Loading live provisioning status from Django/MySQL...
                              </td>
                            </tr>
                          ) : demoStatusError && demoDirectoryAccounts.length === 0 ? (
                            <tr>
                              <td colSpan={5} className="px-3 py-4 text-center text-[#B91C1C]">
                                Unable to verify provisioning status. Use &ldquo;Retry Status Check&rdquo; above.
                              </td>
                            </tr>
                          ) : demoDirectoryAccounts.length === 0 ? (
                            <tr>
                              <td colSpan={5} className="px-3 py-4 text-center text-[#6B7280]">
                                No demo role directory records returned.
                              </td>
                            </tr>
                          ) : (
                            demoDirectoryAccounts.map((acct) => (
                              <tr key={acct.email}>
                                <td className="px-3 py-2 font-mono text-[#111827]">{acct.email}</td>
                                <td className="px-3 py-2 font-medium text-[#374151]">{acct.role}</td>
                                <td className="px-3 py-2 font-mono text-[#4B5563]">{acct.employee_id || '—'}</td>
                                <td className="px-3 py-2 text-[#4B5563]">{acct.department_name}</td>
                                <td className="px-3 py-2">
                                  {acct.is_provisioned ? (
                                    <span className="font-semibold text-[#15803D]">
                                      {acct.database_status ||
                                        `Provisioned in MySQL${acct.must_change_password ? ' (Password rotation required)' : ''}`}
                                    </span>
                                  ) : (
                                    <span className="font-semibold text-[#B45309]">
                                      {acct.database_status || 'Not Provisioned'}
                                    </span>
                                  )}
                                </td>
                              </tr>
                            ))
                          )}
                        </tbody>
                      </table>
                    </div>
                  </div>
                )}
              </div>
            </div>
          )}
        </main>
      </div>
    </div>
  );
}
