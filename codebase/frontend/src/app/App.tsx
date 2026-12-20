import { MotionConfig } from 'motion/react';
import { RouterProvider } from 'react-router/dom';
import { Toaster } from '@/components/ui/Toaster';
import { AuthGate } from '@/features/auth/AuthGate';
import { ThemeProvider } from './providers/ThemeProvider';
import { router } from './routes';

export function App() {
  return (
    <ThemeProvider>
      {/* Honors prefers-reduced-motion for every motion component. */}
      <MotionConfig reducedMotion="user">
        <AuthGate>
          <RouterProvider router={router} />
        </AuthGate>
        <Toaster />
      </MotionConfig>
    </ThemeProvider>
  );
}
