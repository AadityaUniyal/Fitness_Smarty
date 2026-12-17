import { configure } from '@testing-library/react';
import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { afterEach } from 'vitest';

afterEach(() => {
  cleanup();
  localStorage.clear();
});

// findBy* and waitFor give up after 1 s by default, which a loaded machine can exceed.
configure({ asyncUtilTimeout: 5000 });
