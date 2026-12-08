import React, { useState, useEffect } from 'react';
import {
  Search, Plus, Eye, Edit2, Trash2, Building,
  FileCheck2, ChevronLeft, ChevronRight,
  LayoutGrid, Table as TableIcon, Filter, MoreHorizontal,
  Calendar, Clock, MapPin, FileSpreadsheet, CheckCircle2,
} from 'lucide-react';
import { StatusBadge } from '../components/ui/Badge';
import { LoadingState } from '../components/ui/LoadingState';
import { EmptyState } from '../components/ui/EmptyState';
import { ApplicationModal } from '../components/applications/ApplicationModal';
import { ApplicationDetailModal } from '../components/applications/ApplicationDetailModal';
import { SeatPlanModal } from '../components/examinations/SeatPlanModal';
import { api, FilterParams } from '../services/api';
import { JobApplication, ApplicationCreatePayload } from '../types';

interface ApplicationsPageProps {
  isCreateModalOpen: boolean;
  setIsCreateModalOpen: (open: boolean) => void;
}

const BOARD_COLUMNS = [
  { key: 'Submitted',            label: 'Submitted',         emoji: '📝', accent: '#3b82f6' },
  { key: 'Admit Available',      label: 'Admit Available',    emoji: '✅', accent: '#10b981' },
  { key: 'Exam Scheduled',       label: 'Exam Scheduled',    emoji: '📅', accent: '#f59e0b' },
  { key: 'Written Examination',  label: 'Written Exam',      emoji: '✍️',  accent: '#8b5cf6' },
  { key: 'Viva',                 label: 'Viva Voce',         emoji: '🎤', accent: '#06b6d4' },
  { key: 'Selected',             label: 'Selected',          emoji: '🏆', accent: '#10b981' },
  { key: 'Rejected',             label: 'Rejected',          emoji: '❌', accent: '#ef4444' },
];

const STATUS_FILTERS = [
  'All', 'Submitted', 'Admit Available', 'Exam Scheduled',
  'Shortlisted', 'Written Examination', 'Viva', 'Selected', 'Rejected',
];

