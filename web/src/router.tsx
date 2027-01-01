import { createBrowserRouter } from 'react-router'
import AppLayout from './components/AppLayout.tsx'
import RequireAuth from './components/RequireAuth.tsx'
import DashboardPage from './pages/DashboardPage.tsx'
import EventDetailPage from './pages/EventDetailPage.tsx'
import EventListPage from './pages/EventListPage.tsx'
import LabelReviewPage from './pages/LabelReviewPage.tsx'
import LoginPage from './pages/LoginPage.tsx'
import NotFoundPage from './pages/NotFoundPage.tsx'
import RoiIndexPage from './pages/RoiIndexPage.tsx'
import RoiSettingsPage from './pages/RoiSettingsPage.tsx'

// 화면 경로 (화면설계서 2장). W-00 로그인은 공통 헤더 없이 표시하고, 나머지는 로그인한 뒤에만 연다
export const router = createBrowserRouter([
  { path: '/login', element: <LoginPage /> }, // W-00
  {
    element: <RequireAuth />,
    children: [
      {
        element: <AppLayout />,
        children: [
          { index: true, element: <DashboardPage /> }, // W-01
          { path: 'events', element: <EventListPage /> }, // W-02
          { path: 'events/:eventId', element: <EventDetailPage /> }, // W-03
          { path: 'roi', element: <RoiIndexPage /> }, // W-04 첫 카메라로 이동
          { path: 'roi/:cameraId', element: <RoiSettingsPage /> }, // W-04
          { path: 'labels/review', element: <LabelReviewPage /> }, // W-05
          { path: '*', element: <NotFoundPage /> }, // 없는 주소
        ],
      },
    ],
  },
])
