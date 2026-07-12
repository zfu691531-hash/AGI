import type { Session } from '../types';

export function selectContinuousSession(sessions: Session[]): Session | undefined {
  return sessions.find((session) => session.status !== 'deleted');
}
