import { lazy, Suspense } from 'react';
import { Navigate, Outlet, Route, Routes, useLocation } from 'react-router-dom';
import { useAuth } from '../context/AuthContext';
import { Button, ErrorNotice, Page, Spinner } from '../components/ui';
import AppLayout from '../components/AppLayout';
import LandingPage from '../pages/LandingPage';
import { ForgotPasswordPage, LoginPage, RegisterPage, ResetPasswordPage, VerifyEmailPage } from '../pages/AuthPages';

const page = (load, name = 'default') => lazy(() => load().then((m) => ({ default: m[name] })));
const Dashboard = page(() => import('../features/Dashboard'));
const ResumeList = page(() => import('../features/resumes/ResumeList'));
const ResumeUpload = page(() => import('../features/resumes/ResumeUpload'));
const ResumeNew = page(() => import('../features/resumes/ResumeEdit'), 'ResumeNew');
const ResumeEdit = page(() => import('../features/resumes/ResumeEdit'));
const ResumeReview = page(() => import('../features/resumes/ResumeReview'));
const ResumeDetail = page(() => import('../features/resumes/ResumeDetail'));
const JobSearch = page(() => import('../features/jobs/JobPages'), 'JobSearch');
const JobDetail = page(() => import('../features/jobs/JobPages'), 'JobDetail');
const Recommended = page(() => import('../features/jobs/JobPages'), 'Recommended');
const SavedJobs = page(() => import('../features/jobs/JobPages'), 'SavedJobs');
const Tracker = page(() => import('../features/jobs/Tracker'));
const InterviewHome = page(() => import('../features/interview/InterviewPages'), 'InterviewHome');
const QuestionBank = page(() => import('../features/interview/InterviewPages'), 'QuestionBank');
const Practice = page(() => import('../features/interview/Practice'));
const CalendarPage = page(() => import('../features/CalendarPage'));
const Analytics = page(() => import('../features/Analytics'));
const Billing = page(() => import('../features/Billing'));
const SettingsPage = page(() => import('../features/SettingsPage'));
const Chat = page(() => import('../features/Chat'));
const Admin = page(() => import('../features/Admin'));

const Private = ({ admin }) => {
  const { user, loading, offline, reload } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner />;
  if (offline && !user) return <main className="mx-auto max-w-lg p-8"><ErrorNotice error="The server cannot be reached. You are still signed in." retry={() => reload().catch(() => {})} /></main>;
  if (!user) return <Navigate to="/login" state={{ from: location }} replace />;
  if (admin && !user.is_admin) return <Navigate to="/app/dashboard" replace />;
  return <Outlet />;
};
const Public = () => {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner />;
  return user ? <Navigate to={location.state?.from?.pathname || '/app/dashboard'} replace /> : <Outlet />;
};
const NotFound = () => <Page title="Page not found" subtitle="This address does not exist."><Button to="/app/dashboard">Go to the dashboard</Button></Page>;

const AppRoutes = () => (
  <Suspense fallback={<Spinner />}>
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route element={<Public />}>
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      </Route>
      <Route path="/reset-password" element={<ResetPasswordPage />} />
      <Route path="/verify-email" element={<VerifyEmailPage />} />
      <Route element={<Private />}>
        <Route path="/app" element={<AppLayout />}>
          <Route index element={<Navigate to="dashboard" replace />} />
          <Route path="dashboard" element={<Dashboard />} />
          <Route path="resumes" element={<ResumeList />} />
          <Route path="resumes/upload" element={<ResumeUpload />} />
          <Route path="resumes/new" element={<ResumeNew />} />
          <Route path="resumes/:id" element={<ResumeDetail />} />
          <Route path="resumes/:id/review" element={<ResumeReview />} />
          <Route path="resumes/:id/edit" element={<ResumeEdit />} />
          <Route path="jobs" element={<JobSearch />} />
          <Route path="jobs/recommended" element={<Recommended />} />
          <Route path="jobs/saved" element={<SavedJobs />} />
          <Route path="jobs/tracker" element={<Tracker />} />
          <Route path="jobs/:id" element={<JobDetail />} />
          <Route path="interview" element={<InterviewHome />} />
          <Route path="interview/questions" element={<QuestionBank />} />
          <Route path="interview/mock/:id" element={<Practice />} />
          <Route path="calendar" element={<CalendarPage />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="billing" element={<Billing />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="chat" element={<Chat />} />
          <Route path="*" element={<NotFound />} />
        </Route>
        <Route element={<Private admin />}><Route path="/admin" element={<AppLayout />}><Route index element={<Admin />} /><Route path="*" element={<NotFound />} /></Route></Route>
      </Route>
      <Route path="*" element={<main className="mx-auto max-w-3xl p-8"><NotFound /></main>} />
    </Routes>
  </Suspense>
);
export default AppRoutes;
