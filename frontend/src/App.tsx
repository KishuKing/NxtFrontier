import { MotionConfig } from 'framer-motion';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { AppShell } from './components/layout/AppShell';
import { AuthProvider } from './contexts/AuthContext';
import { AssessmentsPage } from './pages/AssessmentsPage';
import { DashboardPage } from './pages/DashboardPage';
import { DiagramPracticePage } from './pages/DiagramPracticePage';
import { LandingPage } from './pages/LandingPage';
import { LearningSpacePage } from './pages/LearningSpacePage';
import { KnowledgeNetworkPage } from './pages/KnowledgeNetworkPage';
import { LibraryPage } from './pages/LibraryPage';
import { ProgressPage } from './pages/ProgressPage';
import { SettingsPage } from './pages/SettingsPage';
import { TopicLearningPage } from './pages/TopicLearningPage';
import { TutorPage } from './pages/TutorPage';
import { ForgotPasswordPage } from './pages/auth/ForgotPasswordPage';
import { LoginPage } from './pages/auth/LoginPage';
import { OnboardingPage } from './pages/auth/OnboardingPage';
import { ResetPasswordPage } from './pages/auth/ResetPasswordPage';
import { SignupPage } from './pages/auth/SignupPage';

export function App() {
  return (
    <MotionConfig reducedMotion="user">
      <AuthProvider>
        <BrowserRouter>
          <Routes>
            {/* Public / Auth Routes */}
            <Route path="/" element={<LandingPage />} />
            <Route path="/login" element={<LoginPage />} />
            <Route path="/signup" element={<SignupPage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route path="/reset-password" element={<ResetPasswordPage />} />
            <Route path="/onboarding" element={<OnboardingPage />} />

            {/* Main Application Shell */}
            <Route element={<AppShell />}>
              <Route path="/dashboard" element={<DashboardPage />} />
              <Route path="/library" element={<LibraryPage />} />
              <Route path="/learning-space" element={<LearningSpacePage />} />
              <Route path="/knowledge-network" element={<KnowledgeNetworkPage />} />
              <Route path="/learning-space/subjects/:subjectId" element={<LearningSpacePage />} />
              <Route path="/learning-space/modules/:moduleId" element={<LearningSpacePage />} />
              <Route path="/learning-space/topics/:topicId" element={<TopicLearningPage />} />
              <Route path="/assessments" element={<AssessmentsPage />} />
              <Route path="/tutor" element={<TutorPage />} />
              <Route path="/progress" element={<ProgressPage />} />
              <Route path="/diagram-practice" element={<DiagramPracticePage />} />
              <Route path="/settings" element={<SettingsPage />} />
            </Route>

            <Route path="*" element={<Navigate to="/" replace />} />
          </Routes>
        </BrowserRouter>
      </AuthProvider>
    </MotionConfig>
  );
}

export default App;
