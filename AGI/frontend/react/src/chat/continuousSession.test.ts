import { describe, expect, it } from 'vitest';

import { selectContinuousSession } from './continuousSession';

describe('selectContinuousSession', () => {
  it('returns undefined when no session exists', () => {
    expect(selectContinuousSession([])).toBeUndefined();
  });

  it('returns the first active session supplied by the API', () => {
    expect(selectContinuousSession([
      { session_uuid: 'deleted', status: 'deleted' },
      { session_uuid: 'old' },
      { session_uuid: 'new' },
    ])?.session_uuid).toBe('old');
  });
});