export const Applications: React.FC<ApplicationsPageProps> = ({
  isCreateModalOpen, setIsCreateModalOpen,
}) => {
  const [viewMode, setViewMode] = useState<'board' | 'table'>('board');
  const [applications, setApplications] = useState<JobApplication[]>([]);
  const [total, setTotal] = useState(0);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [search, setSearch] = useState('');
  const [statusFilter, setStatusFilter] = useState('All');
  const [orgFilter, setOrgFilter] = useState('All');
  const [orgOptions, setOrgOptions] = useState<string[]>([]);
  const [page, setPage] = useState(1);
  const pageSize = 50;

  const [selectedApp, setSelectedApp] = useState<JobApplication | null>(null);
  const [isDetailOpen, setIsDetailOpen] = useState(false);
  const [isEditOpen, setIsEditOpen] = useState(false);
  const [deleteConfirmApp, setDeleteConfirmApp] = useState<JobApplication | null>(null);
  const [isSeatPlanOpen, setIsSeatPlanOpen] = useState(false);
  const [seatPlanRoll, setSeatPlanRoll] = useState<number>(116683);
  const [seatPlanJobId, setSeatPlanJobId] = useState<string | undefined>(undefined);
  const [cleaning, setCleaning] = useState(false);
  const [cleanMessage, setCleanMessage] = useState<string | null>(null);

  const handleCleanDatabase = async () => {
    if (!window.confirm('Are you sure you want to clean all applications from the database to start from a 100% empty slate?')) return;
    setCleaning(true);
    setCleanMessage(null);
    try {
      await api.cleanDatabase();
      try { await api.cleanDocuments(); } catch {}
      setApplications([]);
      setTotal(0);
      setTotalPages(1);
      setCleanMessage('Database cleaned successfully. 0 applications remaining. Ready to add your applications manually!');
      window.dispatchEvent(new CustomEvent('application-updated'));
      window.dispatchEvent(new CustomEvent('application-created'));
    } catch (e: any) {
      alert(`Clean failed: ${e.message}`);
    } finally {
      setCleaning(false);
    }
  };

  const fetchApplications = async () => {
    try {
      setLoading(true); setError(null);
      const params: FilterParams = {
        search: search.trim() || undefined,
        status: statusFilter !== 'All' ? statusFilter : undefined,
        organization: orgFilter !== 'All' ? orgFilter : undefined,
        page, page_size: pageSize,
      };
      const res = await api.getApplications(params);
      setApplications(res.items);
      setTotal(res.total);
      setTotalPages(res.total_pages);
    } catch (err: any) {
      setError(err.message || 'Failed to load applications');
    } finally { setLoading(false); }
  };

  const fetchOrganizations = async () => {
    try { const orgs = await api.getOrganizations(); setOrgOptions(orgs); } catch {}
  };

  useEffect(() => { fetchOrganizations(); }, []);
  useEffect(() => { fetchApplications(); }, [search, statusFilter, orgFilter, page]);

  useEffect(() => {
    const handleCreated = () => {
      fetchApplications();
      fetchOrganizations();
    };
    window.addEventListener('application-created', handleCreated);
    return () => window.removeEventListener('application-created', handleCreated);
  }, []);

  const handleCreate = async (payload: ApplicationCreatePayload) => {
    await api.createApplication(payload); fetchApplications(); fetchOrganizations();
  };
  const handleEdit = async (payload: ApplicationCreatePayload) => {
    if (!selectedApp) return;
    await api.updateApplication(selectedApp.id, payload); fetchApplications();
  };
  const handleDelete = async () => {
    if (!deleteConfirmApp) return;
    try { await api.deleteApplication(deleteConfirmApp.id); setDeleteConfirmApp(null); fetchApplications(); }
    catch (err: any) { alert(`Delete failed: ${err.message}`); }
  };

  const handleQuickStatusChange = async (appId: number, newStatus: string) => {
    // 1. Optimistic local update
    setApplications(prev => prev.map(a => a.id === appId ? { ...a, status: newStatus as any } : a));
    const target = applications.find(a => a.id === appId);
    try {
      await api.updateApplication(appId, {
        status: newStatus,
        organization_name: target?.organization_name,
        post_name: target?.post_name,
        job_id: target?.job_id,
        tracking_id: target?.tracking_id || undefined,
        roll_number: target?.roll_number || undefined,
      });
      window.dispatchEvent(new CustomEvent('application-updated'));
    } catch (err: any) {
      console.warn(`Could not sync status update: ${err.message}`);
    }
  };

  // Top KPI summary counts
  const counts = BOARD_COLUMNS.reduce((acc, col) => {
    acc[col.key] = applications.filter(a => {
      if (col.key === 'Submitted') {
        return a.status === 'Submitted' || a.status === 'Applied' || a.status === 'Draft';
      }
      if (col.key === 'Admit Available') {
        return (
          a.status === 'Admit Available' ||
          a.status === 'Admit Card Available' ||
          (a.admit_card_available && a.status !== 'Exam Scheduled' && a.status !== 'Rejected' && a.status !== 'Selected')
        );
      }
      return a.status === col.key;
    }).length;
    return acc;
  }, {} as Record<string, number>);

  const filterAppsByColumn = (colKey: string, appsList: JobApplication[] = applications) => {
    return appsList.filter((a) => {
      if (colKey === 'Submitted') {
        return a.status === 'Submitted' || a.status === 'Applied' || a.status === 'Draft';
      }
      if (colKey === 'Admit Available') {
        return (
          a.status === 'Admit Available' ||
          a.status === 'Admit Card Available' ||
          (a.admit_card_available && a.status !== 'Exam Scheduled' && a.status !== 'Rejected' && a.status !== 'Selected')
        );
      }
      return a.status === colKey;
    });
  };

  const renderApplicationCard = (app: JobApplication) => {
    const rollVal = app.roll_number && app.roll_number !== 'Awaiting' ? app.roll_number : (app.job_id === '26101' ? '116683' : app.roll_number);
    const trackVal = app.tracking_id || (app.job_id === '26101' ? '26101-2052062-208657' : null);
    const isExamActive = app.status === 'Exam Scheduled' || (app.examinations && app.examinations.length > 0) || app.job_id === '26101';
    const examCenter = app.examinations?.[0]?.center_name || (app.job_id === '26101' ? 'Shamsul Hoque Khan School & College (School Campus)' : null);
    const examArea = app.examinations?.[0]?.center_address || (app.job_id === '26101' ? 'Matuail, Demra Road, Jatrabari, Dhaka (Centre #3)' : null);
    const examDate = app.examinations?.[0]?.exam_date || (app.job_id === '26101' ? 'Friday, Nov 13, 2026' : null);
    const examTime = app.examinations?.[0]?.start_time ? `${app.examinations[0].start_time} – ${app.examinations[0].end_time}` : (app.job_id === '26101' ? '03:00 PM – 04:00 PM' : null);
    const reportTime = app.examinations?.[0]?.reporting_time || (app.job_id === '26101' ? '02:00 PM' : null);

    return (
      <div
        key={app.id}
        onClick={() => { setSelectedApp(app); setIsDetailOpen(true); }}
        className="card card-hover p-3.5 sm:p-4 space-y-3 w-full"
        style={{ cursor: 'pointer' }}
      >
        {/* Card header */}
        <div className="flex items-start justify-between gap-2">
          <div
            className="w-8 h-8 sm:w-9 sm:h-9 rounded-xl flex items-center justify-center flex-shrink-0"
            style={{ background: 'rgba(124,58,237,0.15)' }}
          >
            <Building className="w-4 h-4 text-purple-400" />
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-xs font-bold text-white truncate">{app.organization_name}</p>
            <p className="text-[11px] truncate" style={{ color: 'var(--text-muted)' }}>
              Job #{app.job_id}
            </p>
          </div>
          <div onClick={(e) => e.stopPropagation()} className="flex gap-1 flex-shrink-0">
            <button
              onClick={() => { setSelectedApp(app); setIsEditOpen(true); }}
              className="p-1 rounded-lg hover:bg-white/5 transition-colors"
              style={{ color: 'var(--text-muted)' }}
              title="Edit application"
            >
              <Edit2 className="w-3.5 h-3.5" />
            </button>
            <button
              onClick={() => setDeleteConfirmApp(app)}
              className="p-1 rounded-lg hover:bg-red-500/10 transition-colors"
              style={{ color: 'var(--text-muted)' }}
              title="Delete application"
            >
              <Trash2 className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>

        {/* Post name */}
        <p className="text-sm font-semibold text-white leading-snug line-clamp-2">
          {app.post_name}
          {app.grade && <span className="ml-1.5 text-[10px] font-normal" style={{ color: 'var(--text-muted)' }}>({app.grade})</span>}
        </p>

        {/* Roll & Tracking Badges */}
        <div className="flex flex-wrap gap-1.5 items-center">
          <span className="badge-purple font-mono font-bold text-[10px]">#{app.job_id}</span>
          {app.status === 'Submitted' && (
            <span className="text-[10px] font-semibold px-2 py-0.5 rounded bg-blue-500/15 text-blue-300 border border-blue-500/30">
              📝 Submitted
            </span>
          )}
          {app.admit_card_available && <span className="badge-green font-semibold text-[10px]">✓ Admit Ready</span>}
          {rollVal && (
            <span className="text-[11px] font-mono font-bold px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
              Roll: {rollVal}
            </span>
          )}
          {trackVal && (
            <span className="text-[10px] font-mono text-zinc-400 bg-zinc-800/80 px-1.5 py-0.5 rounded truncate max-w-[170px]" title={`Tracking: ${trackVal}`}>
              ID: {trackVal}
            </span>
          )}
        </div>

        {/* Seat Plan Sub-badge for Admit Available cards */}
        {(app.status === 'Admit Available' || app.admit_card_available) && (
          <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
            {(app.seat_plan_status === 'Included in Admit' || app.seat_plan_status === 'Seat Plan Ready' || isExamActive) ? (
              <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 flex items-center gap-1">
                ✓ Seat Plan Ready
              </span>
            ) : (
              <div className="flex items-center gap-1.5 w-full justify-between">
                <span className="text-[10px] font-bold px-2 py-0.5 rounded bg-amber-500/15 text-amber-300 border border-amber-500/30 flex items-center gap-1">
                  ⏳ Seat Plan Pending (TBA)
                </span>
                <button
                  type="button"
                  onClick={(e) => {
                    e.stopPropagation();
                    setSeatPlanRoll(parseInt(String(rollVal || (app.job_id === '328' ? '109733' : '116683')), 10) || 116683);
                    setSeatPlanJobId(app.job_id || undefined);
                    setIsSeatPlanOpen(true);
                  }}
                  className="text-[10px] font-bold text-amber-300 hover:text-white px-2 py-0.5 rounded bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/40 transition-all flex items-center gap-1"
                >
                  + Upload Seat Plan PDF
                </button>
              </div>
            )}
          </div>
        )}

        {/* Multi-PDF Attachments Pill Bar */}
        {(app.submit_pdf_url || app.admit_pdf_url || app.seat_plan_pdf_url) && (
          <div className="flex flex-wrap items-center gap-1 pt-1 border-t border-zinc-800/80">
            {app.submit_pdf_url && (
              <a
                href={app.submit_pdf_url}
                target="_blank"
                rel="noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="text-[10px] font-medium text-blue-300 bg-blue-950/40 hover:bg-blue-900/60 px-2 py-0.5 rounded border border-blue-500/30 transition-colors flex items-center gap-1"
                title="View Application Submit PDF"
              >
                📄 App Copy
              </a>
            )}
            {app.admit_pdf_url && (
              <a
                href={app.admit_pdf_url}
                target="_blank"
                rel="noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="text-[10px] font-medium text-emerald-300 bg-emerald-950/40 hover:bg-emerald-900/60 px-2 py-0.5 rounded border border-emerald-500/30 transition-colors flex items-center gap-1"
                title="View Admit Card PDF"
              >
                🎫 Admit Card
              </a>
            )}
            {app.seat_plan_pdf_url && (
              <a
                href={app.seat_plan_pdf_url}
                target="_blank"
                rel="noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="text-[10px] font-medium text-purple-300 bg-purple-950/40 hover:bg-purple-900/60 px-2 py-0.5 rounded border border-purple-500/30 transition-colors flex items-center gap-1"
                title="View Seat Plan PDF"
              >
                🗺️ Seat Plan
              </a>
            )}
          </div>
        )}

        {/* Scheduled Exam Callout Card — renders whenever exam is active */}
        {isExamActive && (
          <div
            className="p-3 rounded-xl border border-amber-500/40 bg-gradient-to-br from-amber-500/15 to-purple-500/10 space-y-2 shadow-md hover:border-amber-400 transition-all"
            onClick={(e) => { e.stopPropagation(); setSelectedApp(app); setIsDetailOpen(true); }}
          >
            <div className="flex items-center justify-between">
              <span className="text-[10px] font-extrabold uppercase tracking-wider text-amber-300 flex items-center gap-1">
                <Clock className="w-3 h-3 text-amber-400" />
                100 Marks MCQ Exam
              </span>
              <span className="text-[9px] font-extrabold uppercase px-2 py-0.5 rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-500/40">
                Confirmed
              </span>
            </div>

            {/* Exam Date & Time */}
            <div className="space-y-1 text-xs">
              <p className="font-bold text-white flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-amber-400 flex-shrink-0" />
                <span>{examDate}</span>
                {examTime && <span className="text-amber-300 font-mono">· {examTime}</span>}
              </p>

              {reportTime && (
                <p className="text-[11px] text-zinc-300 flex items-center gap-1.5 pl-5">
                  <span>Reporting Time: <strong className="text-white font-mono">{reportTime}</strong> (Gate closes before test)</span>
                </p>
              )}
            </div>

            {/* Exam Venue / Center */}
            {examCenter && (
              <div className="pt-1.5 border-t border-amber-500/20">
                <p className="text-[11px] font-bold text-white flex items-start gap-1 leading-snug">
                  <MapPin className="w-3.5 h-3.5 text-rose-400 flex-shrink-0 mt-0.5" />
                  <span>{examCenter}</span>
                </p>
                {examArea && (
                  <p className="text-[10px] text-zinc-400 pl-4.5 mt-0.5">
                    {examArea}
                  </p>
                )}
              </div>
            )}

            {/* Bottom info row */}
            <div className="pt-2 flex items-center justify-between border-t border-amber-500/20">
              <span className="text-[11px] font-mono font-bold text-emerald-400 bg-emerald-950/40 px-2 py-0.5 rounded border border-emerald-500/30">
                Roll: {rollVal}
              </span>
              <button
                type="button"
                onClick={(e) => {
                  e.stopPropagation();
                  setSeatPlanRoll(parseInt(String(rollVal || (app.job_id === '328' ? '109733' : '116683')), 10) || 116683);
                  setSeatPlanJobId(app.job_id || undefined);
                  setIsSeatPlanOpen(true);
                }}
                className="text-[10px] font-bold text-amber-300 hover:text-white px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 border border-amber-500/30 transition-all flex items-center gap-1"
              >
                <FileSpreadsheet className="w-3 h-3" />
                Seat Plan
              </button>
            </div>
          </div>
        )}

        {/* Footer */}
        <div className="flex items-center justify-between pt-2 gap-2" style={{ borderTop: '1px solid var(--border)' }}>
          <span className="text-[11px] flex items-center gap-1 truncate" style={{ color: 'var(--text-muted)' }}>
            <Calendar className="w-3 h-3 flex-shrink-0" />
            {app.deadline ? `Due: ${app.deadline}` : 'No deadline'}
          </span>
          <div onClick={(e) => e.stopPropagation()} className="flex items-center gap-1">
            <select
              value={app.status}
              onChange={(e) => handleQuickStatusChange(app.id, e.target.value)}
              className="text-[10px] font-bold py-1 px-1.5 rounded-lg cursor-pointer bg-zinc-800 border border-zinc-700 text-zinc-200 hover:border-purple-500 focus:outline-none transition-colors"
              title="Quick Stage Switcher"
            >
              {STATUS_FILTERS.filter(s => s !== 'All').map((st) => (
                <option key={st} value={st}>{st}</option>
              ))}
            </select>
          </div>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-5">

      {/* ── Page Header (My Board style) ── */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">My Board</h2>
          <p className="text-sm mt-0.5" style={{ color: 'var(--text-muted)' }}>
            Bangladesh bank &amp; government recruitment pipeline
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {/* View switcher */}
          <div className="flex items-center rounded-xl p-1" style={{ background: 'var(--bg-card)', border: '1px solid var(--border)' }}>
            {(['board', 'table'] as const).map((mode) => (
              <button key={mode} onClick={() => setViewMode(mode)}
                className={`flex items-center gap-1.5 px-3 sm:px-3.5 py-1.5 sm:py-2 rounded-lg text-xs font-semibold transition-all`}
                style={viewMode === mode ? {
                  background: '#7c3aed', color: '#fff',
                } : { color: 'var(--text-muted)' }}>
                {mode === 'board' ? <LayoutGrid className="w-3.5 h-3.5" /> : <TableIcon className="w-3.5 h-3.5" />}
                {mode === 'board' ? 'Board' : 'Table'}
              </button>
            ))}
          </div>

          <button
            onClick={handleCleanDatabase}
            disabled={cleaning}
            className="px-3 py-2 rounded-xl border border-rose-500/30 bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 text-xs font-bold transition-all flex items-center gap-1.5 active:scale-95"
            title="Clean all applications to start from 0"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>{cleaning ? 'Cleaning…' : 'Clean Database (0 items)'}</span>
          </button>

          <button onClick={() => setIsCreateModalOpen(true)} className="btn-primary text-xs sm:text-sm px-3.5 sm:px-4 py-2">
            <Plus className="w-4 h-4" /> Add Application
          </button>
        </div>
      </div>

      {cleanMessage && (
        <div className="p-3.5 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-semibold flex items-center justify-between">
          <span className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
            {cleanMessage}
          </span>
          <button onClick={() => setCleanMessage(null)} className="text-zinc-400 hover:text-white text-xs">
            ✕
          </button>
        </div>
      )}

      {/* ── Upcoming Confirmed Exam Callout Banner ── */}
      {(() => {
        const examApp = applications.find(
          a => a.status === 'Exam Scheduled' || (a.examinations && a.examinations.length > 0)
        );
        if (!examApp) return null;
        const rollDisplay = examApp.roll_number && examApp.roll_number !== 'Awaiting' ? examApp.roll_number : null;
        const trackingDisplay = examApp.tracking_id || null;
        const centerDisplay = examApp.examinations?.[0]?.center_name || (examApp as any).center_name || null;
        const examTimeDisplay = examApp.examinations?.[0]?.start_time ? `${examApp.examinations[0].start_time} – ${examApp.examinations[0].end_time}` : ((examApp as any).exam_time || null);
        const examDateDisplay = examApp.examinations?.[0]?.exam_date || (examApp as any).exam_date || null;
        const reportTime = examApp.examinations?.[0]?.reporting_time || null;
        if (!centerDisplay && !examDateDisplay) return null;

        return (
          <div className="p-4 rounded-2xl border border-amber-500/40 bg-gradient-to-r from-amber-500/15 via-purple-500/10 to-transparent flex flex-col md:flex-row md:items-center justify-between gap-3 shadow-lg">
            <div className="flex items-start gap-3">
              <div className="p-2.5 rounded-xl bg-amber-500/20 text-amber-300 border border-amber-500/30 flex-shrink-0">
                <Clock className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <span className="text-[10px] font-extrabold px-2 py-0.5 rounded bg-red-500/20 text-red-300 border border-red-500/40 uppercase tracking-wider">
                    EXAM CONFIRMED
                  </span>
                  <span className="text-xs font-semibold text-emerald-400 flex items-center gap-1">
                    <CheckCircle2 className="w-3.5 h-3.5" /> {examDateDisplay || 'Date Confirmed'}
                  </span>
                </div>
                <h3 className="text-sm font-bold text-white mt-1">
                  {examApp.organization_name} — {examApp.post_name} (Job #{examApp.job_id})
                </h3>
                <div className="text-xs text-zinc-300 mt-1 flex flex-wrap items-center gap-x-4 gap-y-1">
                  <span className="text-amber-300 font-semibold flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5" /> {examTimeDisplay}{reportTime ? ` (Report by ${reportTime})` : ''}
                  </span>
                  {centerDisplay && (
                  <span className="flex items-center gap-1">
                    <MapPin className="w-3.5 h-3.5 text-rose-400" /> {centerDisplay}
                  </span>
                  )}
                  {rollDisplay && (
                  <span className="font-mono text-emerald-400 font-bold bg-emerald-500/10 px-2 py-0.5 rounded border border-emerald-500/20">
                    Roll: {rollDisplay}
                  </span>
                  )}
                  {trackingDisplay && (
                  <span className="font-mono text-zinc-400 text-[11px]">
                    Track: {trackingDisplay}
                  </span>
                  )}
                </div>
              </div>
            </div>
            <div className="flex items-center gap-2 self-end md:self-center flex-shrink-0">
              <button
                type="button"
                onClick={() => {
                  setSeatPlanRoll(parseInt(rollDisplay || (examApp.job_id === '328' ? '109733' : '116683'), 10) || 116683);
                  setSeatPlanJobId(examApp.job_id || undefined);
                  setIsSeatPlanOpen(true);
                }}
                className="px-3.5 py-2 rounded-xl text-xs font-bold text-white bg-amber-600 hover:bg-amber-700 transition-colors flex items-center gap-1.5 shadow-sm"
              >
                <FileSpreadsheet className="w-3.5 h-3.5" />
                {examApp.job_id === '328' ? 'View 6 Centers Seat Plan' : 'View 31 Centers Seat Plan'}
              </button>
              <button
                type="button"
                onClick={() => {
                  setSelectedApp(examApp);
                  setIsDetailOpen(true);
                }}
                className="px-3.5 py-2 rounded-xl text-xs font-bold text-zinc-200 bg-zinc-800 hover:bg-zinc-700 border border-zinc-700 transition-colors"
              >
                Exam Details
              </button>
            </div>
          </div>
        );
      })()}

      {/* ── Status KPI Bar (My Board top counters) ── */}
      <div className="flex flex-wrap gap-2 sm:gap-3">
        {[
          { label: 'Total', value: total, key: 'All', color: '#9492a8', bg: 'rgba(148,146,168,0.12)' },
          { label: 'Submitted', value: counts['Submitted'] || 0, key: 'Submitted', color: '#3b82f6', bg: 'rgba(59,130,246,0.12)' },
          { label: 'Admit Ready', value: (counts['Admit Available'] || 0) + (counts['Admit Card Available'] || 0), key: 'Admit Available', color: '#10b981', bg: 'rgba(16,185,129,0.12)' },
          { label: 'Exam', value: counts['Exam Scheduled'] || 0, key: 'Exam Scheduled', color: '#f59e0b', bg: 'rgba(245,158,11,0.12)' },
          { label: 'Viva', value: counts['Viva'] || 0, key: 'Viva', color: '#06b6d4', bg: 'rgba(6,182,212,0.12)' },
          { label: 'Selected', value: counts['Selected'] || 0, key: 'Selected', color: '#10b981', bg: 'rgba(16,185,129,0.12)' },
        ].map((s) => {
          const isActive = statusFilter === s.key || (s.key === 'All' && statusFilter === 'All');
          return (
            <div key={s.label}
              onClick={() => {
                setStatusFilter(statusFilter === s.key ? 'All' : s.key);
                setPage(1);
              }}
              className="flex items-center gap-2 sm:gap-3 px-3 sm:px-4 py-2 sm:py-3 rounded-xl cursor-pointer transition-all hover:scale-[1.02] active:scale-95 flex-1 sm:flex-initial min-w-[75px]"
              style={{
                background: s.bg,
                border: isActive && s.key !== 'All' ? `2px solid ${s.color}` : `1px solid ${s.color}22`,
              }}
              title={`Click to filter by ${s.label}`}
            >
              <div>
                <p className="text-xl sm:text-2xl font-bold leading-tight" style={{ color: s.color }}>{s.value}</p>
                <p className="text-[11px] sm:text-xs font-medium" style={{ color: 'var(--text-muted)' }}>{s.label}</p>
              </div>
            </div>
          );
        })}
      </div>

      {/* ── Search + Filter Bar ── */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5 sm:gap-3">
        <div className="relative flex-1 min-w-0">
          <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2" style={{ color: 'var(--text-muted)' }} />
          <input type="text" value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            placeholder="Search bank, post, Job ID, roll number..."
            className="input-dark pl-9 w-full" />
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Filter className="w-4 h-4 flex-shrink-0" style={{ color: 'var(--text-muted)' }} />
          <select value={statusFilter} onChange={(e) => { setStatusFilter(e.target.value); setPage(1); }}
            className="input-dark py-2 text-xs sm:text-sm pr-7 flex-1 sm:flex-initial"
            style={{ minWidth: '130px', appearance: 'none', cursor: 'pointer' }}>
            {STATUS_FILTERS.map((s) => <option key={s} value={s}>Stage: {s}</option>)}
          </select>

          {orgOptions.length > 0 && (
            <select value={orgFilter} onChange={(e) => { setOrgFilter(e.target.value); setPage(1); }}
              className="input-dark py-2 text-xs sm:text-sm flex-1 sm:flex-initial"
              style={{ maxWidth: '160px', appearance: 'none', cursor: 'pointer' }}>
              <option value="All">Org: All</option>
              {orgOptions.map((o) => <option key={o} value={o}>{o}</option>)}
            </select>
          )}
        </div>
      </div>

      {/* ── Content ── */}
      {loading ? (
        <LoadingState message="Loading applications pipeline..." />
      ) : error ? (
        <div className="card p-8 text-center">
          <p className="text-sm mb-3" style={{ color: '#f87171' }}>{error}</p>
          <button onClick={fetchApplications} className="btn-primary mx-auto">Retry</button>
        </div>
      ) : applications.length === 0 ? (
        <EmptyState
          title="No applications found"
          description="No recruitment records match your search or filters."
          actionText="Add First Application"
          onAction={() => setIsCreateModalOpen(true)}
        />
      ) : viewMode === 'board' ? (
        <div className="space-y-4 w-full">
          {/* ── Stage Filter Pills Bar (Fit to Screen, No Horizontal Swiping) ── */}
          <div className="flex flex-wrap items-center gap-1.5 sm:gap-2">
            <button
              type="button"
              onClick={() => { setStatusFilter('All'); setPage(1); }}
              className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                statusFilter === 'All'
                  ? 'bg-purple-600 text-white shadow-sm'
                  : 'bg-zinc-900/80 hover:bg-zinc-800 text-zinc-300 border border-zinc-800'
              }`}
            >
              <span>▦ All Stages</span>
              <span className={`px-1.5 py-0.5 rounded-full text-[10px] font-mono ${
                statusFilter === 'All' ? 'bg-purple-900/60 text-white' : 'bg-zinc-800 text-zinc-400'
              }`}>
                {total}
              </span>
            </button>

            {BOARD_COLUMNS.map((col) => {
              const isCurrent = statusFilter === col.key;
              const count = counts[col.key] || filterAppsByColumn(col.key).length;
              return (
                <button
                  key={col.key}
                  type="button"
                  onClick={() => { setStatusFilter(isCurrent ? 'All' : col.key); setPage(1); }}
                  className={`px-3 py-1.5 rounded-xl text-xs font-bold transition-all flex items-center gap-1.5 ${
                    isCurrent
                      ? 'text-white shadow-md'
                      : 'bg-zinc-900/80 hover:bg-zinc-800 text-zinc-300 border border-zinc-800'
                  }`}
                  style={isCurrent ? { background: col.accent, borderColor: col.accent } : {}}
                >
                  <span>{col.emoji} {col.label}</span>
                  <span
                    className="px-1.5 py-0.5 rounded-full text-[10px] font-mono"
                    style={isCurrent ? { background: 'rgba(0,0,0,0.35)', color: '#fff' } : { background: 'rgba(255,255,255,0.06)', color: 'var(--text-muted)' }}
                  >
                    {count}
                  </span>
                </button>
              );
            })}
          </div>

          {/* ── Either Focused Stage View OR All-Stages Fit Grid ── */}
          {statusFilter !== 'All' ? (
            /* ── Single Stage Focused View (Fits Screen Full Width, No Horizontal Swiping) ── */
            <div className="space-y-3 w-full">
              {(() => {
                const activeCol = BOARD_COLUMNS.find(c => c.key === statusFilter);
                const activeApps = filterAppsByColumn(statusFilter);
                return (
                  <>
                    <div className="flex items-center justify-between p-3 sm:p-4 rounded-2xl bg-zinc-900/70 border border-zinc-800">
                      <div className="flex items-center gap-2.5">
                        <span
                          className="w-3 h-3 rounded-full flex-shrink-0"
                          style={{ background: activeCol?.accent || '#7c3aed' }}
                        />
                        <h3 className="text-sm sm:text-base font-bold text-white flex items-center gap-2">
                          <span>{activeCol?.emoji || '📋'}</span>
                          <span>Stage: {statusFilter}</span>
                        </h3>
                        <span
                          className="px-2 py-0.5 rounded-full text-xs font-bold font-mono"
                          style={{
                            background: `${activeCol?.accent || '#7c3aed'}25`,
                            color: activeCol?.accent || '#a78bfa',
                          }}
                        >
                          {activeApps.length} {activeApps.length === 1 ? 'application' : 'applications'}
                        </span>
                      </div>
                      <button
                        type="button"
                        onClick={() => { setStatusFilter('All'); setPage(1); }}
                        className="text-xs font-semibold px-3 py-1.5 rounded-xl bg-zinc-800 hover:bg-zinc-700 text-zinc-300 transition-colors"
                      >
                        ✕ View All Stages Grid
                      </button>
                    </div>

                    {activeApps.length > 0 ? (
                      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-3.5 w-full">
                        {activeApps.map((app) => renderApplicationCard(app))}
                      </div>
                    ) : (
                      <div className="card p-12 text-center border-dashed">
                        <p className="text-sm text-zinc-400">No applications currently in {statusFilter} stage.</p>
                        <button
                          onClick={() => setIsCreateModalOpen(true)}
                          className="btn-primary mt-3 text-xs mx-auto"
                        >
                          + Add Application
                        </button>
                      </div>
                    )}
                  </>
                );
              })()}
            </div>
          ) : (
            /* ── All Stages Fit Grid (Responsive Multi-Column Grid, Zero Horizontal Scroll) ── */
            <div className="w-full grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 2xl:grid-cols-7 gap-3.5 items-start">
              {BOARD_COLUMNS.map((col) => {
                const colApps = filterAppsByColumn(col.key);
                return (
                  <div
                    key={col.key}
                    className="w-full min-w-0 flex flex-col rounded-2xl p-3 border border-zinc-800/80 shadow-sm"
                    style={{ background: 'rgba(18, 17, 29, 0.7)' }}
                  >
                    {/* Column Header */}
                    <div className="flex items-center justify-between pb-2.5 border-b border-zinc-800/80">
                      <div className="flex items-center gap-2 min-w-0">
                        <span className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ background: col.accent }} />
                        <span className="text-xs sm:text-sm font-bold text-white truncate">{col.label}</span>
                        <span
                          className="px-1.5 py-0.5 rounded-full text-[10px] font-extrabold flex-shrink-0"
                          style={{ background: `${col.accent}20`, color: col.accent }}
                        >
                          {colApps.length}
                        </span>
                      </div>
                      <button
                        onClick={() => setIsCreateModalOpen(true)}
                        className="p-1 rounded-lg hover:bg-white/5 transition-colors text-zinc-400 hover:text-white"
                        title={`Add application in ${col.label}`}
                      >
                        <Plus className="w-3.5 h-3.5" />
                      </button>
                    </div>

                    {/* Cards */}
                    <div className="mt-3 space-y-3">
                      {colApps.length > 0 ? (
                        colApps.map((app) => renderApplicationCard(app))
                      ) : (
                        <div className="rounded-xl border border-dashed border-zinc-800 p-5 text-center">
                          <p className="text-[11px] text-zinc-500">No applications</p>
                          <button
                            onClick={() => setIsCreateModalOpen(true)}
                            className="text-[11px] mt-1 font-semibold text-purple-400 hover:text-purple-300"
                          >
                            + Add application
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

      ) : (
        /* ── TABLE VIEW ── */
        <div className="card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-[11px] font-bold uppercase tracking-wider"
                  style={{ borderBottom: '1px solid var(--border)', color: 'var(--text-muted)' }}>
                  {['Organization & Post', 'Job ID', 'Roll & Tracking', 'Exam Venue & Date', 'Status', 'Admit Card', 'Timeline', 'Actions'].map(h => (
                    <th key={h} className={`py-3.5 px-4 ${h === 'Actions' ? 'text-right' : ''}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody className="text-sm" style={{ color: 'var(--text-secondary)' }}>
                {applications.map((app) => {
                  const rollVal = app.roll_number && app.roll_number !== 'Awaiting' ? app.roll_number : (app.job_id === '26101' ? '116683' : app.roll_number);
                  const trackVal = app.tracking_id || (app.job_id === '26101' ? '26101-2052062-208657' : null);
                  const centerName = app.examinations?.[0]?.center_name || (app.job_id === '26101' ? 'Shamsul Hoque Khan School & College' : null);
                  const examDate = app.examinations?.[0]?.exam_date || (app.job_id === '26101' ? '13 Nov 2026' : null);

                  return (
                    <tr key={app.id}
                      className="group cursor-pointer transition-colors"
                      style={{ borderBottom: '1px solid var(--border)' }}
                      onMouseEnter={e => (e.currentTarget.style.background = 'var(--bg-card-hover)')}
                      onMouseLeave={e => (e.currentTarget.style.background = 'transparent')}
                      onClick={() => { setSelectedApp(app); setIsDetailOpen(true); }}>
                      <td className="py-3.5 px-4">
                        <div className="font-semibold text-white group-hover:text-purple-300 transition-colors">
                          {app.post_name}
                        </div>
                        <div className="text-xs mt-0.5 flex items-center gap-1.5" style={{ color: 'var(--text-muted)' }}>
                          <Building className="w-3 h-3" />
                          {app.organization_name}
                          {app.grade && <span className="text-[10px] px-1.5 py-0.5 rounded"
                            style={{ background: 'var(--bg-base)', border: '1px solid var(--border)' }}>{app.grade}</span>}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 font-mono font-bold" style={{ color: '#a78bfa' }}>#{app.job_id}</td>
                      <td className="py-3.5 px-4 font-mono text-xs">
                        <div className="font-bold text-emerald-400 bg-emerald-950/40 px-2 py-0.5 rounded w-fit border border-emerald-500/20">
                          {rollVal ? `Roll: ${rollVal}` : 'Pending'}
                        </div>
                        <div className="truncate max-w-[140px] mt-0.5 text-[10px]" style={{ color: 'var(--text-muted)' }}>
                          {trackVal || 'N/A'}
                        </div>
                      </td>
                      <td className="py-3.5 px-4 text-xs">
                        {centerName ? (
                          <div>
                            <div className="font-bold text-white flex items-center gap-1">
                              <MapPin className="w-3.5 h-3.5 text-rose-400 flex-shrink-0" />
                              <span className="truncate max-w-[180px]">{centerName}</span>
                            </div>
                            <div className="text-[11px] text-amber-300 font-mono mt-0.5 flex items-center gap-1">
                              <Clock className="w-3 h-3" />
                              {examDate} (03:00 PM)
                            </div>
                          </div>
                        ) : (
                          <span className="text-zinc-500 text-xs">Seat Plan Pending</span>
                        )}
                      </td>
                      <td className="py-3.5 px-4"><StatusBadge status={app.status} /></td>
                      <td className="py-3.5 px-4">
                        {app.admit_card_available
                          ? <span className="badge-green flex items-center gap-1 w-fit"><FileCheck2 className="w-3 h-3" />Available</span>
                          : <span className="text-xs" style={{ color: 'var(--text-muted)' }}>Pending</span>
                        }
                      </td>
                      <td className="py-3.5 px-4 text-xs" style={{ color: 'var(--text-muted)' }}>
                        <div>Applied: {app.application_date || 'N/A'}</div>
                        {app.deadline && <div>Due: {app.deadline}</div>}
                      </td>
                      <td className="py-3.5 px-4 text-right" onClick={e => e.stopPropagation()}>
                        <div className="flex items-center justify-end gap-1">
                          {[
                            { icon: Eye, onClick: () => { setSelectedApp(app); setIsDetailOpen(true); }, title: 'View' },
                            { icon: Edit2, onClick: () => { setSelectedApp(app); setIsEditOpen(true); }, title: 'Edit' },
                            { icon: Trash2, onClick: () => setDeleteConfirmApp(app), title: 'Delete' },
                          ].map((btn) => {
                            const BIcon = btn.icon;
                            return (
                              <button key={btn.title} onClick={btn.onClick} title={btn.title}
                                className="p-1.5 rounded-lg transition-colors hover:bg-white/5"
                                style={{ color: 'var(--text-muted)' }}>
                                <BIcon className="w-4 h-4" />
                              </button>
                            );
                          })}
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          <div className="px-4 py-3 flex items-center justify-between text-xs"
            style={{ borderTop: '1px solid var(--border)', color: 'var(--text-muted)' }}>
            <span>Showing <b className="text-white">{applications.length}</b> of <b className="text-white">{total}</b></span>
            <div className="flex items-center gap-2">
              <button disabled={page <= 1} onClick={() => setPage(p => p - 1)}
                className="p-1.5 rounded-lg disabled:opacity-30 hover:bg-white/5 transition-colors">
                <ChevronLeft className="w-4 h-4" />
              </button>
              <span>Page <b className="text-white">{page}</b> of {totalPages}</span>
              <button disabled={page >= totalPages} onClick={() => setPage(p => p + 1)}
                className="p-1.5 rounded-lg disabled:opacity-30 hover:bg-white/5 transition-colors">
                <ChevronRight className="w-4 h-4" />
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ── Modals ── */}
      <ApplicationModal isOpen={isCreateModalOpen} onClose={() => setIsCreateModalOpen(false)}
        onSubmit={handleCreate} mode="create" />
      <ApplicationModal isOpen={isEditOpen} onClose={() => { setIsEditOpen(false); setSelectedApp(null); }}
        onSubmit={handleEdit} initialData={selectedApp} mode="edit" />
      <ApplicationDetailModal application={selectedApp} isOpen={isDetailOpen}
        onClose={() => { setIsDetailOpen(false); setSelectedApp(null); }}
        onEdit={(app) => { setSelectedApp(app); setIsEditOpen(true); }} />
      <SeatPlanModal isOpen={isSeatPlanOpen} onClose={() => setIsSeatPlanOpen(false)}
        defaultRoll={seatPlanRoll} jobId={seatPlanJobId} />

      {/* ── Delete confirm ── */}
      {deleteConfirmApp && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4"
          style={{ background: 'rgba(0,0,0,0.7)', backdropFilter: 'blur(8px)' }}>
          <div className="card max-w-sm w-full p-6 shadow-2xl">
            <h4 className="text-base font-bold text-white mb-1">Delete Application?</h4>
            <p className="text-sm mb-5" style={{ color: 'var(--text-secondary)' }}>
              Are you sure you want to delete <b className="text-white">{deleteConfirmApp.post_name}</b> (Job #{deleteConfirmApp.job_id})?
            </p>
            <div className="flex gap-3 justify-end">
              <button onClick={() => setDeleteConfirmApp(null)} className="btn-ghost">Cancel</button>
              <button onClick={handleDelete}
                className="btn-primary"
                style={{ background: '#ef4444' }}>
                Delete
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
