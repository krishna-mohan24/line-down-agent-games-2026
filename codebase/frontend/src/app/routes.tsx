import { createBrowserRouter, Navigate } from 'react-router';
import { AgentsGalleryPage } from '@/features/agents/AgentsGalleryPage';
import { ChatPage } from '@/features/chat/ChatPage';
import { AppLayout } from './AppLayout';

export const router = createBrowserRouter([
  {
    path: '/',
    element: <AppLayout />,
    children: [
      { index: true, element: <ChatPage /> },
      { path: 'c/:sessionId', element: <ChatPage /> },
      // Not /agents: the load balancer and the dev proxy send /agents/* to the agents service.
      { path: 'explore', element: <AgentsGalleryPage /> },
      { path: '*', element: <Navigate to="/" replace /> },
    ],
  },
]);
